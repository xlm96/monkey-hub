import re
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from shared.protocol.config_schema import (
    MonkeyConfig,
    merge_device_config,
    parse_fastbot_options,
)
from shared.protocol.enums import AgentStatus, DeviceStatus, EngineType, RunStatus, TaskStatus
from shared.protocol.messages import TaskDispatchPayload, TaskStopPayload

from ..db.models import (
    Agent,
    ApkPackage,
    Device,
    IssueEvent,
    PerfMetric,
    StressTask,
    TaskDeviceRun,
)
from ..ws.manager import ACTIVE_RUN_STATUSES, ConnectionManager, compute_task_status


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _to_utc_naive(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def compute_run_duration_sec(run: TaskDeviceRun, now: Optional[datetime] = None) -> Optional[int]:
    start = _to_utc_naive(run.started_at)
    if start is None:
        return None
    end = _to_utc_naive(run.ended_at)
    if end is None:
        if run.status in ACTIVE_RUN_STATUSES:
            end = _to_utc_naive(now or utc_now())
        else:
            return None
    return max(0, int((end - start).total_seconds()))


def compute_task_duration_sec(
    task: StressTask,
    runs: list[TaskDeviceRun],
    now: Optional[datetime] = None,
) -> Optional[int]:
    now_naive = _to_utc_naive(now or utc_now())
    run_starts = [s for s in (_to_utc_naive(r.started_at) for r in runs) if s is not None]
    if run_starts:
        start = min(run_starts)
        if task.status == TaskStatus.RUNNING.value:
            end = now_naive
        else:
            run_ends = [e for e in (_to_utc_naive(r.ended_at) for r in runs) if e is not None]
            end = max(run_ends) if run_ends else (_to_utc_naive(task.finished_at) or now_naive)
        return max(0, int((end - start).total_seconds()))

    created = _to_utc_naive(task.created_at)
    finished = _to_utc_naive(task.finished_at)
    if created and finished:
        return max(0, int((finished - created).total_seconds()))
    if created and task.status == TaskStatus.RUNNING.value and now_naive:
        return max(0, int((now_naive - created).total_seconds()))
    return None


def collect_task_failure_reasons(runs: list[TaskDeviceRun]) -> tuple[list[dict[str, Any]], Optional[str]]:
    reasons: list[dict[str, Any]] = []
    for r in runs:
        if r.status == RunStatus.FAILED.value or (r.error_msg and r.error_msg.strip()):
            msg = (r.error_msg or "").strip() or "执行失败，未上报具体原因"
            reasons.append(
                {
                    "run_id": r.id,
                    "device_serial": r.device_serial,
                    "status": r.status,
                    "error_msg": msg,
                    "has_monkey_log": bool(r.monkey_log_path),
                    "has_logcat_log": bool(r.logcat_log_path),
                }
            )
    if not reasons:
        return [], None
    first_line = reasons[0]["error_msg"].splitlines()[0].strip()
    if len(reasons) > 1:
        summary = f"{reasons[0]['device_serial']}: {first_line}（共 {len(reasons)} 台设备失败）"
    else:
        summary = f"{reasons[0]['device_serial']}: {first_line}"
    return reasons, summary


async def create_and_dispatch_task(
    db: AsyncSession,
    ws_mgr: ConnectionManager,
    *,
    name: str,
    engine_type: EngineType,
    default_config: MonkeyConfig,
    device_targets: list[dict[str, Any]],
    created_by: str,
    trigger_type: str = "manual",
    apk_id: Optional[str] = None,
    schedule_id: Optional[str] = None,
    notify_config: Optional[dict[str, Any]] = None,
) -> StressTask:
    if not device_targets:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请至少选择一台测试设备",
        )

    if engine_type not in (EngineType.ADB_MONKEY, EngineType.FASTBOT):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"引擎 {engine_type.value} 将在后续插件中接入，当前支持 adb_monkey 与 fastbot",
        )

    apk_record: Optional[ApkPackage] = None
    if apk_id:
        apk_record = await db.get(ApkPackage, apk_id)
        if not apk_record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="关联的 APK 安装包不存在",
            )
        if not default_config.package_name.strip() and apk_record.package_name:
            default_config = default_config.model_copy(
                update={"package_name": apk_record.package_name}
            )

    if engine_type == EngineType.FASTBOT:
        try:
            parse_fastbot_options(default_config)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Fastbot 参数配置不合法: {exc}",
            ) from exc

    seen_serials: set[str] = set()
    validated_targets: list[tuple[Device, MonkeyConfig, Optional[dict[str, Any]]]] = []

    for item in device_targets:
        serial = item["serial"]
        if serial in seen_serials:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"设备 {serial} 重复出现在目标列表中",
            )
        seen_serials.add(serial)

        dev = await db.get(Device, serial)
        if not dev:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"设备 {serial} 不存在",
            )
        if dev.status != DeviceStatus.IDLE.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"设备 {serial} 当前状态为 {dev.status}，无法分配新任务",
            )
        agent = await db.get(Agent, dev.agent_id)
        if not agent or agent.status != AgentStatus.ONLINE.value or not ws_mgr.is_agent_online(agent.id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"设备 {serial} 所属节点 {dev.agent_id} 当前不在线",
            )

        override_dict = item.get("override_config")
        try:
            effective_cfg = merge_device_config(default_config, override_dict)
            if engine_type == EngineType.FASTBOT:
                if not effective_cfg.package_name.strip():
                    raise ValueError("Fastbot 引擎必须指定目标应用包名")
                parse_fastbot_options(effective_cfg)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"设备 {serial} 参数配置不合法: {exc}",
            ) from exc

        validated_targets.append((dev, effective_cfg, override_dict))

    task_id = f"task-{uuid.uuid4().hex[:12]}"
    task = StressTask(
        id=task_id,
        name=name.strip(),
        trigger_type=trigger_type,
        apk_id=apk_record.id if apk_record else None,
        schedule_id=schedule_id,
        package_name=default_config.package_name.strip(),
        engine_type=engine_type.value,
        default_config_json=default_config.model_dump(mode="json"),
        notify_config_json=notify_config,
        status=TaskStatus.RUNNING.value,
        created_by=created_by,
        created_at=utc_now(),
    )
    db.add(task)

    base_seed = int(time.time() * 1000) % 2_000_000_000
    runs_to_dispatch: list[tuple[TaskDeviceRun, Device, MonkeyConfig]] = []

    for idx, (dev, effective_cfg, override_dict) in enumerate(validated_targets):
        dev.status = DeviceStatus.BUSY.value
        seed_used = effective_cfg.seed if effective_cfg.seed is not None else (base_seed + idx)
        run = TaskDeviceRun(
            id=f"run-{uuid.uuid4().hex[:12]}",
            task_id=task_id,
            device_serial=dev.serial,
            agent_id=dev.agent_id,
            override_config_json=override_dict,
            effective_config_json=effective_cfg.model_dump(mode="json"),
            seed_used=seed_used,
            status=RunStatus.DISPATCHING.value,
        )
        db.add(run)
        ws_mgr.run_agent_map[run.id] = dev.agent_id
        runs_to_dispatch.append((run, dev, effective_cfg))

    await db.commit()

    # Dispatch over WS to owning Agents
    any_dispatch_failed = False
    apk_url = f"/api/files/apks/{apk_record.id}/download" if apk_record else None
    apk_md5 = apk_record.md5 if apk_record else None
    apk_filename = apk_record.filename if apk_record else None

    engine_bundle_url: Optional[str] = None
    engine_bundle_md5: Optional[str] = None
    if engine_type == EngineType.FASTBOT:
        from ..api.engines import get_fastbot_bundle_status

        fb_status = get_fastbot_bundle_status()
        if fb_status.get("source") == "uploaded" and fb_status.get("md5"):
            engine_bundle_url = "/api/files/engines/fastbot/bundle"
            engine_bundle_md5 = fb_status["md5"]

    for run, dev, effective_cfg in runs_to_dispatch:
        payload = TaskDispatchPayload(
            run_id=run.id,
            task_id=task.id,
            serial=dev.serial,
            engine_type=engine_type,
            effective_config=effective_cfg.model_dump(mode="json"),
            seed_used=run.seed_used,
            apk_download_url=apk_url,
            apk_md5=apk_md5,
            apk_filename=apk_filename,
            engine_bundle_url=engine_bundle_url,
            engine_bundle_md5=engine_bundle_md5,
        )
        ok = await ws_mgr.send_to_agent(
            dev.agent_id,
            "task.dispatch",
            payload.model_dump(mode="json"),
        )
        if not ok:
            any_dispatch_failed = True
            run.status = RunStatus.FAILED.value
            run.error_msg = "下发指令失败：Agent 连接不可用"
            run.ended_at = utc_now()
            dev.status = (
                DeviceStatus.IDLE.value
                if ws_mgr.is_agent_online(dev.agent_id)
                else DeviceStatus.OFFLINE.value
            )

    if any_dispatch_failed:
        task.status = compute_task_status([r.status for r, _, _ in runs_to_dispatch])
        if task.status != TaskStatus.RUNNING.value:
            task.finished_at = utc_now()
        await db.commit()

    await db.refresh(task)
    return task


