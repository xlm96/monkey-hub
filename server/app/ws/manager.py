import asyncio
import logging
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import WebSocket
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from shared.protocol.enums import AgentStatus, DeviceStatus, IssueType, RunStatus, TaskStatus
from shared.protocol.messages import (
    AgentHeartbeatPayload,
    AgentRegisterPayload,
    DeviceSyncPayload,
    ListPackagesRequestPayload,
    ListPackagesResponsePayload,
    LogSubscribePayload,
    RunIssuePayload,
    RunLogChunkPayload,
    RunPerfBatchPayload,
    RunStatusPayload,
    ScreenErrorPayload,
    WsEnvelope,
)

from ..db.models import Agent, Device, IssueEvent, PerfMetric, StressTask, TaskDeviceRun
from .screen_hub import screen_hub

logger = logging.getLogger("monkeyhub.ws")

ACTIVE_RUN_STATUSES = {
    RunStatus.PENDING.value,
    RunStatus.DISPATCHING.value,
    RunStatus.PREPARING.value,
    RunStatus.RUNNING.value,
    RunStatus.STOPPING.value,
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def compute_task_status(run_statuses: list[str]) -> str:
    if not run_statuses:
        return TaskStatus.COMPLETED.value
    if any(s in ACTIVE_RUN_STATUSES for s in run_statuses):
        return TaskStatus.RUNNING.value

    completed = sum(1 for s in run_statuses if s == RunStatus.COMPLETED.value)
    stopped = sum(1 for s in run_statuses if s == RunStatus.STOPPED.value)
    failed = sum(1 for s in run_statuses if s == RunStatus.FAILED.value)
    total = len(run_statuses)

    if completed == total:
        return TaskStatus.COMPLETED.value
    if stopped == total or (stopped > 0 and failed == 0):
        return TaskStatus.STOPPED.value
    if failed == total:
        return TaskStatus.FAILED.value
    return TaskStatus.PARTIAL_FAILED.value


class ConnectionManager:
    def __init__(self, session_factory: Optional[async_sessionmaker[AsyncSession]] = None):
        self._session_factory = session_factory
        self.agents: dict[str, WebSocket] = {}
        self.log_subscribers: dict[str, set[WebSocket]] = defaultdict(set)
        self.run_agent_map: dict[str, str] = {}
        self.pending_rpc: dict[str, asyncio.Future[Any]] = {}

    def set_session_factory(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    def _get_session_factory(self) -> async_sessionmaker[AsyncSession]:
        if self._session_factory is None:
            from ..db.session import AsyncSessionLocal
            self._session_factory = AsyncSessionLocal
        return self._session_factory

    def is_agent_online(self, agent_id: str) -> bool:
        return agent_id in self.agents

    async def send_to_agent(self, agent_id: str, msg_type: str, payload: dict[str, Any]) -> bool:
        ws = self.agents.get(agent_id)
        if ws is None:
            return False
        envelope = WsEnvelope(type=msg_type, payload=payload)
        try:
            await ws.send_text(envelope.model_dump_json())
            return True
        except Exception as exc:
            logger.warning("Failed sending %s to agent %s: %s", msg_type, agent_id, exc)
            return False

    async def register_agent_ws(self, agent_id: str, ws: WebSocket) -> None:
        self.agents[agent_id] = ws

    async def unregister_agent(self, agent_id: Optional[str], ws: Optional[WebSocket] = None) -> None:
        if not agent_id:
            return
        if ws is not None and self.agents.get(agent_id) is not ws:
            return
        self.agents.pop(agent_id, None)
        await screen_hub.on_agent_disconnected(agent_id)

        factory = self._get_session_factory()
        offline_alerts: list[tuple[str, str, str]] = []
        async with factory() as db:
            agent = await db.get(Agent, agent_id)
            if agent:
                agent.status = AgentStatus.OFFLINE.value
            res = await db.execute(select(Device).where(Device.agent_id == agent_id))
            for dev in res.scalars().all():
                # Keep BUSY devices' active run metadata intact; mark non-busy offline
                if dev.status != DeviceStatus.BUSY.value:
                    dev.status = DeviceStatus.OFFLINE.value
            active_runs_res = await db.execute(
                select(TaskDeviceRun).where(
                    TaskDeviceRun.agent_id == agent_id,
                    TaskDeviceRun.status.in_(list(ACTIVE_RUN_STATUSES)),
                )
            )
            for ar in active_runs_res.scalars().all():
                offline_alerts.append((ar.task_id, ar.id, ar.device_serial))
            await db.commit()

        if offline_alerts:
            from ..services.notifier import alert_service

            for t_id, r_id, serial in offline_alerts:
                alert_service.spawn_background(
                    alert_service.notify_device_offline(
                        task_id=t_id,
                        run_id=r_id,
                        serial=serial,
                        reason=f"宿主机 Agent ({agent_id}) WebSocket 连接断开",
                    )
                )

    async def subscribe_run_logs(self, run_id: str, agent_id: str, ws: WebSocket) -> None:
        self.run_agent_map[run_id] = agent_id
        subs = self.log_subscribers[run_id]
        was_empty = len(subs) == 0
        subs.add(ws)
        if was_empty:
            await self.send_to_agent(
                agent_id,
                "log.subscribe",
                LogSubscribePayload(run_id=run_id, enabled=True).model_dump(),
            )

    async def unsubscribe_run_logs(self, run_id: str, ws: WebSocket) -> None:
        subs = self.log_subscribers.get(run_id)
        if not subs:
            return
        subs.discard(ws)
        if len(subs) == 0:
            self.log_subscribers.pop(run_id, None)
            agent_id = self.run_agent_map.get(run_id)
            if agent_id:
                await self.send_to_agent(
                    agent_id,
                    "log.subscribe",
                    LogSubscribePayload(run_id=run_id, enabled=False).model_dump(),
                )

    async def broadcast_log_event(self, run_id: str, envelope: WsEnvelope) -> None:
        subs = list(self.log_subscribers.get(run_id, ()))
        if not subs:
            return
        text = envelope.model_dump_json()
        stale: list[WebSocket] = []
        for ws in subs:
            try:
                await ws.send_text(text)
            except Exception:
                stale.append(ws)
        for ws in stale:
            await self.unsubscribe_run_logs(run_id, ws)

    async def request_packages(self, agent_id: str, serial: str, timeout: float = 15.0) -> list[str]:
        if agent_id not in self.agents:
            raise RuntimeError("宿主机 Agent 当前不在线")
        req_id = str(uuid.uuid4())
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[ListPackagesResponsePayload] = loop.create_future()
        self.pending_rpc[req_id] = fut
        sent = await self.send_to_agent(
            agent_id,
            "device.list_packages",
            ListPackagesRequestPayload(request_id=req_id, serial=serial).model_dump(),
        )
        if not sent:
            self.pending_rpc.pop(req_id, None)
            raise RuntimeError("向宿主机 Agent 发送查询指令失败")
        try:
            resp = await asyncio.wait_for(fut, timeout=timeout)
            if resp.error:
                raise RuntimeError(resp.error)
            return resp.packages
        finally:
            self.pending_rpc.pop(req_id, None)

    async def handle_agent_message(self, current_agent_id: Optional[str], raw_text: str) -> Optional[str]:
        envelope = WsEnvelope.model_validate_json(raw_text)
        msg_type = envelope.type
        payload = envelope.payload

        if msg_type == "agent.register":
            reg = AgentRegisterPayload.model_validate(payload)
            await self._on_agent_register(reg)
            return reg.agent_id

        if msg_type == "agent.heartbeat":
            hb = AgentHeartbeatPayload.model_validate(payload)
            await self._on_agent_heartbeat(hb)
            return hb.agent_id

        if msg_type == "device.sync":
            sync = DeviceSyncPayload.model_validate(payload)
            await self._on_device_sync(sync)
            return sync.agent_id

        if msg_type == "run.status":
            st = RunStatusPayload.model_validate(payload)
            await self._on_run_status(st)
            return current_agent_id

        if msg_type == "run.issue":
            issue = RunIssuePayload.model_validate(payload)
            await self._on_run_issue(issue)
            return current_agent_id

        if msg_type == "run.perf_batch":
            batch = RunPerfBatchPayload.model_validate(payload)
            await self._on_run_perf_batch(batch)
            return current_agent_id

        if msg_type == "run.log_chunk":
            chunk = RunLogChunkPayload.model_validate(payload)
            await self.broadcast_log_event(chunk.run_id, envelope)
            return current_agent_id

        if msg_type == "device.list_packages_result":
            resp = ListPackagesResponsePayload.model_validate(payload)
            fut = self.pending_rpc.get(resp.request_id)
            if fut and not fut.done():
                fut.set_result(resp)
            return current_agent_id

        if msg_type == "screen.error":
            err = ScreenErrorPayload.model_validate(payload)
            await screen_hub.handle_agent_error(err)
            return current_agent_id

        logger.debug("Unhandled agent message type: %s", msg_type)
        return current_agent_id

    async def _on_agent_register(self, reg: AgentRegisterPayload) -> None:
        factory = self._get_session_factory()
        async with factory() as db:
            agent = await db.get(Agent, reg.agent_id)
            now = utc_now()
            if agent is None:
                agent = Agent(
                    id=reg.agent_id,
                    name=reg.name,
                    host_ip=reg.host_ip,
                    os_info=reg.os_info,
                    version=reg.version,
                    supported_engines_json=reg.supported_engines,
                    status=AgentStatus.ONLINE.value,
                    last_heartbeat_at=now,
                )
                db.add(agent)
            else:
                agent.name = reg.name
                agent.host_ip = reg.host_ip
                agent.os_info = reg.os_info
                agent.version = reg.version
                agent.supported_engines_json = reg.supported_engines
                agent.status = AgentStatus.ONLINE.value
                agent.last_heartbeat_at = now
            await db.commit()

    async def _on_agent_heartbeat(self, hb: AgentHeartbeatPayload) -> None:
        factory = self._get_session_factory()
        async with factory() as db:
            agent = await db.get(Agent, hb.agent_id)
            if agent:
                agent.status = AgentStatus.ONLINE.value
                agent.last_heartbeat_at = utc_now()
                await db.commit()

    async def _on_device_sync(self, sync: DeviceSyncPayload) -> None:
        factory = self._get_session_factory()
        now = utc_now()
        disconnected_active: list[tuple[str, str, str]] = []
        async with factory() as db:
            # Find which devices on this agent currently have active runs
            active_res = await db.execute(
                select(TaskDeviceRun).where(
                    TaskDeviceRun.agent_id == sync.agent_id,
                    TaskDeviceRun.status.in_(list(ACTIVE_RUN_STATUSES)),
                )
            )
            active_runs = list(active_res.scalars().all())
            busy_serials = {r.device_serial for r in active_runs}
            active_by_serial = {r.device_serial: r for r in active_runs}

            seen_serials: set[str] = set()
            for d in sync.devices:
                seen_serials.add(d.serial)
                dev = await db.get(Device, d.serial)
                if d.adb_state == "unauthorized":
                    target_status = DeviceStatus.UNAUTHORIZED.value
                elif d.adb_state != "device":
                    target_status = DeviceStatus.OFFLINE.value
                elif d.serial in busy_serials:
                    target_status = DeviceStatus.BUSY.value
                else:
                    target_status = DeviceStatus.IDLE.value

                if dev is None:
                    dev = Device(
                        serial=d.serial,
                        agent_id=sync.agent_id,
                        brand=d.brand,
                        model=d.model,
                        android_version=d.android_version,
                        api_level=d.api_level,
                        resolution=d.resolution,
                        status=target_status,
                        tags_json=[],
                        last_seen_at=now,
                    )
                    db.add(dev)
                else:
                    dev.agent_id = sync.agent_id
                    if d.brand:
                        dev.brand = d.brand
                    if d.model:
                        dev.model = d.model
                    if d.android_version:
                        dev.android_version = d.android_version
                    if d.api_level is not None:
                        dev.api_level = d.api_level
                    if d.resolution:
                        dev.resolution = d.resolution
                    dev.status = target_status
                    dev.last_seen_at = now

                if d.adb_state != "device" and d.serial in active_by_serial:
                    ar = active_by_serial[d.serial]
                    disconnected_active.append((ar.task_id, ar.id, d.serial))

            # Mark missing devices belonging to this agent as OFFLINE
            existing_res = await db.execute(
                select(Device).where(Device.agent_id == sync.agent_id)
            )
            for dev in existing_res.scalars().all():
                if dev.serial not in seen_serials:
                    dev.status = DeviceStatus.OFFLINE.value
                    if dev.serial in active_by_serial:
                        ar = active_by_serial[dev.serial]
                        disconnected_active.append((ar.task_id, ar.id, dev.serial))

            await db.commit()

        if disconnected_active:
            from ..services.notifier import alert_service

            for t_id, r_id, serial in disconnected_active:
                alert_service.spawn_background(
                    alert_service.notify_device_offline(
                        task_id=t_id,
                        run_id=r_id,
                        serial=serial,
                        reason="USB/ADB 连接断开或设备未授权",
                    )
                )

    async def _on_run_status(self, st: RunStatusPayload) -> None:
        factory = self._get_session_factory()
        completed_task_id: Optional[str] = None
        async with factory() as db:
            run = await db.get(TaskDeviceRun, st.run_id)
            if not run:
                return
            run.status = st.status.value
            if st.seed_used is not None:
                run.seed_used = st.seed_used
            if st.error_msg is not None:
                run.error_msg = st.error_msg
            if st.started_at is not None:
                run.started_at = st.started_at
            if st.ended_at is not None:
                run.ended_at = st.ended_at

            is_terminal = st.status.value not in ACTIVE_RUN_STATUSES
            if is_terminal:
                if run.ended_at is None:
                    run.ended_at = utc_now()
                dev = await db.get(Device, run.device_serial)
                if dev and dev.status == DeviceStatus.BUSY.value:
                    dev.status = (
                        DeviceStatus.IDLE.value
                        if self.is_agent_online(dev.agent_id)
                        else DeviceStatus.OFFLINE.value
                    )

            # Recompute parent StressTask status
            task = await db.get(StressTask, run.task_id)
            if task:
                prev_status = task.status
                runs_res = await db.execute(
                    select(TaskDeviceRun.status).where(TaskDeviceRun.task_id == task.id)
                )
                all_statuses = list(runs_res.scalars().all())
                new_task_status = compute_task_status(all_statuses)
                task.status = new_task_status
                if new_task_status != TaskStatus.RUNNING.value and task.finished_at is None:
                    task.finished_at = utc_now()
                if prev_status == TaskStatus.RUNNING.value and new_task_status != TaskStatus.RUNNING.value:
                    completed_task_id = task.id

            await db.commit()

        await self.broadcast_log_event(
            st.run_id,
            WsEnvelope(type="run.status", payload=st.model_dump(mode="json")),
        )
        if completed_task_id:
            from ..services.notifier import alert_service

            alert_service.spawn_background(
                alert_service.notify_task_completed(completed_task_id)
            )

    async def _on_run_issue(self, issue: RunIssuePayload) -> None:
        factory = self._get_session_factory()
        task_id: Optional[str] = None
        async with factory() as db:
            run = await db.get(TaskDeviceRun, issue.run_id)
            if not run:
                return
            task_id = run.task_id
            screenshot_rel = None
            if issue.screenshot_filename:
                screenshot_rel = f"runs/{issue.run_id}/{issue.screenshot_filename}"

            event = IssueEvent(
                id=str(uuid.uuid4()),
                run_id=issue.run_id,
                device_serial=issue.serial,
                issue_type=issue.issue_type.value,
                fingerprint=issue.fingerprint,
                summary=issue.summary[:512],
                stack_trace=issue.stack_trace,
                log_excerpt=issue.log_excerpt,
                screenshot_path=screenshot_rel,
                occurred_at=issue.occurred_at,
            )
            db.add(event)

            if issue.issue_type == IssueType.CRASH:
                run.crash_count += 1
            elif issue.issue_type == IssueType.ANR:
                run.anr_count += 1
            elif issue.issue_type == IssueType.NATIVE_CRASH:
                run.native_crash_count += 1

            await db.commit()

        await self.broadcast_log_event(
            issue.run_id,
            WsEnvelope(type="run.issue", payload=issue.model_dump(mode="json")),
        )
        if task_id:
            from ..services.notifier import alert_service

            alert_service.spawn_background(
                alert_service.notify_first_issue(
                    task_id=task_id,
                    run_id=issue.run_id,
                    serial=issue.serial,
                    issue_type=issue.issue_type.value,
                    fingerprint=issue.fingerprint,
                    summary=issue.summary,
                    stack_trace=issue.stack_trace,
                )
            )

    async def _on_run_perf_batch(self, batch: RunPerfBatchPayload) -> None:
        if not batch.samples:
            return
        factory = self._get_session_factory()
        task_id: Optional[str] = None
        peak_sample = None
        async with factory() as db:
            run = await db.get(TaskDeviceRun, batch.run_id)
            if not run:
                return
            task_id = run.task_id
            for s in batch.samples:
                db.add(
                    PerfMetric(
                        run_id=batch.run_id,
                        ts=s.ts,
                        cpu_pct=s.cpu_pct,
                        pss_mb=s.pss_mb,
                        native_heap_mb=s.native_heap_mb,
                        dalvik_heap_mb=s.dalvik_heap_mb,
                        temp_c=s.temp_c,
                        battery_pct=s.battery_pct,
                    )
                )
                if s.temp_c is not None and (
                    peak_sample is None or s.temp_c > (peak_sample.temp_c or -999.0)
                ):
                    peak_sample = s
            await db.commit()

        await self.broadcast_log_event(
            batch.run_id,
            WsEnvelope(type="run.perf_batch", payload=batch.model_dump(mode="json")),
        )
        if task_id and peak_sample and peak_sample.temp_c is not None:
            from ..services.notifier import alert_service

            alert_service.spawn_background(
                alert_service.notify_high_temp(
                    task_id=task_id,
                    run_id=batch.run_id,
                    serial=batch.serial,
                    temp_c=peak_sample.temp_c,
                    battery_pct=peak_sample.battery_pct,
                )
            )


ws_manager = ConnectionManager()
