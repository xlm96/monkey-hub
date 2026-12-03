from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
AGENT_DIR = REPO_ROOT / "agent"
SHARED_DIR = REPO_ROOT / "shared"
for p in (str(AGENT_DIR), str(SHARED_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.protocol import (  # noqa: E402
    AgentInstanceLock,
    build_connect_uri,
    parse_connect_uri,
)


def test_build_and_parse_connect_uri_roundtrip() -> None:
    uri = build_connect_uri(
        server="wss://monkey.example.com:8443/ws/agent",
        token="secret-token-123",
        name="qa-win-01",
    )
    assert uri.startswith("monkeyhub://connect?")

    parsed = parse_connect_uri(uri)
    assert parsed.server == "wss://monkey.example.com:8443/ws/agent"
    assert parsed.token == "secret-token-123"
    assert parsed.name == "qa-win-01"


def test_parse_connect_uri_without_name_and_with_quotes() -> None:
    uri = '"monkeyhub://connect?server=ws%3A%2F%2F10.0.0.5%3A8080%2Fws%2Fagent&token=abc"'
    parsed = parse_connect_uri(uri)
    assert parsed.server == "ws://10.0.0.5:8080/ws/agent"
    assert parsed.token == "abc"
    assert parsed.name is None


@pytest.mark.parametrize(
    "bad_uri",
    [
        "",
        "http://example.com/connect?server=ws://a/ws&token=1",
        "monkeyhub://other?server=ws://a/ws&token=1",
        "monkeyhub://connect?token=1",
        "monkeyhub://connect?server=http://evil.com&token=1",
        "monkeyhub://connect?server=ws://127.0.0.1:8000/ws/agent",
    ],
)
def test_parse_connect_uri_rejects_invalid(bad_uri: str) -> None:
    with pytest.raises(ValueError):
        parse_connect_uri(bad_uri)


def test_agent_instance_lock_lifecycle_and_stale_pid(tmp_path: Path) -> None:
    lock = AgentInstanceLock(work_dir=tmp_path, server_url="ws://127.0.0.1:8000/ws/agent")
    acquired, existing = lock.acquire()
    assert acquired is True
    assert existing is None
    assert lock.pid_file.exists()

    # Release should remove the PID file
    lock.release()
    assert not lock.pid_file.exists()

    # Stale PID should be overwritten cleanly
    lock.pid_file.write_text(
        json.dumps({"pid": 99999999, "server": "ws://old/ws/agent"}),
        encoding="utf-8",
    )
    acquired2, existing2 = lock.acquire()
    assert acquired2 is True
    assert existing2 is None
    lock.release()


def test_agent_instance_lock_detects_running_process(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_other_pid = os.getpid() + 10000
    (tmp_path / "agent.pid").write_text(
        json.dumps({"pid": fake_other_pid, "server": "ws://10.0.0.1:8080/ws/agent"}),
        encoding="utf-8",
    )
    monkeypatch.setattr("app.protocol.is_pid_alive", lambda pid: pid == fake_other_pid)

    lock = AgentInstanceLock(work_dir=tmp_path, server_url="ws://10.0.0.1:8080/ws/agent")
    acquired, existing = lock.acquire()
    assert acquired is False
    assert existing is not None
    assert existing["pid"] == fake_other_pid
