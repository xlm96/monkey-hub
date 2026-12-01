import asyncio
import contextlib
import io
import json
import struct
import sys
import time
import zipfile
from pathlib import Path
from typing import Optional

import pytest
import websockets
from fastapi.testclient import TestClient

from shared.protocol.messages import ScreenStartPayload

REPO_ROOT = Path(__file__).resolve().parents[1]
SERVER_ROOT = REPO_ROOT / "server"
AGENT_ROOT = REPO_ROOT / "agent"


def _load_agent_screen():
    for mod_name in list(sys.modules):
        if mod_name == "app" or mod_name.startswith("app."):
            del sys.modules[mod_name]
    if str(SERVER_ROOT) in sys.path:
        sys.path.remove(str(SERVER_ROOT))
    if str(AGENT_ROOT) in sys.path:
        sys.path.remove(str(AGENT_ROOT))
    sys.path.insert(0, str(AGENT_ROOT))
    from app.screen import scrcpy_streamer

    return scrcpy_streamer


def _load_server_modules():
    for mod_name in list(sys.modules):
        if mod_name == "app" or mod_name.startswith("app."):
            del sys.modules[mod_name]
    if str(AGENT_ROOT) in sys.path:
        sys.path.remove(str(AGENT_ROOT))
    if str(SERVER_ROOT) in sys.path:
        sys.path.remove(str(SERVER_ROOT))
    sys.path.insert(0, str(SERVER_ROOT))


def _make_fake_scrcpy_server_jar() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("classes.dex", b"dex\n035\x00com/genymobile/scrcpy/Server" + b"\x00" * 1200)
    return buf.getvalue()


def test_scrcpy_protocol_and_version_mismatch():
    mod = _load_agent_screen()

    # v3 packet flags
    h_cfg = struct.pack(">QI", mod.SC_V3_FLAG_CONFIG | 0, 12)
    assert mod.parse_scrcpy_packet_header(h_cfg, protocol_major=3) == (mod.FRAME_CONFIG, 0, 12)

    h_key = struct.pack(">QI", mod.SC_V3_FLAG_KEY_FRAME | 12345, 512)
    assert mod.parse_scrcpy_packet_header(h_key, protocol_major=3) == (mod.FRAME_KEYFRAME, 12345, 512)

    h_delta = struct.pack(">QI", 99999, 64)
    assert mod.parse_scrcpy_packet_header(h_delta, protocol_major=3) == (mod.FRAME_DELTA, 99999, 64)

    # v5 packet flags (session + config + keyframe + delta)
    h_sess = struct.pack(">III", 0x80000001, 720, 1600)
    assert mod.parse_scrcpy_packet_header(h_sess, protocol_major=5) == (mod.FRAME_SESSION, 720, 1600)

    h_v5_cfg = struct.pack(">QI", mod.SC_V5_FLAG_CONFIG | 0, 24)
    assert mod.parse_scrcpy_packet_header(h_v5_cfg, protocol_major=5) == (mod.FRAME_CONFIG, 0, 24)

    h_v5_key = struct.pack(">QI", mod.SC_V5_FLAG_KEY_FRAME | 2222, 1024)
    assert mod.parse_scrcpy_packet_header(h_v5_key, protocol_major=5) == (mod.FRAME_KEYFRAME, 2222, 1024)

    encoded = mod.encode_screen_frame(mod.FRAME_KEYFRAME, 55555, b"\x00\x00\x00\x01\x65abc")
    ft, pts, payload = mod.decode_screen_frame(encoded)
    assert ft == mod.FRAME_KEYFRAME
    assert pts == 55555
    assert payload == b"\x00\x00\x00\x01\x65abc"

    assert (
        mod.extract_scrcpy_version_mismatch(
            "ERROR: The server version (3.1) does not match the client (5.0.1)"
        )
        == "3.1"
    )


