import io
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.protocol.config_schema import MonkeyConfig
from shared.protocol.enums import EngineType

from ..config import settings
from ..db.models import StressTask, TaskDeviceRun
from ..db.session import get_db
from ..services.auth import get_current_user_header_or_query, get_current_user_payload
from ..services.report_export import (
    build_zip_report,
    render_html_report,
    sanitize_filename_part,
)
from ..services.task_service import (
    build_task_report,
    collect_task_failure_reasons,
    compute_run_duration_sec,
    compute_task_duration_sec,
    create_and_dispatch_task,
    delete_tasks,
    get_run_metrics,
    stop_run,
    stop_task,
)
from ..ws.manager import ws_manager

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


class DeviceTargetInput(BaseModel):
    serial: str
    override_config: Optional[dict[str, Any]] = None


class CreateTaskRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    engine_type: EngineType = EngineType.ADB_MONKEY
    default_config: MonkeyConfig
    devices: list[DeviceTargetInput]
    apk_id: Optional[str] = None
    notify_config: Optional[dict[str, Any]] = None


class BatchTaskIdsRequest(BaseModel):
    task_ids: list[str] = Field(..., min_length=1)


class BatchDownloadRequest(BaseModel):
    task_ids: list[str] = Field(..., min_length=1)
    format: Literal["html", "zip", "json"] = "html"


