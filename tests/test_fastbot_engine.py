import asyncio
import io
import os
import sys
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from shared.protocol.config_schema import (
    FastbotOptions,
    MonkeyConfig,
    build_fastbot_command_args,
    format_engine_command_preview,
)
from shared.protocol.enums import EngineType

REPO_ROOT = Path(__file__).resolve().parents[1]
SERVER_ROOT = REPO_ROOT / "server"
AGENT_ROOT = REPO_ROOT / "agent"


def _load_agent_fastbot():
    for mod_name in list(sys.modules):
        if mod_name == "app" or mod_name.startswith("app."):
            del sys.modules[mod_name]
    if str(SERVER_ROOT) in sys.path:
        sys.path.remove(str(SERVER_ROOT))
    if str(AGENT_ROOT) in sys.path:
        sys.path.remove(str(AGENT_ROOT))
    sys.path.insert(0, str(AGENT_ROOT))
    from app.engines.fastbot import FastbotEngine

    return FastbotEngine


def _load_server_modules():
    for mod_name in list(sys.modules):
        if mod_name == "app" or mod_name.startswith("app."):
            del sys.modules[mod_name]
    if str(AGENT_ROOT) in sys.path:
        sys.path.remove(str(AGENT_ROOT))
    if str(SERVER_ROOT) in sys.path:
        sys.path.remove(str(SERVER_ROOT))
    sys.path.insert(0, str(SERVER_ROOT))


def _build_fastbot_zip(nested: bool = True) -> bytes:
    prefix = "Fastbot_Android-main/" if nested else ""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(f"{prefix}monkeyq.jar", b"jar-monkeyq")
        zf.writestr(f"{prefix}framework.jar", b"jar-framework")
        zf.writestr(f"{prefix}fastbot-thirdpart.jar", b"jar-thirdpart")
        zf.writestr(f"{prefix}libs/arm64-v8a/libfastbot_native.so", b"so-arm64")
        zf.writestr(f"{prefix}libs/armeabi-v7a/libfastbot_native.so", b"so-arm32")
    return buf.getvalue()


def test_fastbot_options_validation_and_command():
    with pytest.raises(ValueError, match="白名单与黑名单不能同时配置"):
        FastbotOptions(
            act_whitelist=["com.demo.A"],
            act_blacklist=["com.demo.B"],
        )

    with pytest.raises(ValueError, match="max.widget.black"):
        FastbotOptions(widget_blacklist="{invalid-json")

    with pytest.raises(ValueError, match="max.xpath.actions"):
        FastbotOptions(xpath_actions="not json")

    cfg = MonkeyConfig(
        package_name="com.demo.app",
        duration_sec=150,
        throttle_ms=600,
        verbosity=2,
        engine_extra={
            "agent_mode": "reuseq",
            "bugreport": True,
            "coverage": True,
            "act_blacklist": ["com.demo.app.PayActivity"],
            "widget_blacklist": '[{"xpath":"//*[@text=\\"退出\\"]"}]',
        },
    )
    args = build_fastbot_command_args(cfg, remote_output_dir="/sdcard/out_dir")
    assert args[0].startswith("CLASSPATH=/sdcard/fastbot-compat.jar:/sdcard/monkeyq.jar:")
    assert "com.android.commands.monkey.Monkey" in args
    assert "--running-minutes" in args
    assert args[args.index("--running-minutes") + 1] == "3"
    assert "--throttle" in args
    assert args[args.index("--throttle") + 1] == "600"
    assert "--coverage" in args
    assert "--act-blacklist-file" in args
    assert "/sdcard/abl.strings" in args
    assert "--output-directory" in args

    preview = format_engine_command_preview(EngineType.FASTBOT, cfg, serial="SN-123")
    assert preview.startswith("adb -s SN-123 shell CLASSPATH=/sdcard/fastbot-compat.jar:/sdcard/monkeyq.jar")