@pytest.mark.asyncio
async def test_scrcpy_manager_streams_from_mock_server(tmp_path: Path):
    mod = _load_agent_screen()

    scrcpy_dir = tmp_path / "assets_scrcpy"
    scrcpy_dir.mkdir()
    (scrcpy_dir / "scrcpy-server").write_bytes(_make_fake_scrcpy_server_jar())
    (scrcpy_dir / "VERSION").write_text("5.0.1", encoding="utf-8")

    forwarded: list[tuple[int, str]] = []
    removed_forwards: list[int] = []
    pushed: list[tuple[str, str]] = []
    mock_tcp_port: Optional[int] = None

    class FakeProc:
        def __init__(self):
            self.returncode: Optional[int] = None
            self.stdout = None

        def terminate(self):
            self.returncode = 0

        def kill(self):
            self.returncode = -9

        async def wait(self):
            return self.returncode or 0

    class FakeAdb:
        async def push_file(self, serial: str, local_path: Path, remote_path: str, timeout: float = 30.0):
            pushed.append((local_path.name, remote_path))

        async def forward_localabstract(self, serial: str, local_port: int, remote_name: str):
            forwarded.append((local_port, remote_name))

        async def remove_forward(self, serial: str, local_port: int):
            removed_forwards.append(local_port)

        async def spawn_shell_stream(self, serial: str, shell_args: list[str]):
            assert "com.genymobile.scrcpy.Server" in shell_args
            return FakeProc()

        async def capture_screenshot_bytes(self, serial: str, timeout: float = 5.0):
            return None

    received_texts: list[str] = []
    received_bins: list[bytes] = []
    got_frames = asyncio.Event()

    async def ws_handler(websocket):
        try:
            async for msg in websocket:
                if isinstance(msg, bytes):
                    received_bins.append(msg)
                    if len(received_bins) >= 3:
                        got_frames.set()
                else:
                    received_texts.append(msg)
        except websockets.exceptions.ConnectionClosed:
            pass

    ws_server = await websockets.serve(ws_handler, "127.0.0.1", 0)
    ws_port = ws_server.sockets[0].getsockname()[1]

    async def handle_mock_scrcpy(_reader, writer):
        try:
            # dummy byte + v5 4-byte codec id ('h264')
            writer.write(b"\x00" + b"h264")
            # v5 session meta: 720x1600
            writer.write(struct.pack(">III", 0x80000001, 720, 1600))
            # SPS/PPS config packet
            sps_pps = b"\x00\x00\x00\x01\x67\x42\xe0\x1f\x00\x00\x00\x01\x68\xce\x3c\x80"
            writer.write(struct.pack(">QI", mod.SC_V5_FLAG_CONFIG | 0, len(sps_pps)) + sps_pps)
            # Keyframe
            idr = b"\x00\x00\x00\x01\x65idrdata"
            writer.write(struct.pack(">QI", mod.SC_V5_FLAG_KEY_FRAME | 1000, len(idr)) + idr)
            # Delta frame
            delta = b"\x00\x00\x00\x01\x41delta"
            writer.write(struct.pack(">QI", 33000, len(delta)) + delta)
            await writer.drain()
            await asyncio.sleep(0.5)
        finally:
            writer.close()

    tcp_server = await asyncio.start_server(handle_mock_scrcpy, "127.0.0.1", 0)
    mock_tcp_port = tcp_server.sockets[0].getsockname()[1]

    orig_pick = mod._pick_free_port
    mod._pick_free_port = lambda: mock_tcp_port  # type: ignore[assignment]
    try:
        mgr = mod.ScrcpyManager(
            adb=FakeAdb(),  # type: ignore[arg-type]
            work_root=tmp_path / "work",
            http_base_url=f"http://127.0.0.1:{ws_port}",
            ws_base_url=f"ws://127.0.0.1:{ws_port}",
            agent_token="test-token",
            scrcpy_dir=scrcpy_dir,
        )
        await mgr.start_stream(
            ScreenStartPayload(
                session_id="sid-1",
                serial="SN-MOCK",
                max_size=720,
                max_fps=15,
                bit_rate=2_000_000,
            )
        )
        await asyncio.wait_for(got_frames.wait(), timeout=5.0)
        await mgr.stop_all()
    finally:
        mod._pick_free_port = orig_pick
        tcp_server.close()
        await tcp_server.wait_closed()
        ws_server.close()
        await ws_server.wait_closed()

    assert pushed == [("scrcpy-server", mod.REMOTE_SCRCPY_SERVER)]
    assert forwarded and forwarded[0][0] == mock_tcp_port
    assert removed_forwards == [mock_tcp_port]

    metas = [json.loads(t) for t in received_texts if '"screen.meta"' in t]
    assert metas and metas[0]["width"] == 720 and metas[0]["height"] == 1600

    decoded = [mod.decode_screen_frame(b) for b in received_bins[:3]]
    assert decoded[0][0] == mod.FRAME_CONFIG
    assert decoded[1] == (mod.FRAME_KEYFRAME, 1000, b"\x00\x00\x00\x01\x65idrdata")
    assert decoded[2] == (mod.FRAME_DELTA, 33000, b"\x00\x00\x00\x01\x41delta")


