import os
import sys
from contextlib import contextmanager
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]
SERVER_ROOT = REPO_ROOT / "server"


@contextmanager
def _server(tmp_path: Path, db_name: str):
    for mod_name in list(sys.modules):
        if mod_name == "app" or mod_name.startswith("app."):
            del sys.modules[mod_name]
    server_root = str(SERVER_ROOT)
    if server_root not in sys.path:
        sys.path.insert(0, server_root)

    db_file = tmp_path / f"{db_name}.db"
    storage_dir = tmp_path / f"{db_name}_storage"
    os.environ["MONKEYHUB_DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["MONKEYHUB_STORAGE_DIR"] = str(storage_dir)

    from app.config import settings
    import app.db.session as db_session_mod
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
        yield client, settings


def _bearer(payload: dict) -> dict:
    return {"Authorization": f"Bearer {payload['access_token']}"}


def _register(client: TestClient, username: str, password: str = "secret1"):
    return client.post(
        "/api/auth/register",
        json={"username": username, "password": password},
    )


def _login_admin(client: TestClient, settings):
    return client.post(
        "/api/auth/login",
        json={"username": settings.admin_username, "password": settings.admin_password},
    )


def test_register_defaults_to_user_and_validates_input(tmp_path: Path):
    with _server(tmp_path, "register") as (client, settings):
        resp = client.post(
            "/api/auth/register",
            json={"username": " alice_01 ", "password": "secret1", "role": "admin"},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["token_type"] == "bearer"
        assert data["user"]["username"] == "alice_01"
        assert data["user"]["role"] == "user"
        assert isinstance(data["user"]["id"], int)

        me = client.get("/api/auth/me", headers=_bearer(data))
        assert me.status_code == 200
        assert me.json()["id"] == data["user"]["id"]
        assert me.json()["username"] == "alice_01"
        assert me.json()["role"] == "user"
        assert me.json()["created_at"]

        duplicate = _register(client, "alice_01")
        assert duplicate.status_code == 409

        assert _register(client, "ab").status_code == 422
        assert _register(client, "bad name!").status_code == 422
        assert _register(client, "short_pwd", "12345").status_code == 422
        assert _register(client, "long_pwd", "x" * 65).status_code == 422

        login = client.post(
            "/api/auth/login",
            json={"username": "alice_01", "password": "secret1"},
        )
        assert login.status_code == 200
        assert login.json()["user"] == {
            "id": data["user"]["id"],
            "username": "alice_01",
            "role": "user",
        }

        admin_login = _login_admin(client, settings)
        assert admin_login.status_code == 200
        assert admin_login.json()["user"]["role"] == "admin"
        assert isinstance(admin_login.json()["user"]["id"], int)


def test_normal_user_cannot_manage_users(tmp_path: Path):
    with _server(tmp_path, "forbidden") as (client, settings):
        admin_login = _login_admin(client, settings)
        admin_id = admin_login.json()["user"]["id"]

        registered = _register(client, "bob_01")
        assert registered.status_code == 200
        bob_headers = _bearer(registered.json())

        listing = client.get("/api/users", headers=bob_headers)
        assert listing.status_code == 403
        assert listing.json()["detail"] == "仅管理员可执行此操作"

        patching = client.patch(
            f"/api/users/{admin_id}/role",
            headers=bob_headers,
            json={"role": "user"},
        )
        assert patching.status_code == 403
        assert patching.json()["detail"] == "仅管理员可执行此操作"


def test_admin_user_listing_filters_and_role_changes(tmp_path: Path):
    with _server(tmp_path, "adminflow") as (client, settings):
        admin_login = _login_admin(client, settings)
        admin_headers = _bearer(admin_login.json())
        admin_id = admin_login.json()["user"]["id"]

        carol = _register(client, "carol_01")
        assert carol.status_code == 200
        carol_id = carol.json()["user"]["id"]
        carol_headers = _bearer(carol.json())

        dave = _register(client, "dave_01")
        assert dave.status_code == 200
        dave_id = dave.json()["user"]["id"]

        listing = client.get("/api/users", headers=admin_headers)
        assert listing.status_code == 200
        rows = listing.json()
        assert {row["username"] for row in rows} == {"admin", "carol_01", "dave_01"}
        assert all("password_hash" not in row for row in rows)
        for row in rows:
            assert set(row.keys()) == {"id", "username", "role", "created_at"}
            assert row["role"] in {"admin", "user"}

        by_query = client.get(
            "/api/users",
            headers=admin_headers,
            params={"q": "carol"},
        )
        assert by_query.status_code == 200
        assert [row["username"] for row in by_query.json()] == ["carol_01"]

        only_users = client.get(
            "/api/users",
            headers=admin_headers,
            params={"role": "user"},
        ).json()
        assert {row["username"] for row in only_users} == {"carol_01", "dave_01"}

        only_admins = client.get(
            "/api/users",
            headers=admin_headers,
            params={"role": "admin"},
        ).json()
        assert [row["username"] for row in only_admins] == ["admin"]

        promoted = client.patch(
            f"/api/users/{carol_id}/role",
            headers=admin_headers,
            json={"role": "admin"},
        )
        assert promoted.status_code == 200
        assert promoted.json()["role"] == "admin"

        me_after_promotion = client.get("/api/auth/me", headers=carol_headers)
        assert me_after_promotion.status_code == 200
        assert me_after_promotion.json()["role"] == "admin"

        demoted = client.patch(
            f"/api/users/{carol_id}/role",
            headers=admin_headers,
            json={"role": "user"},
        )
        assert demoted.status_code == 200
        assert demoted.json()["role"] == "user"

        me_after_demotion = client.get("/api/auth/me", headers=carol_headers)
        assert me_after_demotion.status_code == 200
        assert me_after_demotion.json()["role"] == "user"

        last_admin_guard = client.patch(
            f"/api/users/{admin_id}/role",
            headers=admin_headers,
            json={"role": "user"},
        )
        assert last_admin_guard.status_code == 400
        assert "至少需要保留一名管理员" in last_admin_guard.json()["detail"]

        still_admin = client.get("/api/users", headers=admin_headers, params={"role": "admin"})
        assert still_admin.status_code == 200
        assert [row["username"] for row in still_admin.json()] == ["admin"]

        invalid_role = client.patch(
            f"/api/users/{dave_id}/role",
            headers=admin_headers,
            json={"role": "owner"},
        )
        assert invalid_role.status_code == 422

        missing_user = client.patch(
            "/api/users/999999/role",
            headers=admin_headers,
            json={"role": "user"},
        )
        assert missing_user.status_code == 404
