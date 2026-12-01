import asyncio
import io
import json
import os
import sys
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]
SERVER_ROOT = REPO_ROOT / "server"


def test_report_download_html_zip_json(tmp_path: Path):
    for mod_name in list(sys.modules):
        if mod_name == "app" or mod_name.startswith("app."):
            del sys.modules[mod_name]
    sys.path.insert(0, str(SERVER_ROOT))

    db_file = tmp_path / "test_export.db"
    storage_dir = tmp_path / "storage"
    os.environ["MONKEYHUB_DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["MONKEYHUB_STORAGE_DIR"] = str(storage_dir)

    from app.config import settings
    import app.db.session as db_session_mod
    from app.db.models import Agent, Device, IssueEvent, StressTask, TaskDeviceRun
    from app.db.session import create_engine_and_sessionmaker
    from app.main import create_app
    from app.ws.manager import ws_manager

    settings.database_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    settings.storage_dir = str(storage_dir)

    test_engine, test_session_factory = create_engine_and_sessionmaker(settings.database_url)
    db_session_mod.engine = test_engine
    db_session_mod.AsyncSessionLocal = test_session_factory
    ws_manager.set_session_factory(test_session_factory)
    ws_manager.agents.clear()
    ws_manager.log_subscribers.clear()

    app = create_app()

    with TestClient(app) as client:
        login_resp = client.post(
            "/api/auth/login",
            json={"username": settings.admin_username, "password": settings.admin_password},
        )
        assert login_resp.status_code == 200
        headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

        # Seed a task, run, issue, log file, and png screenshot
        run_dir = storage_dir / "runs" / "run-exp-1"
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "monkey.log").write_text("Events injected: 1234\n", encoding="utf-8")
        (run_dir / "crash.png").write_bytes(b"\x89PNG\r\n\x1a\nfake-png-bytes")

        async def _seed():
            async with test_session_factory() as db:
                db.add(Agent(id="ag-exp", name="pc-exp", status="ONLINE"))
                db.add(Device(serial="dev-exp-1", agent_id="ag-exp", brand="Pixel", model="8", android_version="14", status="IDLE"))
                db.add(
                    StressTask(
                        id="task-exp-1",
                        name="稳定性导出测试<script>",
                        package_name="com.demo.export",
                        status="COMPLETED",
                    )
                )
                db.add(
                    TaskDeviceRun(
                        id="run-exp-1",
                        task_id="task-exp-1",
                        device_serial="dev-exp-1",
                        agent_id="ag-exp",
                        effective_config_json={"package_name": "com.demo.export"},
                        seed_used=8888,
                        status="COMPLETED",
                        crash_count=1,
                        monkey_log_path="runs/run-exp-1/monkey.log",
                    )
                )
                db.add(
                    IssueEvent(
                        id="iss-1",
                        run_id="run-exp-1",
                        device_serial="dev-exp-1",
                        issue_type="CRASH",
                        fingerprint="fp_export_1",
                        summary="NullPointerException in Export",
                        stack_trace="java.lang.NullPointerException",
                        log_excerpt="FATAL EXCEPTION: main",
                        screenshot_path="runs/run-exp-1/crash.png",
                    )
                )
                await db.commit()

        asyncio.run(_seed())

        # 1. HTML download (verifies escaping & embedded base64 screenshot)
        html_resp = client.get("/api/tasks/task-exp-1/report/download", headers=headers)
        assert html_resp.status_code == 200
        assert "attachment;" in html_resp.headers["content-disposition"]
        assert ".html" in html_resp.headers["content-disposition"]
        html_body = html_resp.text
        assert "&lt;script&gt;" in html_body
        assert "<script>" not in html_body
        assert "NullPointerException in Export" in html_body
        assert "data:image/png;base64," in html_body

        # 2. JSON download
        json_resp = client.get("/api/tasks/task-exp-1/report/download", params={"format": "json"}, headers=headers)
        assert json_resp.status_code == 200
        parsed = json.loads(json_resp.text)
        assert parsed["task"]["id"] == "task-exp-1"
        assert parsed["summary"]["total_crash"] == 1

        # 3. ZIP download
        zip_resp = client.get("/api/tasks/task-exp-1/report/download", params={"format": "zip"}, headers=headers)
        assert zip_resp.status_code == 200
        with zipfile.ZipFile(io.BytesIO(zip_resp.content)) as zf:
            names = set(zf.namelist())
            assert "report.html" in names
            assert "report.json" in names
            assert "logs/dev-exp-1_run-exp-1_monkey.log" in names
            assert "screenshots/dev-exp-1_crash.png" in names
