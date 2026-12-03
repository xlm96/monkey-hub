import argparse
import asyncio
import logging
import sys
import time
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Run MonkeyHub Host ADB Agent")
    parser.add_argument(
        "--server",
        default="ws://127.0.0.1:8000/ws/agent",
        help="Center server WebSocket URL (e.g. wss://your-domain/ws/agent)",
    )
    parser.add_argument(
        "--token",
        default="monkeyhub-agent-token-change-me",
        help="Agent authentication token",
    )
    parser.add_argument("--name", default=None, help="Display name for this host machine")
    parser.add_argument("--adb-path", default=None, help="Explicit path to adb executable")
    parser.add_argument("--work-dir", default=None, help="Local cache/log work directory")
    parser.add_argument(
        "--fastbot-dir",
        default=None,
        help="Optional local Fastbot assets directory (monkeyq.jar, framework.jar, fastbot-thirdpart.jar, libs/)",
    )
    parser.add_argument(
        "--uri",
        default=None,
        help="Launch from monkeyhub://connect?server=...&token=... protocol URI",
    )
    parser.add_argument(
        "--install-protocol",
        action="store_true",
        help="Register monkeyhub:// URL protocol for one-click Web connect (no background daemon)",
    )
    parser.add_argument(
        "--uninstall-protocol",
        action="store_true",
        help="Unregister monkeyhub:// URL protocol",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    repo_root = Path(__file__).resolve().parents[1]
    agent_dir = repo_root / "agent"
    shared_dir = repo_root / "shared"
    sys.path.insert(0, str(agent_dir))
    sys.path.insert(0, str(shared_dir))

    from app.protocol import (  # noqa: E402
        AgentInstanceLock,
        install_protocol,
        parse_connect_uri,
        uninstall_protocol,
    )

    if args.install_protocol:
        msg = install_protocol(run_py_path=Path(__file__).resolve())
        print(msg)
        print("完成！现在可以在 MonkeyHub 网页端点击「一键连接本机」按需接入本机。")
        return

    if args.uninstall_protocol:
        print(uninstall_protocol())
        return

    server_url = args.server
    token = args.token
    name = args.name
    launched_from_uri = bool(args.uri)

    if args.uri:
        try:
            params = parse_connect_uri(args.uri)
        except ValueError as exc:
            logging.error("无效的协议链接: %s", exc)
            time.sleep(4)
            sys.exit(2)
        server_url = params.server
        token = params.token
        if params.name and not name:
            name = params.name

    work_dir = Path(args.work_dir) if args.work_dir else (Path.home() / ".monkeyhub-agent")
    lock = AgentInstanceLock(work_dir=work_dir, server_url=server_url)
    acquired, existing = lock.acquire()
    if not acquired and existing is not None:
        running_pid = existing.get("pid")
        running_server = existing.get("server", "")
        if running_server == server_url:
            logging.info(
                "MonkeyHub Agent 已在运行 (PID=%s, Server=%s)，无需重复启动。",
                running_pid,
                running_server,
            )
        else:
            logging.warning(
                "本机已有另一个 MonkeyHub Agent 在运行 (PID=%s, Server=%s)。请先关闭旧窗口后再切换目标平台。",
                running_pid,
                running_server,
            )
        if launched_from_uri:
            time.sleep(3)
        return

    if launched_from_uri:
        print("=" * 64)
        print("MonkeyHub Agent 已通过网页一键启动")
        print(f"目标平台: {server_url}")
        print("提示: 压测结束后直接关闭本窗口或按 Ctrl+C 即可断开本机（不会后台常驻）。")
        print("=" * 64)

    from app.ws_client import AgentClient  # noqa: E402

    client = AgentClient(
        server_ws_url=server_url,
        token=token,
        name=name,
        adb_path=args.adb_path,
        work_dir=work_dir,
        fastbot_dir=Path(args.fastbot_dir) if args.fastbot_dir else None,
    )
    try:
        asyncio.run(client.run_forever())
    except KeyboardInterrupt:
        pass
    finally:
        lock.release()


if __name__ == "__main__":
    main()
