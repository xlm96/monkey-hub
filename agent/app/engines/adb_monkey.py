import asyncio
import contextlib
import logging
from pathlib import Path
from typing import Optional

from shared.protocol.config_schema import MonkeyConfig, build_monkey_command_args
from shared.protocol.enums import EngineType, StopMode

from ..adb.client import AdbClient
from .base import BaseStressEngine, LogLineCallback

logger = logging.getLogger("monkeyhub.agent.engine.monkey")


class AdbMonkeyEngine(BaseStressEngine):
    def __init__(self, adb: AdbClient):
        super().__init__(adb)
        self._proc: Optional[asyncio.subprocess.Process] = None
        self._timed_out = False

    @property
    def timed_out(self) -> bool:
        return self._timed_out

    async def prepare(self, serial: str, cfg: MonkeyConfig, work_dir: Path) -> None:
        work_dir.mkdir(parents=True, exist_ok=True)
        await self.adb.kill_monkey(serial)
        await self.adb.clear_logcat(serial)
        await self.adb.keep_screen_awake(serial)

    def build_command(self, cfg: MonkeyConfig, seed_used: int) -> list[str]:
        return build_monkey_command_args(cfg, seed_used)

    async def run(
        self,
        serial: str,
        cfg: MonkeyConfig,
        seed_used: int,
        log_path: Path,
        stop_event: asyncio.Event,
        on_line: Optional[LogLineCallback] = None,
    ) -> int:
        self._timed_out = False
        shell_args = self.build_command(cfg, seed_used)
        self._proc = await self.adb.spawn_shell_stream(serial, shell_args)

        async def _duration_watchdog() -> None:
            if cfg.stop_mode not in (StopMode.DURATION, StopMode.BOTH):
                return
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=float(cfg.duration_sec))
            except asyncio.TimeoutError:
                self._timed_out = True
                logger.info("Duration limit %ss reached for %s, stopping monkey", cfg.duration_sec, serial)
                await self.stop(serial)

        async def _stop_watcher() -> None:
            await stop_event.wait()
            await self.stop(serial)

        watchdog_task = asyncio.create_task(_duration_watchdog())
        stop_task = asyncio.create_task(_stop_watcher())

        try:
            with log_path.open("w", encoding="utf-8", errors="replace") as f:
                if self._proc.stdout:
                    while True:
                        raw = await self._proc.stdout.readline()
                        if not raw:
                            break
                        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                        f.write(line + "\n")
                        f.flush()
                        if on_line:
                            await on_line(line)
            rc = await self._proc.wait()
            return rc
        finally:
            watchdog_task.cancel()
            stop_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watchdog_task
            with contextlib.suppress(asyncio.CancelledError):
                await stop_task
            # Always guarantee no orphan monkey process remains on Android device
            await self.adb.kill_monkey(serial)

    async def stop(self, serial: str) -> None:
        # Step 1: Kill device-side com.android.commands.monkey first
        await self.adb.kill_monkey(serial)
        # Step 2: Terminate host adb subprocess
        if self._proc and self._proc.returncode is None:
            try:
                self._proc.terminate()
                await asyncio.wait_for(self._proc.wait(), timeout=3.0)
            except asyncio.TimeoutError:
                self._proc.kill()
                await self._proc.wait()
            except ProcessLookupError:
                pass


def create_engine(
    engine_type: EngineType,
    adb: AdbClient,
    *,
    assets_dir: Optional[Path] = None,
    run_id: str = "",
) -> BaseStressEngine:
    if engine_type == EngineType.ADB_MONKEY:
        return AdbMonkeyEngine(adb)
    if engine_type == EngineType.FASTBOT:
        from .fastbot import FastbotEngine

        return FastbotEngine(adb, assets_dir=assets_dir, run_id=run_id)
    raise NotImplementedError(
        f"执行引擎 {engine_type.value} 将在后续插件中接入，当前支持 adb_monkey 与 fastbot"
    )
