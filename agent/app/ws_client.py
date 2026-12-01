import asyncio
import contextlib
import logging
import os
import platform
import socket
import uuid
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse, urlunparse

import websockets

from shared.protocol.enums import EngineType
from shared.protocol.messages import (
    AgentHeartbeatPayload,
    AgentRegisterPayload,
    DeviceInfo,
    DeviceSyncPayload,
    ListPackagesRequestPayload,
    ListPackagesResponsePayload,
    LogSubscribePayload,
    ScreenStartPayload,
    ScreenStopPayload,
    TaskDispatchPayload,
    TaskStopPayload,
    WsEnvelope,
)

from .adb.client import AdbClient
from .buffer import OfflineEventBuffer
from .runner import DeviceRunCoordinator
from .screen import ScrcpyManager

logger = logging.getLogger("monkeyhub.agent.ws")


def derive_http_base_url(ws_url: str) -> str:
    parsed = urlparse(ws_url)
    scheme = "https" if parsed.scheme == "wss" else "http"
    return urlunparse((scheme, parsed.netloc, "", "", "", ""))


def derive_ws_base_url(ws_url: str) -> str:
    parsed = urlparse(ws_url)
    scheme = "wss" if parsed.scheme == "wss" else "ws"
    return urlunparse((scheme, parsed.netloc, "", "", "", ""))


def load_or_create_agent_id(state_dir: Path) -> str:
    state_dir.mkdir(parents=True, exist_ok=True)
    id_file = state_dir / "agent_id.txt"
    if id_file.exists():
        val = id_file.read_text(encoding="utf-8").strip()
        if val:
            return val
    new_id = f"agent-{socket.gethostname().lower()}-{uuid.uuid4().hex[:6]}"
    id_file.write_text(new_id, encoding="utf-8")
    return new_id


