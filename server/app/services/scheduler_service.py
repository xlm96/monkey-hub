import logging
from datetime import datetime, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from shared.protocol.config_schema import MonkeyConfig
from shared.protocol.enums import AgentStatus, DeviceStatus, EngineType

from ..config import settings
from ..db.models import Agent, Device, Schedule
from ..ws.manager import ConnectionManager, ws_manager
from .task_service import create_and_dispatch_task

logger = logging.getLogger("monkeyhub.scheduler")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def validate_cron(cron_expr: str, tz_name: str = "") -> datetime:
    tz = ZoneInfo(tz_name or settings.default_timezone)
    trigger = CronTrigger.from_crontab(cron_expr.strip(), timezone=tz)
    nxt = trigger.get_next_fire_time(None, datetime.now(tz))
    if nxt is None:
        raise ValueError("Cron 表达式无法计算下一次触发时间")
    return nxt


async def resolve_target_devices(
    db: AsyncSession,
    ws_mgr: ConnectionManager,
    selector: dict[str, Any],
) -> list[Device]:
    mode = selector.get("mode", "all_idle")
    serials_filter = set(selector.get("serials") or [])
    tags_filter = {str(t).strip() for t in (selector.get("tags") or []) if str(t).strip()}
    max_devices = selector.get("max_devices")

    res = await db.execute(
        select(Device, Agent.status.label("agent_status"))
        .join(Agent, Device.agent_id == Agent.id)
        .where(
            Device.status == DeviceStatus.IDLE.value,
            Agent.status == AgentStatus.ONLINE.value,
        )
        .order_by(Device.serial.asc())
    )
    matched: list[Device] = []
    for dev, _ in res.all():
        if not ws_mgr.is_agent_online(dev.agent_id):
            continue
        if mode == "serials":
            if dev.serial not in serials_filter:
                continue
        elif mode == "tags":
            dev_tags = {str(t).strip() for t in (dev.tags_json or [])}
            if not tags_filter or not (dev_tags & tags_filter):
                continue
        # mode == "all_idle": accept all online IDLE devices
        matched.append(dev)
        if isinstance(max_devices, int) and max_devices > 0 and len(matched) >= max_devices:
            break

    return matched


class SchedulerService:
    def __init__(
        self,
        session_factory: Optional[async_sessionmaker[AsyncSession]] = None,
        ws_mgr: Optional[ConnectionManager] = None,
    ):
        self._session_factory = session_factory
        self._ws_mgr = ws_mgr
        self._scheduler: Optional[AsyncIOScheduler] = None

    def set_session_factory(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    def _get_session_factory(self) -> async_sessionmaker[AsyncSession]:
        if self._session_factory is not None:
            return self._session_factory
        from ..db.session import AsyncSessionLocal
        return AsyncSessionLocal

    def _get_ws_mgr(self) -> ConnectionManager:
        return self._ws_mgr or ws_manager

    async def start(self) -> None:
        if self._scheduler and self._scheduler.running:
            return
        self._scheduler = AsyncIOScheduler(timezone=ZoneInfo(settings.default_timezone))
        self._scheduler.start()
        await self.sync_all_from_db()
        logger.info("APScheduler started (timezone=%s)", settings.default_timezone)

    async def shutdown(self) -> None:
        if self._scheduler and self._scheduler.running:
            self._scheduler.shutdown(wait=False)
        self._scheduler = None

    async def sync_all_from_db(self) -> None:
        factory = self._get_session_factory()
        async with factory() as db:
            res = await db.execute(select(Schedule))
            schedules = list(res.scalars().all())
            for sch in schedules:
                sch.next_run_at = self.upsert_job(sch)
            await db.commit()

    def upsert_job(self, schedule: Schedule) -> Optional[datetime]:
        if not schedule.enabled:
            self.remove_job(schedule.id)
            return None

        tz = ZoneInfo(schedule.timezone or settings.default_timezone)
        trigger = CronTrigger.from_crontab(schedule.cron_expr.strip(), timezone=tz)
        if self._scheduler and self._scheduler.running:
            job = self._scheduler.add_job(
                self.execute_schedule,
                trigger=trigger,
                id=schedule.id,
                args=[schedule.id],
                replace_existing=True,
                coalesce=True,
                max_instances=1,
            )
            return job.next_run_time
        return trigger.get_next_fire_time(None, datetime.now(tz))

    def remove_job(self, schedule_id: str) -> None:
        if self._scheduler and self._scheduler.running:
            if self._scheduler.get_job(schedule_id):
                self._scheduler.remove_job(schedule_id)

    async def execute_schedule(self, schedule_id: str) -> dict[str, Any]:
        factory = self._get_session_factory()
        ws_mgr = self._get_ws_mgr()
        async with factory() as db:
            sch = await db.get(Schedule, schedule_id)
            if not sch:
                return {"triggered": False, "error": "定时计划不存在"}

            now = utc_now()
            sch.last_run_at = now
            if self._scheduler and self._scheduler.running:
                job = self._scheduler.get_job(sch.id)
                sch.next_run_at = job.next_run_time if job else None

            try:
                devices = await resolve_target_devices(
                    db, ws_mgr, sch.target_selector_json or {}
                )
                if not devices:
                    sch.last_error = "触发时无可用空闲设备"
                    await db.commit()
                    return {"triggered": False, "error": sch.last_error}

                default_cfg = MonkeyConfig.model_validate(sch.default_config_json or {})
                overrides = sch.device_overrides_json or {}
                device_targets = [
                    {
                        "serial": dev.serial,
                        "override_config": overrides.get(dev.serial),
                    }
                    for dev in devices
                ]
                stamp = datetime.now(
                    ZoneInfo(sch.timezone or settings.default_timezone)
                ).strftime("%m-%d %H:%M")
                task = await create_and_dispatch_task(
                    db,
                    ws_mgr,
                    name=f"[定时] {sch.name} ({stamp})",
                    engine_type=EngineType(sch.engine_type),
                    default_config=default_cfg,
                    device_targets=device_targets,
                    created_by=f"cron:{sch.created_by}",
                    trigger_type="cron",
                    apk_id=sch.apk_id,
                    schedule_id=sch.id,
                    notify_config=sch.notify_config_json,
                )
                sch.last_task_id = task.id
                sch.last_error = None
                await db.commit()
                return {
                    "triggered": True,
                    "task_id": task.id,
                    "device_count": len(devices),
                }
            except Exception as exc:
                logger.exception("Scheduled run failed for %s: %s", schedule_id, exc)
                sch.last_error = str(exc)
                await db.commit()
                return {"triggered": False, "error": str(exc)}


scheduler_service = SchedulerService()
