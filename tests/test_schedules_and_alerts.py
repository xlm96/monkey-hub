import os
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]
SERVER_ROOT = REPO_ROOT / "server"


def _load_server_modules():
    for mod_name in list(sys.modules):
        if mod_name == "app" or mod_name.startswith("app."):
            del sys.modules[mod_name]
    if str(SERVER_ROOT) in sys.path:
        sys.path.remove(str(SERVER_ROOT))
    sys.path.insert(0, str(SERVER_ROOT))


def test_schedules_perf_metrics_and_email_alerts(tmp_path: Path, monkeypatch):
    _load_server_modules()
    db_file = tmp_path / "phase2.db"
    storage_dir = tmp_path / "storage"
    os.environ["MONKEYHUB_DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["MONKEYHUB_STORAGE_DIR"] = str(storage_dir)

    import app.db.session as db_session_mod
    import app.services.notifier as notifier_mod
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
    alert_service._sent_issue_keys.clear()
    alert_service._last_temp_alert.clear()
    scheduler_service.set_session_factory(test_factory)
    ws_manager.agents.clear()
    ws_manager.log_subscribers.clear()

    sent_emails: list[dict] = []

    def fake_send_smtp_sync(**kwargs):
        sent_emails.append(kwargs)

    monkeypatch.setattr(notifier_mod, "_send_smtp_sync", fake_send_smtp_sync)

    app = create_app()
    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login",
            json={"username": settings.admin_username, "password": settings.admin_password},
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        # 1. Configure SMTP Email Alerts & verify password masking + test email
        put_cfg = client.put(
            "/api/alerts/config",
            headers=headers,
            json={
                "enabled": True,
                "smtp_host": "smtp.example.com",
                "smtp_port": 465,
                "use_ssl": True,
                "use_starttls": False,
                "smtp_username": "bot@example.com",
                "smtp_password": "secret-smtp-password",
                "from_email": "bot@example.com",
                "from_name": "MonkeyHub QA",
                "default_recipients": ["qa@example.com"],
                "notify_on_task_complete": True,
                "notify_only_on_issue": False,
                "notify_on_first_crash": True,
                "notify_on_device_offline": True,
                "notify_on_high_temp": True,
                "temp_threshold_c": 45.0,
            },
        )
        assert put_cfg.status_code == 200
        assert put_cfg.json()["has_password"] is True
        assert "smtp_password" not in put_cfg.json()

        test_mail = client.post("/api/alerts/test", headers=headers, json={})
        assert test_mail.status_code == 200
        assert len(sent_emails) == 1
        assert sent_emails[0]["recipients"] == ["qa@example.com"]

        # 2. Invalid cron rejected; valid cron schedule created
        bad_sch = client.post(
            "/api/schedules",
            headers=headers,
            json={
                "name": "bad cron",
                "cron_expr": "not-a-cron",
                "default_config": {"package_name": "com.demo.app", "duration_sec": 60},
            },
        )
        assert bad_sch.status_code == 422

        sch_resp = client.post(
            "/api/schedules",
            headers=headers,
            json={
                "name": "夜间标签压测",
                "cron_expr": "0 2 * * *",
                "timezone": "Asia/Shanghai",
                "enabled": True,
                "target_selector": {"mode": "tags", "tags": ["nightly"]},
                "default_config": {
                    "package_name": "com.demo.app",
                    "duration_sec": 120,
                    "enable_perf_monitor": True,
                    "perf_interval_sec": 10,
                },
            },
        )
        assert sch_resp.status_code == 201
        sch_id = sch_resp.json()["id"]
        assert sch_resp.json()["next_run_at"] is not None

        # Triggering when no matching IDLE device yields 409 cleanly
        no_dev_trig = client.post(f"/api/schedules/{sch_id}/trigger", headers=headers)
        assert no_dev_trig.status_code == 409

        # 3. Connect Agent + 2 devices (only 1 tagged 'nightly')
        with client.websocket_connect(f"/ws/agent?token={settings.agent_token}") as agent_ws:
            agent_ws.send_json(
                {"type": "agent.register", "payload": {"agent_id": "ag-p2", "name": "lab-p2"}}
            )
            agent_ws.send_json(
                {
                    "type": "device.sync",
                    "payload": {
                        "agent_id": "ag-p2",
                        "devices": [
                            {"serial": "SN-NIGHTLY", "brand": "Pixel", "model": "8", "adb_state": "device"},
                            {"serial": "SN-OTHER", "brand": "Mi", "model": "14", "adb_state": "device"},
                        ],
                    },
                }
            )
            for _ in range(30):
                devs = client.get("/api/devices", headers=headers).json()
                if len(devs) >= 2:
                    break
                time.sleep(0.05)
            tag_resp = client.patch(
                "/api/devices/SN-NIGHTLY/tags",
                headers=headers,
                json={"tags": ["nightly"]},
            )
            assert tag_resp.status_code == 200

            # 4. Trigger schedule manually -> dispatches only to SN-NIGHTLY
            trig = client.post(f"/api/schedules/{sch_id}/trigger", headers=headers)
            assert trig.status_code == 200
            trig_data = trig.json()
            assert trig_data["triggered"] is True
            assert trig_data["device_count"] == 1
            task_id = trig_data["task_id"]

            dispatch = agent_ws.receive_json()
            assert dispatch["type"] == "task.dispatch"
            assert dispatch["payload"]["serial"] == "SN-NIGHTLY"
            run_id = dispatch["payload"]["run_id"]

            # 5. Send perf batch (including overheat sample >= 45C) & duplicate issues
            agent_ws.send_json(
                {"type": "run.status", "payload": {"run_id": run_id, "status": "RUNNING"}}
            )
            agent_ws.send_json(
                {
                    "type": "run.perf_batch",
                    "payload": {
                        "run_id": run_id,
                        "serial": "SN-NIGHTLY",
                        "samples": [
                            {
                                "cpu_pct": 18.5,
                                "pss_mb": 120.0,
                                "native_heap_mb": 42.0,
                                "dalvik_heap_mb": 25.0,
                                "temp_c": 38.2,
                                "battery_pct": 90,
                            },
                            {
                                "cpu_pct": 34.5,
                                "pss_mb": 156.5,
                                "native_heap_mb": 55.0,
                                "dalvik_heap_mb": 30.0,
                                "temp_c": 46.8,
                                "battery_pct": 87,
                            },
                        ],
                    },
                }
            )
            # Send same crash fingerprint twice -> should trigger ONLY 1 first-crash email
            for _ in range(2):
                agent_ws.send_json(
                    {
                        "type": "run.issue",
                        "payload": {
                            "run_id": run_id,
                            "serial": "SN-NIGHTLY",
                            "issue_type": "CRASH",
                            "fingerprint": "fp_oom_01",
                            "summary": "[com.demo.app] OutOfMemoryError",
                            "stack_trace": "java.lang.OutOfMemoryError\n\tat Bitmap.create",
                        },
                    }
                )

            agent_ws.send_json(
                {"type": "run.status", "payload": {"run_id": run_id, "status": "COMPLETED"}}
            )

            # Wait for background alert tasks + report completion
            for _ in range(40):
                rep = client.get(f"/api/tasks/{task_id}/report", headers=headers).json()
                logs = client.get("/api/alerts/logs", headers=headers).json()
                if rep["task"]["status"] == "COMPLETED" and len(logs) >= 4:
                    break
                time.sleep(0.05)

            # Verify metrics API & report perf summary
            metrics_resp = client.get(
                f"/api/tasks/{task_id}/runs/{run_id}/metrics", headers=headers
            )
            assert metrics_resp.status_code == 200
            m_data = metrics_resp.json()
            assert len(m_data["metrics"]) == 2
            assert m_data["perf_summary"]["max_pss_mb"] == 156.5
            assert m_data["perf_summary"]["max_temp_c"] == 46.8
            assert len(m_data["issues"]) == 2

            html_rep = client.get(
                f"/api/tasks/{task_id}/report/download?format=html", headers=headers
            )
            assert html_rep.status_code == 200
            assert "156.5 MB" in html_rep.text
            assert "46.8 ℃" in html_rep.text

            # Verify alert logs: TEST_EMAIL + HIGH_TEMP + FIRST_CRASH (deduped) + TASK_COMPLETE
            logs = client.get("/api/alerts/logs", headers=headers).json()
            event_types = [l["event_type"] for l in logs]
            assert "TEST_EMAIL" in event_types
            assert "HIGH_TEMP" in event_types
            assert event_types.count("FIRST_CRASH") == 1
            assert "TASK_COMPLETE" in event_types
            assert all(l["status"] == "SENT" for l in logs)