@pytest.mark.asyncio
async def test_fastbot_engine_prepare_run_cleanup(tmp_path: Path):
    FastbotEngine = _load_agent_fastbot()

    assets = tmp_path / "fastbot_assets"
    (assets / "libs" / "arm64-v8a").mkdir(parents=True)
    for jar in ("monkeyq.jar", "framework.jar", "fastbot-thirdpart.jar"):
        (assets / jar).write_bytes(b"jar")
    (assets / "libs" / "arm64-v8a" / "libfastbot_native.so").write_bytes(b"so")

    pushed: list[tuple[str, str]] = []
    removed: list[str] = []
    mkdirs: list[str] = []
    killed: list[str] = []

    class FakeStdout:
        def __init__(self):
            self._lines = [b"// Fastbot running\n", b"// Fastbot done\n"]

        async def readline(self):
            if self._lines:
                return self._lines.pop(0)
            return b""

    class FakeProc:
        def __init__(self):
            self.stdout = FakeStdout()
            self.returncode = None

        async def wait(self):
            self.returncode = 0
            return 0

        def terminate(self):
            self.returncode = 0

        def kill(self):
            self.returncode = -9

    class FakeAdb:
        async def kill_monkey(self, serial):
            killed.append(serial)
            return []

        async def clear_logcat(self, serial):
            return None

        async def keep_screen_awake(self, serial):
            return None

        async def push_file(self, serial, local_path: Path, remote_path: str):
            pushed.append((local_path.name, remote_path))

        async def get_device_abi(self, serial):
            return "arm64-v8a"

        async def remove_remote_path(self, serial, remote_path: str):
            removed.append(remote_path)

        async def mkdir_remote(self, serial, remote_path: str):
            mkdirs.append(remote_path)

        async def pull_path(self, serial, remote_path: str, local_path: Path):
            return True

        async def spawn_shell_stream(self, serial, shell_args):
            self.last_args = shell_args
            return FakeProc()

    adb = FakeAdb()
    engine = FastbotEngine(adb=adb, assets_dir=assets, run_id="run-fb-1")
    cfg = MonkeyConfig(
        package_name="com.demo.app",
        duration_sec=60,
        throttle_ms=500,
        engine_extra={
            "act_whitelist": ["com.demo.app.HomeActivity"],
            "max_config": "max.takeScreenshot = false",
        },
    )
    work_dir = tmp_path / "work"
    await engine.prepare("SN-FB", cfg, work_dir)

    assert ("fastbot-compat.jar", "/sdcard/fastbot-compat.jar") in pushed
    assert ("monkeyq.jar", "/sdcard/monkeyq.jar") in pushed
    assert ("framework.jar", "/sdcard/framework.jar") in pushed
    assert ("fastbot-thirdpart.jar", "/sdcard/fastbot-thirdpart.jar") in pushed
    assert ("libfastbot_native.so", "/data/local/tmp/arm64-v8a/libfastbot_native.so") in pushed
    assert "/data/local/tmp/arm64-v8a" in mkdirs
    assert ("awl.strings", "/sdcard/awl.strings") in pushed
    assert ("max.config", "/sdcard/max.config") in pushed
    assert "/sdcard/abl.strings" in removed
    assert "/sdcard/monkeyhub_fastbot_run-fb-1" in mkdirs

    lines_seen = []

    async def _on_line(line: str):
        lines_seen.append(line)

    stop_ev = asyncio.Event()
    rc = await engine.run(
        serial="SN-FB",
        cfg=cfg,
        seed_used=1,
        log_path=work_dir / "monkey.log",
        stop_event=stop_ev,
        on_line=_on_line,
    )
    assert rc == 0
    assert len(lines_seen) == 2
    assert "com.android.commands.monkey.Monkey" in adb.last_args
    assert len(killed) >= 2

    await engine.cleanup("SN-FB")


