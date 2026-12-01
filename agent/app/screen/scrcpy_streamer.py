import asyncio
import contextlib
import json
import logging
import re
import secrets
import socket
import struct
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional
from urllib.parse import quote, urlparse

import httpx
import websockets

from shared.protocol.messages import ScreenErrorPayload, ScreenStartPayload

from ..adb.client import AdbClient

logger = logging.getLogger("monkeyhub.agent.screen")

FRAME_SESSION = 0x00
FRAME_CONFIG = 0x01
FRAME_KEYFRAME = 0x02
FRAME_DELTA = 0x03
FRAME_FALLBACK_PNG = 0x10

# scrcpy <= 4.x flags
SC_V3_FLAG_CONFIG = 1 << 63
SC_V3_FLAG_KEY_FRAME = 1 << 62
SC_V3_PTS_MASK = (1 << 62) - 1

# scrcpy >= 5.x flags
SC_V5_FLAG_SESSION = 1 << 63
SC_V5_FLAG_CONFIG = 1 << 62
SC_V5_FLAG_KEY_FRAME = 1 << 61
SC_V5_PTS_MASK = (1 << 61) - 1

REMOTE_SCRCPY_SERVER = "/data/local/tmp/scrcpy-server.jar"


def parse_scrcpy_major(version: str) -> int:
    m = re.match(r"^\s*v?(\d+)", version or "")
    return int(m.group(1)) if m else 3


def parse_scrcpy_packet_header(
    header12: bytes, protocol_major: int = 3
) -> tuple[int, int, int]:
    """Parse 12-byte scrcpy frame header into (frame_type, pts_or_width, size_or_height)."""
    if len(header12) != 12:
        raise ValueError(f"Expected 12-byte scrcpy header, got {len(header12)}")
    pts_flags, third_u32 = struct.unpack(">QI", header12)

    if protocol_major >= 5:
        if pts_flags & SC_V5_FLAG_SESSION:
            return FRAME_SESSION, pts_flags & 0xFFFFFFFF, third_u32
        if pts_flags & SC_V5_FLAG_CONFIG:
            frame_type = FRAME_CONFIG
        elif pts_flags & SC_V5_FLAG_KEY_FRAME:
            frame_type = FRAME_KEYFRAME
        else:
            frame_type = FRAME_DELTA
        pts_us = pts_flags & SC_V5_PTS_MASK
        return frame_type, pts_us, third_u32

    if pts_flags & SC_V3_FLAG_CONFIG:
        frame_type = FRAME_CONFIG
    elif pts_flags & SC_V3_FLAG_KEY_FRAME:
        frame_type = FRAME_KEYFRAME
    else:
        frame_type = FRAME_DELTA
    pts_us = pts_flags & SC_V3_PTS_MASK
    return frame_type, pts_us, third_u32


def encode_screen_frame(frame_type: int, pts_us: int, payload: bytes) -> bytes:
    return struct.pack(">BQ", frame_type & 0xFF, pts_us) + payload


def decode_screen_frame(frame: bytes) -> tuple[int, int, bytes]:
    if len(frame) < 9:
        raise ValueError(f"Screen frame too short: {len(frame)}")
    frame_type, pts_us = struct.unpack(">BQ", frame[:9])
    return frame_type, pts_us, frame[9:]


def extract_scrcpy_version_mismatch(stderr_text: str) -> Optional[str]:
    patterns = (
        r"server version\s*\(?([0-9]+(?:\.[0-9]+)+)\)?\s*does not match",
        r"The server version\s*\(([0-9]+(?:\.[0-9]+)+)\)",
        r"client version\s*\(?([0-9]+(?:\.[0-9]+)+)\)?\s*does not match",
    )
    for pat in patterns:
        m = re.search(pat, stderr_text, re.IGNORECASE)
        if m:
            return m.group(1)
    return None


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _codec_id_to_name(codec_id: int) -> str:
    raw = struct.pack(">I", codec_id)
    txt = raw.decode("ascii", errors="ignore").strip("\x00").lower()
    return txt or "h264"


@dataclass
class _ActiveScreenSession:
    serial: str
    session_id: str
    task: asyncio.Task[None]


