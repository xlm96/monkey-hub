import uuid
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.protocol.config_schema import MonkeyConfig, parse_fastbot_options
from shared.protocol.enums import EngineType

from ..config import settings
from ..db.models import ApkPackage, Schedule, StressTask
from ..db.session import get_db
from ..services.auth import get_current_user_payload
from ..services.scheduler_service import scheduler_service, validate_cron

router = APIRouter(prefix="/api/schedules", tags=["schedules"])


class TargetSelectorSchema(BaseModel):
    mode: Literal["serials", "tags", "all_idle"] = "all_idle"
    serials: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    max_devices: Optional[int] = Field(default=None, ge=1, le=200)


class ScheduleInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    description: str = ""
    cron_expr: str = Field(..., min_length=5, max_length=64)
    timezone: str = settings.default_timezone
    enabled: bool = True
    engine_type: EngineType = EngineType.ADB_MONKEY
    apk_id: Optional[str] = None
    target_selector: TargetSelectorSchema = Field(default_factory=TargetSelectorSchema)
    default_config: MonkeyConfig
    device_overrides: dict[str, dict[str, Any]] = Field(default_factory=dict)
    notify_config: Optional[dict[str, Any]] = None


def _serialize_schedule(sch: Schedule, last_task_status: Optional[str] = None) -> dict[str, Any]:
    return {
        "id": sch.id,
        "name": sch.name,
        "description": sch.description,
        "cron_expr": sch.cron_expr,
        "timezone": sch.timezone,
        "enabled": sch.enabled,
        "engine_type": sch.engine_type,
        "apk_id": sch.apk_id,
        "target_selector": sch.target_selector_json or {"mode": "all_idle"},
        "default_config": sch.default_config_json or {},
        "device_overrides": sch.device_overrides_json or {},
        "notify_config": sch.notify_config_json,
        "last_run_at": sch.last_run_at,
        "next_run_at": sch.next_run_at,
        "last_task_id": sch.last_task_id,
        "last_task_status": last_task_status,
        "last_error": sch.last_error,
        "created_by": sch.created_by,
        "created_at": sch.created_at,
        "updated_at": sch.updated_at,
    }


@router.get("")
async def list_schedules(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    res = await db.execute(select(Schedule).order_by(Schedule.created_at.desc()))
    schedules = list(res.scalars().all())
    task_ids = [s.last_task_id for s in schedules if s.last_task_id]
    task_statuses: dict[str, str] = {}
    if task_ids:
        t_res = await db.execute(select(StressTask).where(StressTask.id.in_(task_ids)))
        for t in t_res.scalars().all():
            task_statuses[t.id] = t.status
    return [
        _serialize_schedule(s, task_statuses.get(s.last_task_id or ""))
        for s in schedules
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_schedule(
    body: ScheduleInput,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user_payload),
):
    if body.engine_type not in (EngineType.ADB_MONKEY, EngineType.FASTBOT):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"引擎 {body.engine_type.value} 将在后续插件中接入，当前支持 adb_monkey 与 fastbot",
        )
    if body.engine_type == EngineType.FASTBOT:
        if not body.default_config.package_name.strip() and not body.apk_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Fastbot 定时任务必须指定目标包名或关联 APK",
            )
        try:
            parse_fastbot_options(body.default_config)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Fastbot 参数不合法: {exc}",
            ) from exc
    try:
        validate_cron(body.cron_expr, body.timezone)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Cron 表达式或时区无效: {exc}",
        ) from exc

    if body.apk_id:
        apk = await db.get(ApkPackage, body.apk_id)
        if not apk:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="关联 APK 不存在"
            )

    sch = Schedule(
        id=f"sch-{uuid.uuid4().hex[:12]}",
        name=body.name.strip(),
        description=body.description.strip(),
        cron_expr=body.cron_expr.strip(),
        timezone=body.timezone.strip() or settings.default_timezone,
        enabled=body.enabled,
        engine_type=body.engine_type.value,
        apk_id=body.apk_id,
        target_selector_json=body.target_selector.model_dump(mode="json"),
        default_config_json=body.default_config.model_dump(mode="json"),
        device_overrides_json=body.device_overrides,
        notify_config_json=body.notify_config,
        created_by=user.get("sub", "admin"),
    )
    sch.next_run_at = scheduler_service.upsert_job(sch)
    db.add(sch)
    await db.commit()
    await db.refresh(sch)
    return _serialize_schedule(sch)


@router.put("/{schedule_id}")
async def update_schedule(
    schedule_id: str,
    body: ScheduleInput,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    sch = await db.get(Schedule, schedule_id)
    if not sch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="定时计划不存在")
    if body.engine_type not in (EngineType.ADB_MONKEY, EngineType.FASTBOT):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"引擎 {body.engine_type.value} 将在后续插件中接入，当前支持 adb_monkey 与 fastbot",
        )
    if body.engine_type == EngineType.FASTBOT:
        if not body.default_config.package_name.strip() and not body.apk_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Fastbot 定时任务必须指定目标包名或关联 APK",
            )
        try:
            parse_fastbot_options(body.default_config)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Fastbot 参数不合法: {exc}",
            ) from exc
    try:
        validate_cron(body.cron_expr, body.timezone)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Cron 表达式或时区无效: {exc}",
        ) from exc

    if body.apk_id:
        apk = await db.get(ApkPackage, body.apk_id)
        if not apk:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="关联 APK 不存在"
            )

    sch.name = body.name.strip()
    sch.description = body.description.strip()
    sch.cron_expr = body.cron_expr.strip()
    sch.timezone = body.timezone.strip() or settings.default_timezone
    sch.enabled = body.enabled
    sch.engine_type = body.engine_type.value
    sch.apk_id = body.apk_id
    sch.target_selector_json = body.target_selector.model_dump(mode="json")
    sch.default_config_json = body.default_config.model_dump(mode="json")
    sch.device_overrides_json = body.device_overrides
    sch.notify_config_json = body.notify_config
    sch.next_run_at = scheduler_service.upsert_job(sch)

    await db.commit()
    await db.refresh(sch)
    return _serialize_schedule(sch)


@router.patch("/{schedule_id}/toggle")
async def toggle_schedule(
    schedule_id: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    sch = await db.get(Schedule, schedule_id)
    if not sch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="定时计划不存在")
    sch.enabled = not sch.enabled
    sch.next_run_at = scheduler_service.upsert_job(sch)
    await db.commit()
    await db.refresh(sch)
    return _serialize_schedule(sch)


@router.post("/{schedule_id}/trigger")
async def trigger_schedule_now(
    schedule_id: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    sch = await db.get(Schedule, schedule_id)
    if not sch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="定时计划不存在")
    res = await scheduler_service.execute_schedule(schedule_id)
    if not res.get("triggered"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=res.get("error") or "触发失败",
        )
    return res


@router.delete("/{schedule_id}")
async def delete_schedule(
    schedule_id: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    sch = await db.get(Schedule, schedule_id)
    if not sch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="定时计划不存在")
    scheduler_service.remove_job(schedule_id)
    await db.delete(sch)
    await db.commit()
    return {"deleted": True, "id": schedule_id}