def _to_utc_naive(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


@router.get("")
async def list_tasks(
    package_name: Optional[str] = Query(default=None),
    device_serial: Optional[str] = Query(default=None),
    has_issue: Optional[bool] = Query(default=None),
    start_time: Optional[datetime] = Query(default=None),
    end_time: Optional[datetime] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    stmt = select(StressTask).order_by(StressTask.created_at.desc())
    if start_time is not None:
        stmt = stmt.where(StressTask.created_at >= _to_utc_naive(start_time))
    if end_time is not None:
        stmt = stmt.where(StressTask.created_at <= _to_utc_naive(end_time))

    tasks_res = await db.execute(stmt)
    tasks = list(tasks_res.scalars().all())
    task_ids = [t.id for t in tasks]

    runs_by_task: dict[str, list[TaskDeviceRun]] = {tid: [] for tid in task_ids}
    if task_ids:
        runs_res = await db.execute(
            select(TaskDeviceRun)
            .where(TaskDeviceRun.task_id.in_(task_ids))
            .order_by(TaskDeviceRun.device_serial.asc())
        )
        for r in runs_res.scalars().all():
            runs_by_task[r.task_id].append(r)

    pkg_query = package_name.strip().lower() if package_name and package_name.strip() else None
    sn_query = device_serial.strip().lower() if device_serial and device_serial.strip() else None

    result = []
    for t in tasks:
        runs = runs_by_task.get(t.id, [])
        device_serials = [r.device_serial for r in runs]
        if sn_query and not any(sn_query in sn.lower() for sn in device_serials):
            continue

        if pkg_query:
            pkg_candidates = [t.package_name or ""]
            for r in runs:
                eff = r.effective_config_json or {}
                if isinstance(eff, dict) and eff.get("package_name"):
                    pkg_candidates.append(str(eff["package_name"]))
            if not any(pkg_query in candidate.lower() for candidate in pkg_candidates):
                continue

        total_crash = sum(r.crash_count for r in runs)
        total_anr = sum(r.anr_count for r in runs)
        total_native = sum(r.native_crash_count for r in runs)
        task_has_issue = (total_crash + total_anr + total_native) > 0

        if has_issue is not None and task_has_issue != has_issue:
            continue

        failure_reasons, error_summary = collect_task_failure_reasons(runs)

        result.append(
            {
                "id": t.id,
                "name": t.name,
                "trigger_type": t.trigger_type,
                "package_name": t.package_name,
                "engine_type": t.engine_type,
                "status": t.status,
                "created_by": t.created_by,
                "created_at": t.created_at,
                "finished_at": t.finished_at,
                "duration_sec": compute_task_duration_sec(t, runs),
                "device_count": len(runs),
                "device_serials": device_serials,
                "total_crash": total_crash,
                "total_anr": total_anr,
                "total_native_crash": total_native,
                "has_issue": task_has_issue,
                "error_summary": error_summary,
                "failure_reasons": failure_reasons,
            }
        )
    return result


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_task(
    body: CreateTaskRequest,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user_payload),
):
    task = await create_and_dispatch_task(
        db,
        ws_manager,
        name=body.name,
        engine_type=body.engine_type,
        default_config=body.default_config,
        device_targets=[d.model_dump() for d in body.devices],
        created_by=user.get("sub", "admin"),
        apk_id=body.apk_id,
        notify_config=body.notify_config,
    )
    return await get_task_detail(task.id, db, user)


@router.get("/{task_id}")
async def get_task_detail(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    task = await db.get(StressTask, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="压测任务不存在")

    runs_res = await db.execute(
        select(TaskDeviceRun)
        .where(TaskDeviceRun.task_id == task_id)
        .order_by(TaskDeviceRun.device_serial)
    )
    runs_list = list(runs_res.scalars().all())
    runs = [
        {
            "id": r.id,
            "task_id": r.task_id,
            "device_serial": r.device_serial,
            "agent_id": r.agent_id,
            "override_config": r.override_config_json,
            "effective_config": r.effective_config_json,
            "seed_used": r.seed_used,
            "status": r.status,
            "error_msg": r.error_msg,
            "started_at": r.started_at,
            "ended_at": r.ended_at,
            "duration_sec": compute_run_duration_sec(r),
            "crash_count": r.crash_count,
            "anr_count": r.anr_count,
            "native_crash_count": r.native_crash_count,
            "has_monkey_log": bool(r.monkey_log_path),
            "has_logcat_log": bool(r.logcat_log_path),
        }
        for r in runs_list
    ]
    return {
        "id": task.id,
        "name": task.name,
        "trigger_type": task.trigger_type,
        "package_name": task.package_name,
        "engine_type": task.engine_type,
        "default_config": task.default_config_json,
        "status": task.status,
        "created_by": task.created_by,
        "created_at": task.created_at,
        "finished_at": task.finished_at,
        "duration_sec": compute_task_duration_sec(task, runs_list),
        "runs": runs,
    }


@router.post("/{task_id}/stop")
async def api_stop_task(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    task = await stop_task(db, ws_manager, task_id)
    return {"id": task.id, "status": task.status}


@router.post("/runs/{run_id}/stop")
async def api_stop_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    run = await stop_run(db, ws_manager, run_id)
    return {"id": run.id, "status": run.status}


@router.get("/{task_id}/report")
async def get_task_report(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    return await build_task_report(db, task_id)


@router.get("/{task_id}/runs/{run_id}/metrics")
async def api_get_run_metrics(
    task_id: str,
    run_id: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    return await get_run_metrics(db, task_id, run_id)


async def _build_report_export(
    db: AsyncSession,
    task_id: str,
    fmt: Literal["html", "zip", "json"],
    storage_dir: Path,
) -> tuple[bytes, str, str]:
    report = await build_task_report(db, task_id)
    safe_name = sanitize_filename_part(report["task"]["name"])

    if fmt == "json":
        content = json.dumps(report, ensure_ascii=False, indent=2, default=str).encode("utf-8")
        return content, "application/json; charset=utf-8", f"稳定性压测报告_{safe_name}_{task_id}.json"
    if fmt == "zip":
        runs_res = await db.execute(
            select(TaskDeviceRun).where(TaskDeviceRun.task_id == task_id)
        )
        run_artifacts = [
            (r.id, r.device_serial, r.monkey_log_path, r.logcat_log_path)
            for r in runs_res.scalars().all()
        ]
        content = build_zip_report(report, storage_dir, run_artifacts)
        return content, "application/zip", f"稳定性压测报告_{safe_name}_{task_id}.zip"

    content = render_html_report(report, storage_dir).encode("utf-8")
    return content, "text/html; charset=utf-8", f"稳定性压测报告_{safe_name}_{task_id}.html"


@router.post("/batch-delete")
async def batch_delete_tasks(
    body: BatchTaskIdsRequest,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    deleted_ids = await delete_tasks(db, body.task_ids, settings.storage_path())
    return {"deleted_count": len(deleted_ids), "deleted_ids": deleted_ids}


@router.delete("/{task_id}")
async def delete_single_task(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    deleted_ids = await delete_tasks(db, [task_id], settings.storage_path())
    return {"deleted_count": len(deleted_ids), "deleted_ids": deleted_ids}


@router.post("/batch-download")
async def batch_download_reports(
    body: BatchDownloadRequest,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    unique_ids = list(dict.fromkeys(tid.strip() for tid in body.task_ids if tid and tid.strip()))
    if not unique_ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请选择要下载的任务")

    storage_dir = settings.storage_path()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for tid in unique_ids:
            content, _, filename = await _build_report_export(db, tid, body.format, storage_dir)
            zf.writestr(filename, content)

    ts_label = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    archive_name = f"稳定性压测报告批量导出_{ts_label}.zip"
    encoded_name = quote(archive_name)
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f"attachment; filename=\"reports_batch.zip\"; filename*=UTF-8''{encoded_name}"
        },
    )


@router.get("/{task_id}/report/download")
async def download_task_report(
    task_id: str,
    format: Literal["html", "zip", "json"] = Query(default="html"),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_header_or_query),
):
    content, media_type, filename = await _build_report_export(
        db, task_id, format, settings.storage_path()
    )
    encoded_name = quote(filename)
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f"attachment; filename=\"report.{format}\"; filename*=UTF-8''{encoded_name}"
        },
    )