@pytest.mark.asyncio
async def test_scrcpy_manager_fallback_screencap(tmp_path: Path):
    mod = _load_agent_screen()
    empty_dir = tmp_path / "missing_scrcpy"
    empty_dir.mkdir()

    class FakeAdb:
        async def capture_screenshot_bytes(self, serial: str, timeout: float = 5.0):
            return b"\x89PNG\r\n\x1a\n" + b"0" * 120

    got_png = asyncio.Event()
    received_texts: list[str] = []
    received_bins: list[bytes] = []

    async def ws_handler(websocket):
        try:
            async for msg in websocket:
                if isinstance(msg, bytes):
                    received_bins.append(msg)
                    got_png.set()
                else:
                    received_texts.append(msg)
        except websockets.exceptions.ConnectionClosed:
            pass

    ws_server = await websockets.serve(ws_handler, "127.0.0.1", 0)
    ws_port = ws_server.sockets[0].getsockname()[1]

    try:
        mgr = mod.ScrcpyManager(
            adb=FakeAdb(),  # type: ignore[arg-type]
            work_root=tmp_path / "work",
            http_base_url=f"http://127.0.0.1:{ws_port}",
            ws_base_url=f"ws://127.0.0.1:{ws_port}",
            agent_token="test-token",
            scrcpy_dir=empty_dir,
        )
        await mgr.start_stream(ScreenStartPayload(session_id="sid-fb", serial="SN-FB"))
        await asyncio.wait_for(got_png.wait(), timeout=5.0)
        await mgr.stop_all()
    finally:
        ws_server.close()
        await ws_server.wait_closed()

    assert any('"fallback"' in t for t in received_texts)
    ft, _pts, png = mod.decode_screen_frame(received_bins[0])
    assert ft == mod.FRAME_FALLBACK_PNG
    assert png.startswith(b"\x89PNG")