class AgentClient:
    def __init__(
        self,
        server_ws_url: str,
        token: str,
        name: Optional[str] = None,
        adb_path: Optional[str] = None,
        work_dir: Optional[Path] = None,
        fastbot_dir: Optional[Path] = None,
    ):
        self.server_ws_url = server_ws_url
        self.token = token
        self.work_dir = work_dir or (Path.home() / ".monkeyhub-agent")
        self.work_dir.mkdir(parents=True, exist_ok=True)
        default_fb = Path(__file__).resolve().parents[1] / "assets" / "fastbot"
        env_fb = os.environ.get("MONKEYHUB_FASTBOT_DIR")
        self.fastbot_dir = fastbot_dir or (Path(env_fb) if env_fb else default_fb)

        self.agent_id = load_or_create_agent_id(self.work_dir)
        self.name = name or socket.gethostname()
        self.adb = AdbClient(adb_path=adb_path)
        self.buffer = OfflineEventBuffer(self.work_dir / "offline_events.jsonl")

        self._ws: Any = None
        self._stop_event = asyncio.Event()
        self._latest_devices: list[DeviceInfo] = []

        self.coordinator = DeviceRunCoordinator(
            adb=self.adb,
            work_root=self.work_dir,
            http_base_url=derive_http_base_url(server_ws_url),
            agent_token=token,
            send_critical=self.send_critical,
            send_best_effort=self.send_best_effort,
            fastbot_dir=self.fastbot_dir,
        )
        self.screen_manager = ScrcpyManager(
            adb=self.adb,
            work_root=self.work_dir,
            http_base_url=derive_http_base_url(server_ws_url),
            ws_base_url=derive_ws_base_url(server_ws_url),
            agent_token=token,
            send_best_effort=self.send_best_effort,
        )

    async def _raw_send(self, text: str) -> bool:
        if self._ws is None:
            return False
        try:
            await self._ws.send(text)
            return True
        except Exception as exc:
            logger.debug("WS send error: %s", exc)
            return False

    async def send_best_effort(self, msg_type: str, payload: dict[str, Any]) -> bool:
        env = WsEnvelope(type=msg_type, payload=payload)
        return await self._raw_send(env.model_dump_json())

    async def send_critical(self, msg_type: str, payload: dict[str, Any]) -> bool:
        env = WsEnvelope(type=msg_type, payload=payload)
        text = env.model_dump_json()
        ok = await self._raw_send(text)
        if not ok:
            self.buffer.push(text)
        return ok

    async def _on_devices_changed(self, devices: list[DeviceInfo]) -> None:
        self._latest_devices = devices
        await self.send_best_effort(
            "device.sync",
            DeviceSyncPayload(agent_id=self.agent_id, devices=devices).model_dump(mode="json"),
        )

    async def _handle_server_message(self, raw_text: str) -> None:
        env = WsEnvelope.model_validate_json(raw_text)
        if env.type == "task.dispatch":
            dispatch = TaskDispatchPayload.model_validate(env.payload)
            await self.coordinator.start_run(dispatch)
        elif env.type == "task.stop":
            stop_req = TaskStopPayload.model_validate(env.payload)
            await self.coordinator.stop_run(stop_req)
        elif env.type == "log.subscribe":
            sub = LogSubscribePayload.model_validate(env.payload)
            self.coordinator.set_log_subscription(sub.run_id, sub.enabled)
        elif env.type == "device.list_packages":
            req = ListPackagesRequestPayload.model_validate(env.payload)
            try:
                pkgs = await self.adb.list_third_party_packages(req.serial)
                resp = ListPackagesResponsePayload(
                    request_id=req.request_id, serial=req.serial, packages=pkgs
                )
            except Exception as exc:
                resp = ListPackagesResponsePayload(
                    request_id=req.request_id, serial=req.serial, error=str(exc)
                )
            await self.send_best_effort("device.list_packages_result", resp.model_dump(mode="json"))
        elif env.type == "screen.start":
            req = ScreenStartPayload.model_validate(env.payload)
            await self.screen_manager.start_stream(req)
        elif env.type == "screen.stop":
            stop_req = ScreenStopPayload.model_validate(env.payload)
            await self.screen_manager.stop_stream(stop_req.serial, stop_req.session_id)

    async def run_forever(self) -> None:
        watch_task = asyncio.create_task(
            self.adb.watch_devices(self._on_devices_changed, self._stop_event)
        )
        backoff = 1.0
        sep = "&" if "?" in self.server_ws_url else "?"
        connect_url = f"{self.server_ws_url}{sep}token={self.token}"

        try:
            while not self._stop_event.is_set():
                try:
                    logger.info("Connecting to MonkeyHub Server: %s", self.server_ws_url)
                    host = urlparse(connect_url).hostname or ""
                    proxy_arg = None if host in ("127.0.0.1", "localhost", "::1") else True
                    async with websockets.connect(
                        connect_url,
                        ping_interval=20,
                        ping_timeout=20,
                        max_size=4 * 1024 * 1024,
                        proxy=proxy_arg,
                    ) as ws:
                        self._ws = ws
                        backoff = 1.0
                        logger.info("Connected to Server as %s (%s)", self.name, self.agent_id)

                        try:
                            host_ip = socket.gethostbyname(socket.gethostname())
                        except Exception:
                            host_ip = "127.0.0.1"

                        await self.send_best_effort(
                            "agent.register",
                            AgentRegisterPayload(
                                agent_id=self.agent_id,
                                name=self.name,
                                host_ip=host_ip,
                                os_info=f"{platform.system()} {platform.release()}",
                                version="0.1.0",
                                supported_engines=[
                                    EngineType.ADB_MONKEY.value,
                                    EngineType.FASTBOT.value,
                                ],
                            ).model_dump(mode="json"),
                        )

                        # Sync current devices & flush offline buffer
                        current_devices = await self.adb.list_devices()
                        self._latest_devices = current_devices
                        await self._on_devices_changed(current_devices)
                        flushed = await self.buffer.flush(self._raw_send)
                        if flushed:
                            logger.info("Flushed %d buffered offline events", flushed)

                        async def _heartbeat_loop() -> None:
                            while not self._stop_event.is_set():
                                await asyncio.sleep(10.0)
                                await self.send_best_effort(
                                    "agent.heartbeat",
                                    AgentHeartbeatPayload(
                                        agent_id=self.agent_id,
                                        active_runs=self.coordinator.active_count,
                                    ).model_dump(mode="json"),
                                )

                        hb_task = asyncio.create_task(_heartbeat_loop())
                        try:
                            async for message in ws:
                                await self._handle_server_message(str(message))
                        finally:
                            hb_task.cancel()
                            with contextlib.suppress(asyncio.CancelledError):
                                await hb_task
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning("WS connection lost (%s); reconnecting in %.1fs...", exc, backoff)
                finally:
                    self._ws = None
                    await self.screen_manager.stop_all()

                if not self._stop_event.is_set():
                    await asyncio.sleep(backoff)
                    backoff = min(backoff * 2, 30.0)
        finally:
            self._stop_event.set()
            await self.screen_manager.stop_all()
            watch_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watch_task