async def stop_run(
    db: AsyncSession,
    ws_mgr: ConnectionManager,
    run_id: str,
    reason: str = "manual_stop",
) -> TaskDeviceRun:
    run = await db.get(TaskDeviceRun, run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="执行实例不存在")
    if run.status not in ACTIVE_RUN_STATUSES:
        return run

    run.status = RunStatus.STOPPING.value
    sent = await ws_mgr.send_to_agent(
        run.agent_id,
        "task.stop",
        TaskStopPayload(run_id=run.id, serial=run.device_serial, reason=reason).model_dump(
            mode="json"
        ),
    )
    if not sent:
        # Agent offline; force close run and release device
        run.status = RunStatus.STOPPED.value
        run.error_msg = "Agent 离线，服务端已强制结束任务"
        run.ended_at = utc_now()
        dev = await db.get(Device, run.device_serial)
        if dev and dev.status == DeviceStatus.BUSY.value:
            dev.status = DeviceStatus.OFFLINE.value

        task = await db.get(StressTask, run.task_id)
        if task:
            runs_res = await db.execute(
                select(TaskDeviceRun.status).where(TaskDeviceRun.task_id == task.id)
            )
            task.status = compute_task_status(list(runs_res.scalars().all()))
            if task.status != TaskStatus.RUNNING.value and task.finished_at is None:
                task.finished_at = utc_now()

    await db.commit()
    await db.refresh(run)
    return run


