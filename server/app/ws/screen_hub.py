import asyncio
import contextlib
import json
import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional

from fastapi import WebSocket

from shared.protocol.messages import ScreenErrorPayload, ScreenStartPayload, ScreenStopPayload

from ..api.engines import get_scrcpy_server_status

logger = logging.getLogger("monkeyhub.ws.screen")

FRAME_CONFIG = 0x01
FRAME_KEYFRAME = 0x02
FRAME_DELTA = 0x03
FRAME_FALLBACK_PNG = 0x10

MAX_GOP_FRAMES = 90
MAX_GOP_BYTES = 3 * 1024 * 1024

SendToAgentFn = Callable[[str, str, dict[str, Any]], Awaitable[bool]]


def clamp_screen_params(
    max_size: int = 720,
    max_fps: int = 15,
    bit_rate: int = 2_000_000,
) -> tuple[int, int, int]:
    return (
        max(360, min(1920, int(max_size))),
        max(1, min(60, int(max_fps))),
        max(500_000, min(8_000_000, int(bit_rate))),
    )


def _status_msg(state: str, message: str = "") -> str:
    return json.dumps(
        {"type": "screen.status", "state": state, "message": message},
        ensure_ascii=False,
    )


def _build_start_payload(
    session_id: str,
    serial: str,
    max_size: int,
    max_fps: int,
    bit_rate: int,
) -> dict[str, Any]:
    scrcpy_info = get_scrcpy_server_status()
    return ScreenStartPayload(
        session_id=session_id,
        serial=serial,
        max_size=max_size,
        max_fps=max_fps,
        bit_rate=bit_rate,
        scrcpy_server_url="/api/files/engines/scrcpy/server" if scrcpy_info.get("ready") else None,
        scrcpy_server_md5=scrcpy_info.get("md5"),
        scrcpy_version=scrcpy_info.get("version"),
    ).model_dump(mode="json")


@dataclass
class ScreenSession:
    serial: str
    agent_id: str
    session_id: str
    max_size: int = 720
    max_fps: int = 15
    bit_rate: int = 2_000_000
    viewers: set[WebSocket] = field(default_factory=set)
    agent_ws: Optional[WebSocket] = None
    last_status: Optional[str] = None
    last_meta: Optional[str] = None
    last_config: Optional[bytes] = None
    gop_cache: list[bytes] = field(default_factory=list)
    gop_bytes: int = 0
    last_fallback_frame: Optional[bytes] = None

    def clear_stream_caches(self) -> None:
        self.last_meta = None
        self.last_config = None
        self.gop_cache.clear()
        self.gop_bytes = 0
        self.last_fallback_frame = None


