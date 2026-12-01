import json
import logging
from pathlib import Path
from typing import Awaitable, Callable

logger = logging.getLogger("monkeyhub.agent.buffer")


class OfflineEventBuffer:
    """Persists critical outbound WS envelopes to disk when server connection drops."""

    def __init__(self, buffer_file: Path):
        self.buffer_file = buffer_file
        self.buffer_file.parent.mkdir(parents=True, exist_ok=True)

    def push(self, envelope_json: str) -> None:
        with self.buffer_file.open("a", encoding="utf-8") as f:
            f.write(envelope_json + "\n")

    async def flush(self, sender: Callable[[str], Awaitable[bool]]) -> int:
        if not self.buffer_file.exists():
            return 0
        lines = [
            line.strip()
            for line in self.buffer_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if not lines:
            return 0

        sent_count = 0
        remaining: list[str] = []
        failed = False
        for line in lines:
            if failed:
                remaining.append(line)
                continue
            ok = await sender(line)
            if ok:
                sent_count += 1
            else:
                failed = True
                remaining.append(line)

        if remaining:
            self.buffer_file.write_text("\n".join(remaining) + "\n", encoding="utf-8")
        else:
            self.buffer_file.unlink(missing_ok=True)
        return sent_count