async def stop_task(
    db: AsyncSession,
    ws_mgr: ConnectionManager,
    task_id: str,
) -> StressTask:
    task = await db.get(StressTask, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="压测任务不存在")

    runs_res = await db.execute(
        select(TaskDeviceRun).where(TaskDeviceRun.task_id == task_id)
    )
    runs = list(runs_res.scalars().all())
    for run in runs:
        if run.status in ACTIVE_RUN_STATUSES:
            await stop_run(db, ws_mgr, run.id, reason="task_stop")

    await db.refresh(task)
    return task


_ISSUE_PKG_SUMMARY_RE = re.compile(r"^\[([a-zA-Z0-9_.:-]+)\]\s*")
_ISSUE_PKG_TRACE_RES = (
    re.compile(r"Process:\s*([a-zA-Z0-9_.:-]+)"),
    re.compile(r"ANR in\s+([a-zA-Z0-9_.:-]+)"),
    re.compile(r">>>\s*([a-zA-Z0-9_.:-]+)\s*<<<"),
)


def _extract_issue_package(summary: str, stack_trace: str, fallback_pkg: str) -> str:
    m = _ISSUE_PKG_SUMMARY_RE.match((summary or "").strip())
    if m:
        return m.group(1)
    trace = stack_trace or ""
    for pat in _ISSUE_PKG_TRACE_RES:
        tm = pat.search(trace)
        if tm:
            return tm.group(1)
    return fallback_pkg


