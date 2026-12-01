import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="Run MonkeyHub Center Server")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--with-local-agent",
        action="store_true",
        help="Also launch a local host ADB Agent connecting to this server",
    )
    parser.add_argument("--agent-name", default="local-host")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    server_dir = repo_root / "server"
    os.chdir(server_dir)
    sys.path.insert(0, str(server_dir))

    from app.config import settings  # noqa: E402

    agent_proc: subprocess.Popen | None = None
    if args.with_local_agent:
        agent_script = repo_root / "agent" / "run.py"
        ws_url = f"ws://127.0.0.1:{args.port}/ws/agent"
        cmd = [
            sys.executable,
            str(agent_script),
            "--server",
            ws_url,
            "--token",
            settings.agent_token,
            "--name",
            args.agent_name,
        ]
        agent_proc = subprocess.Popen(cmd, cwd=str(repo_root))
        time.sleep(0.3)

    try:
        uvicorn.run("app.main:app", host=args.host, port=args.port, reload=False)
    finally:
        if agent_proc and agent_proc.poll() is None:
            agent_proc.terminate()
            try:
                agent_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                agent_proc.kill()


if __name__ == "__main__":
    main()
