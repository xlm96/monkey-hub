import hashlib
import io
import os
import struct
import sys
import zipfile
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


def _build_string_pool_utf16(strings: list[str]) -> bytes:
    encoded_entries: list[bytes] = []
    offsets: list[int] = []
    cursor = 0
    for s in strings:
        offsets.append(cursor)
        raw = s.encode("utf-16le")
        entry = struct.pack("<H", len(s)) + raw + b"\x00\x00"
        encoded_entries.append(entry)
        cursor += len(entry)

    pool_bytes = b"".join(encoded_entries)
    while len(pool_bytes) % 4 != 0:
        pool_bytes += b"\x00"

    header_size = 28
    strings_start = header_size + len(strings) * 4
    total_size = strings_start + len(pool_bytes)
    header = struct.pack(
        "<HHIIIIII",
        0x0001,  # RES_STRING_POOL_TYPE
        header_size,
        total_size,
        len(strings),
        0,  # styleCount
        0,  # UTF-16 flags
        strings_start,
        0,  # stylesStart
    )
    offset_table = struct.pack(f"<{len(strings)}I", *offsets)
    return header + offset_table + pool_bytes


def _build_fake_axml(package: str, version_name: str, version_code: int) -> bytes:
    strings = [
        "manifest",
        "package",
        package,
        "versionName",
        version_name,
        "versionCode",
    ]
    sp_chunk = _build_string_pool_utf16(strings)

    # ResXMLTree_node (16 bytes) + ResXMLTree_attrExt (20 bytes) + 3 * ResXMLTree_attribute (20 bytes)
    attrs = [
        # ns=-1, name=1 ("package"), raw=2, size=8, res0=0, type=0x03 (STRING), data=2
        (-1, 1, 2, 8, 0, 0x03, 2),
        # ns=-1, name=3 ("versionName"), raw=4, size=8, res0=0, type=0x03 (STRING), data=4
        (-1, 3, 4, 8, 0, 0x03, 4),
        # ns=-1, name=5 ("versionCode"), raw=-1, size=8, res0=0, type=0x10 (INT_DEC), data=version_code
        (-1, 5, -1, 8, 0, 0x10, version_code),
    ]
    attr_bytes = b"".join(struct.pack("<iiiHBBi", *a) for a in attrs)
    attr_ext = struct.pack("<iiHHHHHH", -1, 0, 20, 20, len(attrs), 0, 0, 0)
    elem_total = 16 + len(attr_ext) + len(attr_bytes)
    elem_header = struct.pack("<HHIIi", 0x0102, 16, elem_total, 1, -1)
    elem_chunk = elem_header + attr_ext + attr_bytes

    root_total = 8 + len(sp_chunk) + len(elem_chunk)
    root_header = struct.pack("<HHI", 0x0003, 8, root_total)
    return root_header + sp_chunk + elem_chunk


def _build_fake_apk(package: str, version_name: str, version_code: int) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("AndroidManifest.xml", _build_fake_axml(package, version_name, version_code))
        zf.writestr("classes.dex", b"dex\n035\x00")
    return buf.getvalue()


def test_axml_parser_and_apk_upload_download_dispatch(tmp_path: Path):
    _load_server_modules()
    db_file = tmp_path / "apk_test.db"
    storage_dir = tmp_path / "storage"
    os.environ["MONKEYHUB_DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["MONKEYHUB_STORAGE_DIR"] = str(storage_dir)

    import app.db.session as db_session_mod
    from app.config import settings
    from app.db.session import create_engine_and_sessionmaker
    from app.main import create_app
    from app.services.apk_parser import parse_apk_metadata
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

    apk_bytes = _build_fake_apk("com.example.shop", "2.4.1", 20401)
    expected_md5 = hashlib.md5(apk_bytes).hexdigest()

    parsed = parse_apk_metadata(apk_bytes)
    assert parsed["package_name"] == "com.example.shop"
    assert parsed["version_name"] == "2.4.1"
    assert parsed["version_code"] == 20401

    app = create_app()
    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login",
            json={"username": settings.admin_username, "password": settings.admin_password},
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        # Upload APK & auto parse package metadata
        up1 = client.post(
            "/api/apks/upload",
            headers=headers,
            files={"file": ("shop-release.apk", apk_bytes, "application/vnd.android.package-archive")},
        )
        assert up1.status_code == 201
        d1 = up1.json()
        assert d1["package_name"] == "com.example.shop"
        assert d1["version_name"] == "2.4.1"
        assert d1["md5"] == expected_md5
        assert d1["deduplicated"] is False

        # Re-uploading identical bytes deduplicates by MD5
        up2 = client.post(
            "/api/apks/upload",
            headers=headers,
            files={"file": ("shop-copy.apk", apk_bytes, "application/vnd.android.package-archive")},
        )
        assert up2.status_code == 201
        assert up2.json()["id"] == d1["id"]
        assert up2.json()["deduplicated"] is True

        # Agent token download succeeds
        dl = client.get(
            f"/api/files/apks/{d1['id']}/download",
            headers={"X-Agent-Token": settings.agent_token},
        )
        assert dl.status_code == 200
        assert dl.content == apk_bytes

        # Connect an agent + device and dispatch task with apk_id
        with client.websocket_connect(f"/ws/agent?token={settings.agent_token}") as agent_ws:
            agent_ws.send_json(
                {
                    "type": "agent.register",
                    "payload": {"agent_id": "ag-apk", "name": "pc-apk"},
                }
            )
            agent_ws.send_json(
                {
                    "type": "device.sync",
                    "payload": {
                        "agent_id": "ag-apk",
                        "devices": [{"serial": "SN-APK-01", "adb_state": "device"}],
                    },
                }
            )
            import time
            for _ in range(20):
                devs = client.get("/api/devices", headers=headers).json()
                if any(d["serial"] == "SN-APK-01" for d in devs):
                    break
                time.sleep(0.05)

            task_resp = client.post(
                "/api/tasks",
                headers=headers,
                json={
                    "name": "APK 装包压测",
                    "engine_type": "adb_monkey",
                    "apk_id": d1["id"],
                    "default_config": {"package_name": "", "duration_sec": 60},
                    "devices": [{"serial": "SN-APK-01"}],
                },
            )
            assert task_resp.status_code == 201
            assert task_resp.json()["package_name"] == "com.example.shop"

            dispatch_msg = agent_ws.receive_json()
            assert dispatch_msg["type"] == "task.dispatch"
            assert dispatch_msg["payload"]["apk_md5"] == expected_md5
            assert dispatch_msg["payload"]["apk_download_url"] == f"/api/files/apks/{d1['id']}/download"
            assert dispatch_msg["payload"]["effective_config"]["package_name"] == "com.example.shop"