async def build_task_report(db: AsyncSession, task_id: str) -> dict[str, Any]:
    task = await db.get(StressTask, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="压测任务不存在")

    runs_res = await db.execute(
        select(TaskDeviceRun)
        .where(TaskDeviceRun.task_id == task_id)
        .order_by(TaskDeviceRun.device_serial)
    )
    runs = list(runs_res.scalars().all())
    run_ids = [r.id for r in runs]

    devices_map: dict[str, Device] = {}
    if runs:
        dev_res = await db.execute(
            select(Device).where(Device.serial.in_([r.device_serial for r in runs]))
        )
        for d in dev_res.scalars().all():
            devices_map[d.serial] = d

    issues: list[IssueEvent] = []
    if run_ids:
        issue_res = await db.execute(
            select(IssueEvent)
            .where(IssueEvent.run_id.in_(run_ids))
            .order_by(IssueEvent.occurred_at.asc())
        )
        issues = list(issue_res.scalars().all())

    metrics_by_run: dict[str, list[PerfMetric]] = {rid: [] for rid in run_ids}
    if run_ids:
        perf_res = await db.execute(
            select(PerfMetric)
            .where(PerfMetric.run_id.in_(run_ids))
            .order_by(PerfMetric.ts.asc())
        )
        for m in perf_res.scalars().all():
            metrics_by_run[m.run_id].append(m)

    issues_by_run: dict[str, list[dict[str, Any]]] = {rid: [] for rid in run_ids}
    for ev in issues:
        issues_by_run.setdefault(ev.run_id, []).append(
            {
                "ts": ev.occurred_at,
                "issue_type": ev.issue_type,
                "summary": ev.summary,
            }
        )

    # Aggregate issues by (issue_type, fingerprint)
    run_pkg_map = {
        r.id: ((r.effective_config_json or {}).get("package_name") or task.package_name or "")
        for r in runs
    }
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    for ev in issues:
        key = (ev.issue_type, ev.fingerprint)
        grp = grouped.get(key)
        if grp is None:
            pkg_name = _extract_issue_package(
                ev.summary,
                ev.stack_trace,
                run_pkg_map.get(ev.run_id, task.package_name or ""),
            )
            grp = {
                "issue_type": ev.issue_type,
                "package_name": pkg_name,
                "fingerprint": ev.fingerprint,
                "summary": ev.summary,
                "count": 0,
                "affected_devices": [],
                "first_seen": ev.occurred_at,
                "last_seen": ev.occurred_at,
                "sample_stack_trace": ev.stack_trace,
                "sample_log_excerpt": ev.log_excerpt,
                "sample_run_id": ev.run_id,
                "sample_screenshot_url": (
                    f"/api/files/runs/{ev.run_id}/screenshots/{ev.screenshot_path.split('/')[-1]}"
                    if ev.screenshot_path
                    else None
                ),
            }
            grouped[key] = grp

        grp["count"] += 1
        if ev.device_serial not in grp["affected_devices"]:
            grp["affected_devices"].append(ev.device_serial)
        if ev.occurred_at < grp["first_seen"]:
            grp["first_seen"] = ev.occurred_at
        if ev.occurred_at > grp["last_seen"]:
            grp["last_seen"] = ev.occurred_at
        if not grp["sample_screenshot_url"] and ev.screenshot_path:
            grp["sample_screenshot_url"] = (
                f"/api/files/runs/{ev.run_id}/screenshots/{ev.screenshot_path.split('/')[-1]}"
            )

    aggregated_issues = sorted(
        grouped.values(),
        key=lambda x: (-x["count"], x["issue_type"]),
    )

    def _summarize_perf(samples: list[PerfMetric]) -> dict[str, Any]:
        cpus = [s.cpu_pct for s in samples if s.cpu_pct is not None]
        psss = [s.pss_mb for s in samples if s.pss_mb is not None]
        temps = [s.temp_c for s in samples if s.temp_c is not None]
        bats = [s.battery_pct for s in samples if s.battery_pct is not None]
        return {
            "sample_count": len(samples),
            "avg_cpu_pct": round(sum(cpus) / len(cpus), 2) if cpus else None,
            "max_cpu_pct": round(max(cpus), 2) if cpus else None,
            "avg_pss_mb": round(sum(psss) / len(psss), 2) if psss else None,
            "max_pss_mb": round(max(psss), 2) if psss else None,
            "max_temp_c": round(max(temps), 1) if temps else None,
            "min_battery_pct": min(bats) if bats else None,
        }

    device_summaries = []
    total_crash = 0
    total_anr = 0
    total_native = 0
    for r in runs:
        total_crash += r.crash_count
        total_anr += r.anr_count
        total_native += r.native_crash_count
        dev = devices_map.get(r.device_serial)
        duration_sec = compute_run_duration_sec(r)
        run_metrics = metrics_by_run.get(r.id, [])
        device_summaries.append(
            {
                "run_id": r.id,
                "device_serial": r.device_serial,
                "device_model": f"{dev.brand} {dev.model}".strip() if dev else r.device_serial,
                "android_version": dev.android_version if dev else "",
                "status": r.status,
                "seed_used": r.seed_used,
                "duration_sec": duration_sec,
                "started_at": r.started_at,
                "ended_at": r.ended_at,
                "error_msg": r.error_msg,
                "crash_count": r.crash_count,
                "anr_count": r.anr_count,
                "native_crash_count": r.native_crash_count,
                "effective_config": r.effective_config_json,
                "has_monkey_log": bool(r.monkey_log_path),
                "has_logcat_log": bool(r.logcat_log_path),
                "perf_summary": _summarize_perf(run_metrics),
                "perf_series": [
                    {
                        "ts": m.ts,
                        "cpu_pct": m.cpu_pct,
                        "pss_mb": m.pss_mb,
                        "native_heap_mb": m.native_heap_mb,
                        "dalvik_heap_mb": m.dalvik_heap_mb,
                        "temp_c": m.temp_c,
                        "battery_pct": m.battery_pct,
                    }
                    for m in run_metrics
                ],
                "issue_markers": issues_by_run.get(r.id, []),
            }
        )

    return {
        "task": {
            "id": task.id,
            "name": task.name,
            "trigger_type": task.trigger_type,
            "apk_id": task.apk_id,
            "schedule_id": task.schedule_id,
            "package_name": task.package_name,
            "engine_type": task.engine_type,
            "status": task.status,
            "created_by": task.created_by,
            "created_at": task.created_at,
            "finished_at": task.finished_at,
            "duration_sec": compute_task_duration_sec(task, runs),
            "default_config": task.default_config_json,
        },
        "summary": {
            "total_devices": len(runs),
            "completed_devices": sum(1 for r in runs if r.status == RunStatus.COMPLETED.value),
            "failed_devices": sum(1 for r in runs if r.status == RunStatus.FAILED.value),
            "stopped_devices": sum(1 for r in runs if r.status == RunStatus.STOPPED.value),
            "total_crash": total_crash,
            "total_anr": total_anr,
            "total_native_crash": total_native,
            "unique_issue_count": len(aggregated_issues),
        },
        "device_runs": device_summaries,
        "aggregated_issues": aggregated_issues,
    }


