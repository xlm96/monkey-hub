from abc import ABC, abstractmethod
from pathlib import Path
from typing import Awaitable, Callable, Optional

from shared.protocol.config_schema import MonkeyConfig

from ..adb.client import AdbClient

LogLineCallback = Callable[[str], Awaitable[None]]


class BaseStressEngine(ABC):
    def __init__(self, adb: AdbClient):
        self.adb = adb

    @abstractmethod
    async def prepare(self, serial: str, cfg: MonkeyConfig, work_dir: Path) -> None:
        """Prepare target device environment before running."""

    @abstractmethod
    def build_command(self, cfg: MonkeyConfig, seed_used: int) -> list[str]:
        """Build shell command args to run on device."""

    @abstractmethod
    async def run(
        self,
        serial: str,
        cfg: MonkeyConfig,
        seed_used: int,
        log_path: Path,
        stop_event: "asyncio.Event",
        on_line: Optional[LogLineCallback] = None,
    ) -> int:
        """Execute stress test until completion, duration timeout, or stop_event."""

    @abstractmethod
    async def stop(self, serial: str) -> None:
        """Terminate device-side and host-side processes safely."""

    async def cleanup(self, serial: str) -> None:
        """Optional cleanup after run completes."""
        return None