class ScrcpyManager:
    """Manages on-demand per-device scrcpy-server H.264 streaming (with screencap fallback)."""

    def __init__(
        self,
        adb: AdbClient,
        work_root: Path,
        http_base_url: str,
        ws_base_url: str,
        agent_token: str,
        scrcpy_dir: Optional[Path] = None,
        send_best_effort: Optional[Callable[[str, dict[str, Any]], Awaitable[bool]]] = None,
    ):
        self.adb = adb
        self.work_root = work_root
        self.http_base_url = http_base_url.rstrip("/")
        self.ws_base_url = ws_base_url.rstrip("/")
        self.agent_token = agent_token
        self.scrcpy_dir = scrcpy_dir or (
            Path(__file__).resolve().parents[2] / "assets" / "scrcpy"
        )
        self.send_best_effort = send_best_effort
        self._sessions: dict[str, _ActiveScreenSession] = {}
        self._lock = asyncio.Lock()

    async def ensure_scrcpy_server(
        self, req: ScreenStartPayload
    ) -> tuple[Optional[Path], str]:
        local_server = self.scrcpy_dir / "scrcpy-server"
        ver_file = self.scrcpy_dir / "VERSION"
        local_ver = (
            ver_file.read_text(encoding="utf-8").strip()
            if ver_file.is_file()
            else "3.1"
        )
        target_ver = (req.scrcpy_version or "").strip() or local_ver

        if req.scrcpy_server_url and req.scrcpy_server_md5:
            cache_dir = self.work_root / "scrcpy_cache" / req.scrcpy_server_md5
            cached_file = cache_dir / "scrcpy-server"
            if cached_file.is_file() and cached_file.stat().st_size > 1000:
                return cached_file, target_ver

            url = req.scrcpy_server_url
            if url.startswith("/"):
                url = f"{self.http_base_url}{url}"
            try:
                cache_dir.mkdir(parents=True, exist_ok=True)
                async with httpx.AsyncClient(timeout=30.0) as client:
                    resp = await client.get(
                        url, headers={"X-Agent-Token": self.agent_token}
                    )
                    resp.raise_for_status()
                    cached_file.write_bytes(resp.content)
                return cached_file, target_ver
            except Exception as exc:
                logger.warning("Failed downloading scrcpy-server from %s: %s", url, exc)

        if local_server.is_file() and local_server.stat().st_size > 1000:
            return local_server, target_ver

        return None, target_ver

    async def start_stream(self, req: ScreenStartPayload) -> None:
        await self.stop_stream(req.serial)
        async with self._lock:
            task = asyncio.create_task(
                self._run_session_guarded(req),
                name=f"scrcpy-{req.serial}-{req.session_id[:6]}",
            )
            self._sessions[req.serial] = _ActiveScreenSession(
                serial=req.serial,
                session_id=req.session_id,
                task=task,
            )

    async def stop_stream(
        self, serial: str, session_id: Optional[str] = None
    ) -> None:
        async with self._lock:
            sess = self._sessions.get(serial)
            if sess is None:
                return
            if session_id is not None and sess.session_id != session_id:
                return
            self._sessions.pop(serial, None)
            task = sess.task

        task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task

    async def stop_all(self) -> None:
        async with self._lock:
            sessions = list(self._sessions.values())
            self._sessions.clear()

        for sess in sessions:
            sess.task.cancel()
        for sess in sessions:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await sess.task

    async def _report_error(self, req: ScreenStartPayload, msg: str) -> None:
        if self.send_best_effort is not None:
            with contextlib.suppress(Exception):
                await self.send_best_effort(
                    "screen.error",
                    ScreenErrorPayload(
                        session_id=req.session_id,
                        serial=req.serial,
                        error=msg,
                    ).model_dump(mode="json"),
                )

    async def _run_session_guarded(self, req: ScreenStartPayload) -> None:
        try:
            await self._run_session(req)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Screen session failed for %s: %s", req.serial, exc)
            await self._report_error(req, f"投屏异常: {exc}")
        finally:
            async with self._lock:
                cur = self._sessions.get(req.serial)
                if cur is not None and cur.session_id == req.session_id:
                    self._sessions.pop(req.serial, None)

    async def _run_session(self, req: ScreenStartPayload) -> None:
        ws_url = (
            f"{self.ws_base_url}/ws/agent/screen/{quote(req.serial, safe='')}"
            f"?token={quote(self.agent_token, safe='')}&session_id={quote(req.session_id, safe='')}"
        )
        host = urlparse(ws_url).hostname or ""
        proxy_arg = None if host in ("127.0.0.1", "localhost", "::1") else True
        async with websockets.connect(
            ws_url,
            ping_interval=20,
            ping_timeout=20,
            max_size=8 * 1024 * 1024,
            proxy=proxy_arg,
        ) as ws:
            server_path, version = await self.ensure_scrcpy_server(req)
            if server_path is None:
                await self._stream_screencap_fallback(
                    req,
                    ws,
                    "未配置 scrcpy-server，已自动降级为截图轮询预览 (~1.5 FPS)",
                )
                return

            try:
                await self.adb.push_file(req.serial, server_path, REMOTE_SCRCPY_SERVER, timeout=30.0)
            except Exception as exc:
                await self._stream_screencap_fallback(
                    req,
                    ws,
                    f"推送 scrcpy-server 失败 ({exc})，已降级为截图预览",
                )
                return

            tried_versions: set[str] = set()
            use_codec_options = True
            cur_version = version
            last_reason = ""

            for _attempt in range(3):
                tried_versions.add(cur_version)
                status, detail = await self._try_scrcpy_stream(
                    req, ws, cur_version, use_codec_options
                )
                if status == "ok":
                    return
                last_reason = detail
                mismatch_ver = extract_scrcpy_version_mismatch(detail)
                if mismatch_ver and mismatch_ver not in tried_versions:
                    logger.info(
                        "Retrying scrcpy-server on %s with detected version %s",
                        req.serial,
                        mismatch_ver,
                    )
                    cur_version = mismatch_ver
                    continue
                if use_codec_options and (
                    "codec_options" in detail.lower()
                    or "IllegalArgumentException" in detail
                    or "MediaCodec" in detail
                ):
                    use_codec_options = False
                    continue
                break

            await self._stream_screencap_fallback(
                req,
                ws,
                f"scrcpy H.264 启动失败 ({last_reason or '未知原因'})，已降级为截图预览",
            )

    async def _try_scrcpy_stream(
        self,
        req: ScreenStartPayload,
        ws: Any,
        version: str,
        use_codec_options: bool,
    ) -> tuple[str, str]:
        scid = f"{secrets.randbelow(0x7FFFFFFF) + 1:08x}"
        local_port = _pick_free_port()
        protocol_major = parse_scrcpy_major(version)

        await self.adb.forward_localabstract(req.serial, local_port, f"scrcpy_{scid}")
        shell_args = [
            f"CLASSPATH={REMOTE_SCRCPY_SERVER}",
            "app_process",
            "/",
            "com.genymobile.scrcpy.Server",
            version,
            f"scid={scid}",
            "tunnel_forward=true",
            "video=true",
            "audio=false",
            "control=false",
            "video_codec=h264",
            f"max_size={req.max_size}",
            f"max_fps={req.max_fps}",
            f"video_bit_rate={req.bit_rate}",
            "send_device_meta=false",
            "cleanup=false",
        ]
        if use_codec_options:
            shell_args.append("video_codec_options=i-frame-interval=2")

        proc = await self.adb.spawn_shell_stream(req.serial, shell_args)
        writer: Optional[asyncio.StreamWriter] = None

        async def _read_proc_output() -> str:
            if proc.stdout is None:
                return ""
            with contextlib.suppress(Exception):
                raw = await asyncio.wait_for(proc.stdout.read(4096), timeout=1.0)
                return raw.decode("utf-8", errors="replace").strip()
            return ""

        try:
            reader: Optional[asyncio.StreamReader] = None
            for _ in range(50):
                if proc.returncode is not None:
                    detail = await _read_proc_output()
                    return "retry", detail or f"scrcpy-server exited ({proc.returncode})"
                try:
                    reader, writer = await asyncio.open_connection("127.0.0.1", local_port)
                    dummy = await asyncio.wait_for(reader.readexactly(1), timeout=2.0)
                    if dummy:
                        break
                except (ConnectionRefusedError, OSError, asyncio.IncompleteReadError, asyncio.TimeoutError):
                    if writer is not None:
                        writer.close()
                        with contextlib.suppress(Exception):
                            await writer.wait_closed()
                        writer = None
                    await asyncio.sleep(0.1)
            else:
                detail = await _read_proc_output()
                return "retry", detail or "连接设备 scrcpy socket 超时"

            assert reader is not None

            width = 0
            height = 0
            streaming_notified = False
            codec_name = "h264"

            if protocol_major >= 5:
                codec_raw = await asyncio.wait_for(reader.readexactly(4), timeout=5.0)
                codec_id = struct.unpack(">I", codec_raw)[0]
                codec_name = _codec_id_to_name(codec_id)
            else:
                header_meta = await asyncio.wait_for(reader.readexactly(12), timeout=5.0)
                codec_id, width, height = struct.unpack(">III", header_meta)
                codec_name = _codec_id_to_name(codec_id)
                await ws.send(
                    json.dumps(
                        {
                            "type": "screen.meta",
                            "mode": "scrcpy",
                            "codec": codec_name,
                            "width": width,
                            "height": height,
                            "fps": req.max_fps,
                            "bit_rate": req.bit_rate,
                        }
                    )
                )
                await ws.send(
                    json.dumps(
                        {
                            "type": "screen.status",
                            "state": "streaming",
                            "message": f"scrcpy H.264 实时串流中 ({width}x{height})",
                        },
                        ensure_ascii=False,
                    )
                )
                streaming_notified = True

            while True:
                pkt_hdr = await reader.readexactly(12)
                frame_type, val1, val2 = parse_scrcpy_packet_header(
                    pkt_hdr, protocol_major=protocol_major
                )
                if frame_type == FRAME_SESSION:
                    width, height = val1, val2
                    await ws.send(
                        json.dumps(
                            {
                                "type": "screen.meta",
                                "mode": "scrcpy",
                                "codec": codec_name,
                                "width": width,
                                "height": height,
                                "fps": req.max_fps,
                                "bit_rate": req.bit_rate,
                            }
                        )
                    )
                    if not streaming_notified:
                        await ws.send(
                            json.dumps(
                                {
                                    "type": "screen.status",
                                    "state": "streaming",
                                    "message": f"scrcpy H.264 实时串流中 ({width}x{height})",
                                },
                                ensure_ascii=False,
                            )
                        )
                        streaming_notified = True
                    continue

                pts_us = val1
                pkt_size = val2
                payload = await reader.readexactly(pkt_size)
                if not streaming_notified:
                    await ws.send(
                        json.dumps(
                            {
                                "type": "screen.status",
                                "state": "streaming",
                                "message": "scrcpy H.264 实时串流中",
                            },
                            ensure_ascii=False,
                        )
                    )
                    streaming_notified = True
                await ws.send(encode_screen_frame(frame_type, pts_us, payload))

            return "ok", ""
        except (asyncio.IncompleteReadError, ConnectionResetError, BrokenPipeError):
            if proc.returncode is not None:
                detail = await _read_proc_output()
                return "retry", detail or "scrcpy stream closed"
            return "ok", ""
        except websockets.exceptions.ConnectionClosed:
            return "ok", ""
        finally:
            if writer is not None:
                writer.close()
                with contextlib.suppress(Exception):
                    await writer.wait_closed()
            if proc.returncode is None:
                proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), timeout=2.0)
                except asyncio.TimeoutError:
                    proc.kill()
                    with contextlib.suppress(Exception):
                        await proc.wait()
            with contextlib.suppress(Exception):
                await self.adb.remove_forward(req.serial, local_port)

    async def _stream_screencap_fallback(
        self, req: ScreenStartPayload, ws: Any, reason: str
    ) -> None:
        logger.warning("Using screencap fallback for %s: %s", req.serial, reason)
        await ws.send(
            json.dumps(
                {
                    "type": "screen.status",
                    "state": "fallback",
                    "message": reason,
                },
                ensure_ascii=False,
            )
        )
        await ws.send(
            json.dumps(
                {
                    "type": "screen.meta",
                    "mode": "screencap",
                    "codec": "png",
                    "width": 0,
                    "height": 0,
                    "fps": 2,
                    "bit_rate": 0,
                }
            )
        )
        while True:
            png_bytes = await self.adb.capture_screenshot_bytes(req.serial, timeout=5.0)
            if png_bytes:
                pts_us = int(time.monotonic() * 1_000_000)
                await ws.send(encode_screen_frame(FRAME_FALLBACK_PNG, pts_us, png_bytes))
            await asyncio.sleep(0.55)