async def get_run_metrics(db: AsyncSession, task_id: str, run_id: str) -> dict[str, Any]:
    run = await db.get(TaskDeviceRun, run_id)
    if not run or run.task_id != task_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="执行实例不存在")

    perf_res = await db.execute(
        select(PerfMetric)
        .where(PerfMetric.run_id == run_id)
        .order_by(PerfMetric.ts.asc())
    )
    samples = list(perf_res.scalars().all())

    issue_res = await db.execute(
        select(IssueEvent)
        .where(IssueEvent.run_id == run_id)
        .order_by(IssueEvent.occurred_at.asc())
    )
    issues = list(issue_res.scalars().all())

    cpus = [s.cpu_pct for s in samples if s.cpu_pct is not None]
    psss = [s.pss_mb for s in samples if s.pss_mb is not None]
    temps = [s.temp_c for s in samples if s.temp_c is not None]
    bats = [s.battery_pct for s in samples if s.battery_pct is not None]

    return {
        "run_id": run.id,
        "task_id": run.task_id,
        "device_serial": run.device_serial,
        "status": run.status,
        "perf_summary": {
            "sample_count": len(samples),
            "avg_cpu_pct": round(sum(cpus) / len(cpus), 2) if cpus else None,
            "max_cpu_pct": round(max(cpus), 2) if cpus else None,
            "avg_pss_mb": round(sum(psss) / len(psss), 2) if psss else None,
            "max_pss_mb": round(max(psss), 2) if psss else None,
            "max_temp_c": round(max(temps), 1) if temps else None,
            "min_battery_pct": min(bats) if bats else None,
        },
        "metrics": [
            {
                "ts": m.ts,
                "cpu_pct": m.cpu_pct,
                "pss_mb": m.pss_mb,
                "native_heap_mb": m.native_heap_mb,
                "dalvik_heap_mb": m.dalvik_heap_mb,
                "temp_c": m.temp_c,
                "battery_pct": m.battery_pct,
            }
            for m in samples
        ],
        "issues": [
            {
                "ts": ev.occurred_at,
                "issue_type": ev.issue_type,
                "summary": ev.summary,
            }
            for ev in issues
        ],
    }


async def delete_tasks(
    db: AsyncSession,
    task_ids: list[str],
    storage_dir: Path,
) -> list[str]:
    """Delete finished/stopped tasks, their DB children, and run storage folders."""
    unique_ids = list(dict.fromkeys(tid.strip() for tid in task_ids if tid and tid.strip()))
    if not unique_ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请选择要删除的任务")

    res = await db.execute(
        select(StressTask)
        .options(selectinload(StressTask.runs))
        .where(StressTask.id.in_(unique_ids))
    )
    tasks = list(res.scalars().all())
    if not tasks:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到可删除的压测任务")

    for t in tasks:
        if t.status == TaskStatus.RUNNING.value or any(
            r.status in ACTIVE_RUN_STATUSES for r in t.runs
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"任务「{t.name}」正在运行中，请先停止后再删除",
            )

    run_dirs = [storage_dir / "runs" / r.id for t in tasks for r in t.runs]
    deleted_ids = [t.id for t in tasks]
    for t in tasks:
        await db.delete(t)
    await db.commit()

    for run_dir in run_dirs:
        if run_dir.is_dir():
            shutil.rmtree(run_dir, ignore_errors=True)

    return deleted_ids