def test_fastbot_bundle_upload_dispatch_and_report_e2e(tmp_path: Path):
    _load_server_modules()
    db_file = tmp_path / "fastbot_e2e.db"
    storage_dir = tmp_path / "storage"
    os.environ["MONKEYHUB_DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["MONKEYHUB_STORAGE_DIR"] = str(storage_dir)

    import app.db.session as db_session_mod
    from app.config import settings
    from app.db.session import create_engine_and_sessionmaker
    from app.main import create_app
    from app.services.notifier import alert_service
    from app.services.scheduler_service import scheduler_service
    from app.ws.manager import ws_manager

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

    app = create_app()
    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login",
            json={"username": settings.admin_username, "password": settings.admin_password},
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        # 1. Upload nested Fastbot zip & check status + agent download
        up_resp = client.post(
            "/api/engines/fastbot/upload",
            headers=headers,
            files={"file": ("Fastbot_Android.zip", _build_fastbot_zip(nested=True), "application/zip")},
        )
        assert up_resp.status_code == 201
        fb_status = up_resp.json()
        assert fb_status["ready"] is True
        assert fb_status["source"] == "uploaded"
        assert fb_status["abis"] == ["arm64-v8a", "armeabi-v7a"]
        bundle_md5 = fb_status["md5"]

        dl_resp = client.get(
            "/api/files/engines/fastbot/bundle",
            headers={"X-Agent-Token": settings.agent_token},
        )
        assert dl_resp.status_code == 200

        # 2. Verify built-in Fastbot template exists
        tpls = client.get("/api/templates", headers=headers).json()
        assert any(t["engine_type"] == "fastbot" for t in tpls)

        # 3. Connect agent & device
        with client.websocket_connect(f"/ws/agent?token={settings.agent_token}") as agent_ws:
            agent_ws.send_json(
                {
                    "type": "agent.register",
                    "payload": {
                        "agent_id": "ag-fb",
                        "name": "pc-fb",
                        "supported_engines": ["adb_monkey", "fastbot"],
                    },
                }
            )
            agent_ws.send_json(
                {
                    "type": "device.sync",
                    "payload": {
                        "agent_id": "ag-fb",
                        "devices": [{"serial": "SN-FB-01", "adb_state": "device"}],
                    },
                }
            )
            for _ in range(30):
                devs = client.get("/api/devices", headers=headers).json()
                if any(d["serial"] == "SN-FB-01" for d in devs):
                    break
                time.sleep(0.05)

            # Fastbot task without package_name must be rejected with 422
            bad_task = client.post(
                "/api/tasks",
                headers=headers,
                json={
                    "name": "缺少包名",
                    "engine_type": "fastbot",
                    "default_config": {"package_name": "", "duration_sec": 60},
                    "devices": [{"serial": "SN-FB-01"}],
                },
            )
            assert bad_task.status_code == 422

            # Valid Fastbot task dispatch includes bundle url & md5
            ok_task = client.post(
                "/api/tasks",
                headers=headers,
                json={
                    "name": "Fastbot E2E",
                    "engine_type": "fastbot",
                    "default_config": {
                        "package_name": "com.demo.shop",
                        "duration_sec": 120,
                        "throttle_ms": 500,
                        "engine_extra": {"agent_mode": "reuseq", "bugreport": True},
                    },
                    "devices": [{"serial": "SN-FB-01"}],
                },
            )
            assert ok_task.status_code == 201
            task_id = ok_task.json()["id"]

            dispatch = agent_ws.receive_json()
            assert dispatch["type"] == "task.dispatch"
            assert dispatch["payload"]["engine_type"] == "fastbot"
            assert dispatch["payload"]["engine_bundle_url"] == "/api/files/engines/fastbot/bundle"
            assert dispatch["payload"]["engine_bundle_md5"] == bundle_md5

            run_id = dispatch["payload"]["run_id"]
            agent_ws.send_json(
                {"type": "run.status", "payload": {"run_id": run_id, "status": "COMPLETED"}}
            )
            for _ in range(30):
                rep = client.get(f"/api/tasks/{task_id}/report", headers=headers).json()
                if rep["task"]["status"] == "COMPLETED":
                    break
                time.sleep(0.05)

            html_rep = client.get(
                f"/api/tasks/{task_id}/report/download?format=html", headers=headers
            )
            assert html_rep.status_code == 200
            assert "CLASSPATH=/sdcard/fastbot-compat.jar:/sdcard/monkeyq.jar" in html_rep.text

            # 4. Schedule creation & manual trigger with Fastbot
            sch = client.post(
                "/api/schedules",
                headers=headers,
                json={
                    "name": "Fastbot 夜间遍历",
                    "cron_expr": "0 3 * * *",
                    "engine_type": "fastbot",
                    "default_config": {"package_name": "com.demo.shop", "duration_sec": 180},
                },
            )
            assert sch.status_code == 201
            trig = client.post(f"/api/schedules/{sch.json()['id']}/trigger", headers=headers)
            assert trig.status_code == 200
            assert trig.json()["triggered"] is True
