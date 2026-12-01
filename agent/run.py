import argparse
import asyncio
import logging
import sys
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

    from app.ws_client import AgentClient  # noqa: E402

    client = AgentClient(
        server_ws_url=args.server,
        token=args.token,
        name=args.name,
        adb_path=args.adb_path,
        work_dir=Path(args.work_dir) if args.work_dir else None,
        fastbot_dir=Path(args.fastbot_dir) if args.fastbot_dir else None,
    )
    try:
        asyncio.run(client.run_forever())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
