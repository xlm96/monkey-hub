import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]
SERVER_ROOT = REPO_ROOT / "server"


def test_task_list_filters(tmp_path: Path):
    for mod_name in list(sys.modules):
        if mod_name == "app" or mod_name.startswith("app."):
            del sys.modules[mod_name]
    sys.path.insert(0, str(SERVER_ROOT))

    db_file = tmp_path / "test_filters.db"
    storage_dir = tmp_path / "storage"
    os.environ["MONKEYHUB_DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["MONKEYHUB_STORAGE_DIR"] = str(storage_dir)

    from app.config import settings
    import app.db.session as db_session_mod
    from app.db.models import Agent, Device, StressTask, TaskDeviceRun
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

        # Seed deterministic tasks with distinct timestamps, packages, and issue counts
        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        t_old = now_naive - timedelta(days=5)
        t_mid = now_naive - timedelta(hours=6)
        t_new = now_naive - timedelta(minutes=30)

        async def _seed():
            async with test_session_factory() as db:
                db.add(Agent(id="ag-1", name="pc-1", status="ONLINE"))
                db.add_all(
                    [
                        Device(serial="dev-1", agent_id="ag-1", status="IDLE"),
                        Device(serial="R58M123456", agent_id="ag-1", status="IDLE"),
                    ]
                )
                db.add_all(
                    [
                        StressTask(
                            id="t-1",
                            name="旧任务-Shop-无异常",
                            package_name="com.example.shop",
                            status="COMPLETED",
                            created_at=t_old,
                        ),
                        StressTask(
                            id="t-2",
                            name="近期任务-Video-有Crash",
                            package_name="com.example.video",
                            status="COMPLETED",
                            created_at=t_mid,
                        ),
                        StressTask(
                            id="t-3",
                            name="最新任务-单机覆写包名-无异常",
                            package_name="",
                            status="COMPLETED",
                            created_at=t_new,
                        ),
                    ]
                )
                db.add_all(
                    [
                        TaskDeviceRun(
                            id="r-1",
                            task_id="t-1",
                            device_serial="dev-1",
                            agent_id="ag-1",
                            effective_config_json={"package_name": "com.example.shop"},
                            crash_count=0,
                            anr_count=0,
                            native_crash_count=0,
                            status="COMPLETED",
                        ),
                        TaskDeviceRun(
                            id="r-2",
                            task_id="t-2",
                            device_serial="dev-1",
                            agent_id="ag-1",
                            effective_config_json={"package_name": "com.example.video"},
                            started_at=t_mid,
                            ended_at=t_mid + timedelta(seconds=125),
                            crash_count=2,
                            anr_count=0,
                            native_crash_count=0,
                            status="COMPLETED",
                        ),
                        TaskDeviceRun(
                            id="r-2b",
                            task_id="t-2",
                            device_serial="R58M123456",
                            agent_id="ag-1",
                            effective_config_json={"package_name": "com.example.video"},
                            started_at=t_mid,
                            ended_at=t_mid + timedelta(seconds=120),
                            crash_count=0,
                            anr_count=0,
                            native_crash_count=0,
                            status="COMPLETED",
                        ),
                        TaskDeviceRun(
                            id="r-3",
                            task_id="t-3",
                            device_serial="dev-1",
                            agent_id="ag-1",
                            effective_config_json={"package_name": "com.override.music"},
                            crash_count=0,
                            anr_count=0,
                            native_crash_count=0,
                            status="COMPLETED",
                        ),
                    ]
                )
                await db.commit()

        asyncio.run(_seed())

        # 1. All tasks
        all_tasks = client.get("/api/tasks", headers=headers).json()
        assert [t["id"] for t in all_tasks] == ["t-3", "t-2", "t-1"]

        # 2. Filter by package_name (case-insensitive & matches per-device override)
        by_video = client.get("/api/tasks", headers=headers, params={"package_name": "VIDEO"}).json()
        assert [t["id"] for t in by_video] == ["t-2"]

        by_override = client.get("/api/tasks", headers=headers, params={"package_name": "override.music"}).json()
        assert [t["id"] for t in by_override] == ["t-3"]

        # 3. Filter by has_issue
        with_issue = client.get("/api/tasks", headers=headers, params={"has_issue": "true"}).json()
        assert [t["id"] for t in with_issue] == ["t-2"]
        assert with_issue[0]["has_issue"] is True

        no_issue = client.get("/api/tasks", headers=headers, params={"has_issue": "false"}).json()
        assert [t["id"] for t in no_issue] == ["t-3", "t-1"]
        assert all(t["has_issue"] is False for t in no_issue)

        # 4. Filter by time range (using timezone-aware ISO strings, both Z and +08:00)
        start_utc_z = (now_naive - timedelta(days=1)).replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
        end_plus8 = (now_naive + timedelta(hours=8) - timedelta(hours=1)).replace(
            tzinfo=timezone(timedelta(hours=8))
        ).isoformat()
        in_range = client.get(
            "/api/tasks",
            headers=headers,
            params={"start_time": start_utc_z, "end_time": end_plus8},
        ).json()
        assert [t["id"] for t in in_range] == ["t-2"]

        # 5. Combined filter
        combined = client.get(
            "/api/tasks",
            headers=headers,
            params={"start_time": start_utc_z, "has_issue": "false"},
        ).json()
        assert [t["id"] for t in combined] == ["t-3"]

        # 6. Verify device_serials & device_serial filter
        t2_list_item = next(t for t in all_tasks if t["id"] == "t-2")
        assert t2_list_item["device_serials"] == ["R58M123456", "dev-1"]
        assert t2_list_item["duration_sec"] == 125

        by_sn = client.get("/api/tasks", headers=headers, params={"device_serial": "r58m123"}).json()
        assert [t["id"] for t in by_sn] == ["t-2"]

        by_sn_and_no_issue = client.get(
            "/api/tasks",
            headers=headers,
            params={"device_serial": "dev-1", "has_issue": "false"},
        ).json()
        assert [t["id"] for t in by_sn_and_no_issue] == ["t-3", "t-1"]

        # 7. Verify actual duration_sec on detail and dashboard
        t2_detail = client.get("/api/tasks/t-2", headers=headers).json()
        assert t2_detail["duration_sec"] == 125
        assert {r["device_serial"]: r["duration_sec"] for r in t2_detail["runs"]} == {
            "R58M123456": 120,
            "dev-1": 125,
        }
        dash = client.get("/api/dashboard/summary", headers=headers).json()
        dash_t2 = next(t for t in dash["recent_tasks"] if t["id"] == "t-2")
        assert dash_t2["duration_sec"] == 125

        # 8. Seed a FAILED task and verify failure_reasons & error_summary across endpoints
        async def _seed_failed():
            async with test_session_factory() as db:
                db.add(
                    StressTask(
                        id="t-fail",
                        name="失败原因测试任务",
                        package_name="com.fail.app",
                        engine_type="fastbot",
                        default_config_json={},
                        status="FAILED",
                        created_at=now_naive + timedelta(minutes=1),
                    )
                )
                db.add(
                    TaskDeviceRun(
                        id="r-fail",
                        task_id="t-fail",
                        device_serial="dev-1",
                        agent_id="ag-1",
                        effective_config_json={"package_name": "com.fail.app"},
                        status="FAILED",
                        error_msg="压测进程异常退出 (exit code 137)\njava.lang.SecurityException: Permission denial",
                    )
                )
                await db.commit()

        asyncio.run(_seed_failed())

        list_after = client.get("/api/tasks", headers=headers).json()
        fail_item = next(t for t in list_after if t["id"] == "t-fail")
        assert fail_item["error_summary"].startswith("dev-1: 压测进程异常退出 (exit code 137)")
        assert len(fail_item["failure_reasons"]) == 1
        assert "SecurityException" in fail_item["failure_reasons"][0]["error_msg"]

        dash_after = client.get("/api/dashboard/summary", headers=headers).json()
        dash_fail = next(t for t in dash_after["recent_tasks"] if t["id"] == "t-fail")
        assert len(dash_fail["failure_reasons"]) == 1

        fail_report = client.get("/api/tasks/t-fail/report", headers=headers).json()
        assert "SecurityException" in fail_report["device_runs"][0]["error_msg"]
        fail_html = client.get("/api/tasks/t-fail/report/download?format=html", headers=headers)
        assert fail_html.status_code == 200
        assert "SecurityException" in fail_html.text