def test_scrcpy_server_upload_and_multi_viewer_relay_e2e(tmp_path: Path):
    _load_server_modules()
    db_file = tmp_path / "screen_test.db"
    storage_dir = tmp_path / "storage"

    from app.config import settings
    from app.db import session as db_session_mod
    from app.db.session import create_engine_and_sessionmaker
    from app.main import create_app
    from app.services.notifier import alert_service
    from app.services.scheduler_service import scheduler_service
    from app.ws.manager import ws_manager
    from app.ws.screen_hub import FRAME_CONFIG, FRAME_DELTA, FRAME_KEYFRAME, screen_hub

    settings.database_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    settings.storage_dir = str(storage_dir)
    test_engine, test_factory = create_engine_and_sessionmaker(settings.database_url)
    db_session_mod.engine = test_engine
    db_session_mod.AsyncSessionLocal = test_factory
    ws_manager.set_session_factory(test_factory)
    alert_service.set_session_factory(test_factory)
    scheduler_service.set_session_factory(test_factory)
    ws_manager.agents.clear()
    ws_manager.log_subscribers.clear()
    screen_hub._sessions.clear()

    app = create_app()
    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login",
            json={"username": settings.admin_username, "password": settings.admin_password},
        )
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Upload scrcpy-server jar & check download endpoint
        up = client.post(
            "/api/engines/scrcpy/upload",
            headers=headers,
            files={"file": ("scrcpy-server-v5.0.1", _make_fake_scrcpy_server_jar(), "application/java-archive")},
        )
        assert up.status_code == 201
        st_data = up.json()
        assert st_data["ready"] is True
        assert st_data["source"] == "uploaded"
        assert st_data["version"] == "5.0.1"

        dl = client.get(
            "/api/files/engines/scrcpy/server",
            headers={"X-Agent-Token": settings.agent_token},
        )
        assert dl.status_code == 200

        # 2. Register agent & online device
        with client.websocket_connect(f"/ws/agent?token={settings.agent_token}") as agent_ws:
            agent_ws.send_json(
                {
                    "type": "agent.register",
                    "payload": {"agent_id": "ag-scr", "name": "pc-scr"},
                }
            )
            agent_ws.send_json(
                {
                    "type": "device.sync",
                    "payload": {
                        "agent_id": "ag-scr",
                        "devices": [{"serial": "SN-SCR-01", "adb_state": "device"}],
                    },
                }
            )
            for _ in range(30):
                devs = client.get("/api/devices", headers=headers).json()
                if any(d["serial"] == "SN-SCR-01" for d in devs):
                    break
                time.sleep(0.05)

            # 3. Viewer 1 joins -> server sends screen.start to Agent
            with client.websocket_connect(
                f"/ws/devices/SN-SCR-01/screen?token={token}&max_size=720&max_fps=15"
            ) as viewer1:
                v1_status = viewer1.receive_json()
                assert v1_status["type"] == "screen.status"
                assert v1_status["state"] == "starting"

                start_env = agent_ws.receive_json()
                assert start_env["type"] == "screen.start"
                sid = start_env["payload"]["session_id"]
                assert start_env["payload"]["scrcpy_server_url"] == "/api/files/engines/scrcpy/server"
                assert start_env["payload"]["scrcpy_version"] == "5.0.1"

                # 4. Agent opens binary screen WS and sends meta + GOP frames
                with client.websocket_connect(
                    f"/ws/agent/screen/SN-SCR-01?token={settings.agent_token}&session_id={sid}"
                ) as agent_screen_ws:
                    agent_screen_ws.send_json(
                        {
                            "type": "screen.meta",
                            "mode": "scrcpy",
                            "codec": "h264",
                            "width": 720,
                            "height": 1600,
                            "fps": 15,
                            "bit_rate": 2000000,
                        }
                    )
                    cfg_frame = struct.pack(">BQ", FRAME_CONFIG, 0) + b"\x00\x00\x00\x01\x67sps"
                    key_frame = struct.pack(">BQ", FRAME_KEYFRAME, 1000) + b"\x00\x00\x00\x01\x65idr"
                    delta_frame = struct.pack(">BQ", FRAME_DELTA, 2000) + b"\x00\x00\x00\x01\x41p"
                    agent_screen_ws.send_bytes(cfg_frame)
                    agent_screen_ws.send_bytes(key_frame)
                    agent_screen_ws.send_bytes(delta_frame)

                    assert viewer1.receive_json()["type"] == "screen.meta"
                    assert viewer1.receive_bytes() == cfg_frame
                    assert viewer1.receive_bytes() == key_frame
                    assert viewer1.receive_bytes() == delta_frame

                    # 5. Viewer 2 joins same device -> NO duplicate screen.start; receives replayed GOP
                    with client.websocket_connect(
                        f"/ws/devices/SN-SCR-01/screen?token={token}"
                    ) as viewer2:
                        assert viewer2.receive_json()["type"] == "screen.status"
                        v2_meta = viewer2.receive_json()
                        assert v2_meta["type"] == "screen.meta"
                        assert v2_meta["width"] == 720
                        assert viewer2.receive_bytes() == cfg_frame
                        assert viewer2.receive_bytes() == key_frame
                        assert viewer2.receive_bytes() == delta_frame

                    # Viewer 2 left, Viewer 1 still connected -> session still active
                    assert screen_hub.has_session("SN-SCR-01") is True

            # Last viewer disconnected -> Agent receives screen.stop & session cleaned up
            stop_env = agent_ws.receive_json()
            assert stop_env["type"] == "screen.stop"
            assert stop_env["payload"]["session_id"] == sid
            assert stop_env["payload"]["serial"] == "SN-SCR-01"
            assert screen_hub.has_session("SN-SCR-01") is False
