import os
import sys
import time
from pathlib import Path

import pytest
from fastapi import WebSocketDisconnect
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]
SERVER_ROOT = REPO_ROOT / "server"


def test_e2e_distributed_monkey_workflow(tmp_path: Path):
    # Ensure `app` resolves to server/app even if agent tests ran earlier in the same pytest process
    for mod_name in list(sys.modules):
        if mod_name == "app" or mod_name.startswith("app."):
            del sys.modules[mod_name]
    sys.path.insert(0, str(SERVER_ROOT))
    db_file = tmp_path / "test_monkeyhub.db"
    storage_dir = tmp_path / "storage"

    os.environ["MONKEYHUB_DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["MONKEYHUB_STORAGE_DIR"] = str(storage_dir)

    from app.config import settings
    from app.db.session import create_engine_and_sessionmaker
    from app.main import create_app
    from app.ws.manager import ws_manager
    import app.db.session as db_session_mod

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
        # 1. Auth guard check
        unauth = client.get("/api/devices")
        assert unauth.status_code == 401

        login_resp = client.post(
            "/api/auth/login",
            json={"username": settings.admin_username, "password": settings.admin_password},
        )
        assert login_resp.status_code == 200
        jwt_token = login_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {jwt_token}"}

        # 1b. Agent WS rejects invalid token
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/ws/agent?token=wrong-token"):
                pass

        # 2. Agent connects over WS and syncs 2 devices
        with client.websocket_connect(f"/ws/agent?token={settings.agent_token}") as agent_ws:
            agent_ws.send_json(
                {
                    "type": "agent.register",
                    "payload": {
                        "agent_id": "agent-test-01",
                        "name": "win-lab-pc",
                        "host_ip": "192.168.1.50",
                        "os_info": "Windows 11",
                        "version": "0.1.0",
                        "supported_engines": ["adb_monkey"],
                    },
                }
            )
            agent_ws.send_json(
                {
                    "type": "device.sync",
                    "payload": {
                        "agent_id": "agent-test-01",
                        "devices": [
                            {
                                "serial": "emulator-5554",
                                "brand": "Google",
                                "model": "Pixel 7",
                                "android_version": "14",
                                "api_level": 34,
                                "resolution": "1080x2400",
                                "adb_state": "device",
                            },
                            {
                                "serial": "R58M123456",
                                "brand": "Samsung",
                                "model": "Galaxy S23",
                                "android_version": "13",
                                "api_level": 33,
                                "resolution": "1080x2340",
                                "adb_state": "device",
                            },
                        ],
                    },
                }
            )

            # Verify devices appear as IDLE
            devs = client.get("/api/devices", headers=headers).json()
            assert len(devs) == 2
            assert all(d["status"] == "IDLE" for d in devs)

            # 3. Create task with per-device override for R58M123456
            create_resp = client.post(
                "/api/tasks",
                headers=headers,
                json={
                    "name": "双机差异化稳定性测试",
                    "engine_type": "adb_monkey",
                    "default_config": {
                        "package_name": "com.demo.app",
                        "stop_mode": "duration",
                        "duration_sec": 600,
                        "throttle_ms": 300,
                    },
                    "devices": [
                        {"serial": "emulator-5554", "override_config": None},
                        {
                            "serial": "R58M123456",
                            "override_config": {
                                "duration_sec": 1200,
                                "throttle_ms": 100,
                                "seed": 42,
                            },
                        },
                    ],
                },
            )
            assert create_resp.status_code == 201
            task_data = create_resp.json()
            task_id = task_data["id"]
            assert len(task_data["runs"]) == 2

            # Agent receives both task.dispatch commands with distinct configs
            msg1 = agent_ws.receive_json()
            msg2 = agent_ws.receive_json()
            assert msg1["type"] == "task.dispatch"
            assert msg2["type"] == "task.dispatch"
            dispatches = {m["payload"]["serial"]: m["payload"] for m in (msg1, msg2)}

            assert dispatches["emulator-5554"]["effective_config"]["duration_sec"] == 600
            assert dispatches["emulator-5554"]["effective_config"]["throttle_ms"] == 300
            assert dispatches["R58M123456"]["effective_config"]["duration_sec"] == 1200
            assert dispatches["R58M123456"]["effective_config"]["throttle_ms"] == 100
            assert dispatches["R58M123456"]["seed_used"] == 42

            run1_id = dispatches["emulator-5554"]["run_id"]
            run2_id = dispatches["R58M123456"]["run_id"]

            # 4. Web log subscriber receives on-demand streamed chunks
            with client.websocket_connect(f"/ws/runs/{run1_id}/logs?token={jwt_token}") as web_ws:
                sub_msg = agent_ws.receive_json()
                assert sub_msg["type"] == "log.subscribe"
                assert sub_msg["payload"] == {"run_id": run1_id, "enabled": True}

                agent_ws.send_json(
                    {
                        "type": "run.status",
                        "payload": {"run_id": run1_id, "status": "RUNNING"},
                    }
                )
                status_ev = web_ws.receive_json()
                assert status_ev["type"] == "run.status"

                agent_ws.send_json(
                    {
                        "type": "run.log_chunk",
                        "payload": {
                            "run_id": run1_id,
                            "stream": "monkey",
                            "lines": [":Sending Touch (ACTION_DOWN): 0:(120.0,340.0)"],
                        },
                    }
                )
                chunk_ev = web_ws.receive_json()
                assert chunk_ev["type"] == "run.log_chunk"
                assert "ACTION_DOWN" in chunk_ev["payload"]["lines"][0]

            # 5. Agent reports 2 duplicate crashes and 1 ANR, uploads log, and finishes
            for _ in range(2):
                agent_ws.send_json(
                    {
                        "type": "run.issue",
                        "payload": {
                            "run_id": run1_id,
                            "serial": "emulator-5554",
                            "issue_type": "CRASH",
                            "fingerprint": "fp_npe_main",
                            "summary": "[com.demo.app] NullPointerException",
                            "stack_trace": "java.lang.NullPointerException\n\tat MainActivity.onClick",
                            "log_excerpt": "FATAL EXCEPTION: main",
                        },
                    }
                )
            agent_ws.send_json(
                {
                    "type": "run.issue",
                    "payload": {
                        "run_id": run2_id,
                        "serial": "R58M123456",
                        "issue_type": "ANR",
                        "fingerprint": "fp_anr_input",
                        "summary": "ANR in com.demo.app",
                        "stack_trace": "Reason: Input dispatching timed out",
                        "log_excerpt": "ANR in com.demo.app",
                    },
                }
            )

            upload_resp = client.post(
                f"/api/files/runs/{run1_id}/upload",
                headers={"X-Agent-Token": settings.agent_token},
                data={"file_type": "monkey_log"},
                files={"file": ("monkey.log", b"Events injected: 5000\n")},
            )
            assert upload_resp.status_code == 200

            for rid in (run1_id, run2_id):
                agent_ws.send_json(
                    {
                        "type": "run.status",
                        "payload": {"run_id": rid, "status": "COMPLETED"},
                    }
                )

            # 6. Verify report aggregation and device status release
            report = None
            for _ in range(40):
                report_resp = client.get(f"/api/tasks/{task_id}/report", headers=headers)
                assert report_resp.status_code == 200
                report = report_resp.json()
                if report["task"]["status"] == "COMPLETED":
                    break
                time.sleep(0.05)

            assert report is not None
            assert report["task"]["status"] == "COMPLETED"
            assert report["summary"]["total_devices"] == 2
            assert report["summary"]["completed_devices"] == 2
            assert report["summary"]["total_crash"] == 2
            assert report["summary"]["total_anr"] == 1
            assert report["summary"]["unique_issue_count"] == 2

            devs_after = client.get("/api/devices", headers=headers).json()
            assert all(d["status"] == "IDLE" for d in devs_after)