class ScreenHub:
    """Manages on-demand per-device screen preview sessions and binary fan-out."""

    def __init__(self) -> None:
        self._sessions: dict[str, ScreenSession] = {}
        self._lock = asyncio.Lock()

    def has_session(self, serial: str) -> bool:
        return serial in self._sessions

    async def add_viewer(
        self,
        serial: str,
        agent_id: str,
        ws: WebSocket,
        max_size: int,
        max_fps: int,
        bit_rate: int,
        send_to_agent: SendToAgentFn,
    ) -> None:
        c_size, c_fps, c_rate = clamp_screen_params(max_size, max_fps, bit_rate)
        start_payload: Optional[dict[str, Any]] = None
        replay_texts: list[str] = []
        replay_bins: list[bytes] = []

        async with self._lock:
            session = self._sessions.get(serial)
            if session is None:
                sid = uuid.uuid4().hex
                starting_msg = _status_msg("starting", "正在启动设备 scrcpy 投屏...")
                session = ScreenSession(
                    serial=serial,
                    agent_id=agent_id,
                    session_id=sid,
                    max_size=c_size,
                    max_fps=c_fps,
                    bit_rate=c_rate,
                    last_status=starting_msg,
                )
                session.viewers.add(ws)
                self._sessions[serial] = session
                replay_texts.append(starting_msg)
                start_payload = _build_start_payload(sid, serial, c_size, c_fps, c_rate)
            else:
                session.agent_id = agent_id
                session.viewers.add(ws)
                if session.last_status:
                    replay_texts.append(session.last_status)
                if session.last_meta:
                    replay_texts.append(session.last_meta)
                if session.last_config:
                    replay_bins.append(session.last_config)
                if session.gop_cache:
                    replay_bins.extend(session.gop_cache)
                elif session.last_fallback_frame:
                    replay_bins.append(session.last_fallback_frame)

        for txt in replay_texts:
            with contextlib.suppress(Exception):
                await ws.send_text(txt)
        for frame in replay_bins:
            with contextlib.suppress(Exception):
                await ws.send_bytes(frame)

        if start_payload is not None:
            sent = await send_to_agent(agent_id, "screen.start", start_payload)
            if not sent:
                err_txt = _status_msg("error", "无法联系宿主机 Agent，请检查节点在线状态")
                await self._broadcast_text(serial, start_payload["session_id"], err_txt)

    async def update_config(
        self,
        serial: str,
        max_size: int,
        max_fps: int,
        bit_rate: int,
        send_to_agent: SendToAgentFn,
    ) -> None:
        c_size, c_fps, c_rate = clamp_screen_params(max_size, max_fps, bit_rate)
        start_payload: Optional[dict[str, Any]] = None
        old_agent_ws: Optional[WebSocket] = None
        agent_id = ""
        viewers: list[WebSocket] = []
        starting_msg = _status_msg("starting", f"正在切换画质 ({c_size}p / {c_fps}fps)...")

        async with self._lock:
            session = self._sessions.get(serial)
            if session is None:
                return
            old_agent_ws = session.agent_ws
            session.agent_ws = None
            session.session_id = uuid.uuid4().hex
            session.max_size = c_size
            session.max_fps = c_fps
            session.bit_rate = c_rate
            session.last_status = starting_msg
            session.clear_stream_caches()
            agent_id = session.agent_id
            viewers = list(session.viewers)
            start_payload = _build_start_payload(session.session_id, serial, c_size, c_fps, c_rate)

        if old_agent_ws is not None:
            with contextlib.suppress(Exception):
                await old_agent_ws.close()

        for vw in viewers:
            with contextlib.suppress(Exception):
                await vw.send_text(starting_msg)

        if start_payload is not None:
            await send_to_agent(agent_id, "screen.start", start_payload)

    async def remove_viewer(
        self,
        serial: str,
        ws: WebSocket,
        send_to_agent: SendToAgentFn,
    ) -> None:
        stop_target: Optional[tuple[str, str]] = None
        old_agent_ws: Optional[WebSocket] = None

        async with self._lock:
            session = self._sessions.get(serial)
            if session is None:
                return
            session.viewers.discard(ws)
            if not session.viewers:
                self._sessions.pop(serial, None)
                old_agent_ws = session.agent_ws
                stop_target = (session.agent_id, session.session_id)

        if old_agent_ws is not None:
            with contextlib.suppress(Exception):
                await old_agent_ws.close()

        if stop_target is not None:
            agent_id, sid = stop_target
            await send_to_agent(
                agent_id,
                "screen.stop",
                ScreenStopPayload(session_id=sid, serial=serial).model_dump(mode="json"),
            )

    async def attach_agent_stream(
        self, serial: str, session_id: str, ws: WebSocket
    ) -> Optional[ScreenSession]:
        async with self._lock:
            session = self._sessions.get(serial)
            if session is None or session.session_id != session_id:
                return None
            session.agent_ws = ws
            return session

    async def handle_agent_text(
        self,
        serial: str,
        session_id: str,
        text: str,
        send_to_agent: SendToAgentFn,
    ) -> None:
        async with self._lock:
            session = self._sessions.get(serial)
            if session is None or session.session_id != session_id:
                return
            try:
                parsed = json.loads(text)
                msg_type = parsed.get("type")
                if msg_type == "screen.meta":
                    session.last_meta = text
                elif msg_type == "screen.status":
                    session.last_status = text
            except Exception:
                pass
            viewers = list(session.viewers)

        await self._fanout_text(serial, viewers, text, send_to_agent)

    async def handle_agent_binary(
        self,
        serial: str,
        session_id: str,
        data: bytes,
        send_to_agent: SendToAgentFn,
    ) -> None:
        if len(data) < 9:
            return
        frame_type = data[0]
        async with self._lock:
            session = self._sessions.get(serial)
            if session is None or session.session_id != session_id:
                return
            if frame_type == FRAME_CONFIG:
                session.last_config = data
            elif frame_type == FRAME_KEYFRAME:
                session.gop_cache = [data]
                session.gop_bytes = len(data)
            elif frame_type == FRAME_DELTA:
                if (
                    session.gop_cache
                    and len(session.gop_cache) < MAX_GOP_FRAMES
                    and session.gop_bytes + len(data) <= MAX_GOP_BYTES
                ):
                    session.gop_cache.append(data)
                    session.gop_bytes += len(data)
            elif frame_type == FRAME_FALLBACK_PNG:
                session.last_fallback_frame = data
            viewers = list(session.viewers)

        dead: list[WebSocket] = []
        for vw in viewers:
            try:
                await vw.send_bytes(data)
            except Exception:
                dead.append(vw)
        for vw in dead:
            await self.remove_viewer(serial, vw, send_to_agent)

    async def detach_agent_stream(self, serial: str, session_id: str, ws: WebSocket) -> None:
        async with self._lock:
            session = self._sessions.get(serial)
            if session is None or session.session_id != session_id or session.agent_ws is not ws:
                return
            session.agent_ws = None
            viewers = list(session.viewers)

        if viewers:
            msg = _status_msg("stopped", "设备投屏流已断开")
            for vw in viewers:
                with contextlib.suppress(Exception):
                    await vw.send_text(msg)

    async def handle_agent_error(self, payload: ScreenErrorPayload) -> None:
        err_txt = _status_msg("error", payload.error)
        await self._broadcast_text(payload.serial, payload.session_id, err_txt)

    async def on_agent_disconnected(self, agent_id: str) -> None:
        targets: list[tuple[list[WebSocket], Optional[WebSocket]]] = []
        async with self._lock:
            to_remove = [s for s, sess in self._sessions.items() if sess.agent_id == agent_id]
            for serial in to_remove:
                sess = self._sessions.pop(serial)
                targets.append((list(sess.viewers), sess.agent_ws))

        err_txt = _status_msg("error", "宿主机 Agent 已断开连接")
        for viewers, agent_ws in targets:
            if agent_ws is not None:
                with contextlib.suppress(Exception):
                    await agent_ws.close()
            for vw in viewers:
                with contextlib.suppress(Exception):
                    await vw.send_text(err_txt)

    async def _broadcast_text(self, serial: str, session_id: str, text: str) -> None:
        async with self._lock:
            session = self._sessions.get(serial)
            if session is None or session.session_id != session_id:
                return
            session.last_status = text
            viewers = list(session.viewers)
        for vw in viewers:
            with contextlib.suppress(Exception):
                await vw.send_text(text)

    async def _fanout_text(
        self,
        serial: str,
        viewers: list[WebSocket],
        text: str,
        send_to_agent: SendToAgentFn,
    ) -> None:
        dead: list[WebSocket] = []
        for vw in viewers:
            try:
                await vw.send_text(text)
            except Exception:
                dead.append(vw)
        for vw in dead:
            await self.remove_viewer(serial, vw, send_to_agent)


screen_hub = ScreenHub()
