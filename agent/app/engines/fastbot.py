import asyncio
import contextlib
import logging
from pathlib import Path
from typing import Optional

from shared.protocol.config_schema import (
    MonkeyConfig,
    build_fastbot_command_args,
    parse_fastbot_options,
)
from shared.protocol.enums import StopMode

from ..adb.client import AdbClient
from .base import BaseStressEngine, LogLineCallback

logger = logging.getLogger("monkeyhub.agent.engine.fastbot")

REQUIRED_JARS = ("monkeyq.jar", "framework.jar", "fastbot-thirdpart.jar")
COMPAT_JAR = "fastbot-compat.jar"
BUILTIN_COMPAT_JAR = Path(__file__).resolve().parents[2] / "assets" / "fastbot" / COMPAT_JAR
STALE_SDCARD_RULES = (
    "/sdcard/awl.strings",
    "/sdcard/abl.strings",
    "/sdcard/max.config",
    "/sdcard/max.widget.black",
    "/sdcard/max.xpath.actions",
)
ABI_FALLBACK_ORDER = ("arm64-v8a", "armeabi-v7a", "x86_64", "x86")


class FastbotEngine(BaseStressEngine):
    def __init__(
        self,
        adb: AdbClient,
        assets_dir: Optional[Path] = None,
        run_id: str = "",
    ):
        super().__init__(adb)
        self.assets_dir = assets_dir
        self.run_id = run_id
        self._proc: Optional[asyncio.subprocess.Process] = None
        self._timed_out = False
        self._remote_output_dir: Optional[str] = None
        self._work_dir: Optional[Path] = None

    @property
    def timed_out(self) -> bool:
        return self._timed_out

    @staticmethod
    def _resolve_so_targets(assets_dir: Path, abi: str) -> list[tuple[str, Path]]:
        libs_root = assets_dir / "libs"
        targets: list[tuple[str, Path]] = []
        if libs_root.is_dir():
            desired_abis = [abi]
            if abi == "arm64-v8a":
                desired_abis.append("armeabi-v7a")
            elif abi == "x86_64":
                desired_abis.append("x86")

            for target_abi in desired_abis:
                abi_dir = libs_root / target_abi
                if abi_dir.is_dir():
                    for so in sorted(abi_dir.glob("*.so")):
                        targets.append((target_abi, so))
            if targets:
                return targets

            for fallback_abi in ABI_FALLBACK_ORDER:
                abi_dir = libs_root / fallback_abi
                if abi_dir.is_dir():
                    sos = sorted(abi_dir.glob("*.so"))
                    if sos:
                        return [(fallback_abi, so) for so in sos]

            flat_libs = sorted(libs_root.glob("*.so"))
            if flat_libs:
                return [(abi, so) for so in flat_libs]

        return [(abi, so) for so in sorted(assets_dir.glob("*.so"))]

    async def prepare(self, serial: str, cfg: MonkeyConfig, work_dir: Path) -> None:
        if not cfg.package_name.strip():
            raise ValueError("Fastbot 引擎必须指定目标应用包名 (-p)")

        if not self.assets_dir or not self.assets_dir.is_dir():
            raise RuntimeError(
                "Fastbot 依赖包未配置：请在 Web 端「新建任务 → Fastbot 依赖包」上传 Fastbot .zip，"
                "或将 monkeyq.jar / framework.jar / fastbot-thirdpart.jar 放入 agent/assets/fastbot/"
            )

        missing = [
            jar for jar in REQUIRED_JARS if not (self.assets_dir / jar).is_file()
        ]
        if missing:
            raise RuntimeError(f"Fastbot 依赖缺失: {', '.join(missing)}")

        work_dir.mkdir(parents=True, exist_ok=True)
        self._work_dir = work_dir

        await self.adb.kill_monkey(serial)
        await self.adb.clear_logcat(serial)
        await self.adb.keep_screen_awake(serial)

        for jar in REQUIRED_JARS:
            await self.adb.push_file(serial, self.assets_dir / jar, f"/sdcard/{jar}")

        compat_local = self.assets_dir / COMPAT_JAR
        if not compat_local.is_file() and BUILTIN_COMPAT_JAR.is_file():
            compat_local = BUILTIN_COMPAT_JAR
        if compat_local.is_file():
            await self.adb.push_file(serial, compat_local, f"/sdcard/{COMPAT_JAR}")

        abi = await self.adb.get_device_abi(serial)
        so_targets = self._resolve_so_targets(self.assets_dir, abi)
        if not so_targets:
            logger.warning("No Fastbot .so files found in %s for ABI %s", self.assets_dir, abi)
        created_dirs: set[str] = set()
        for target_abi, so in so_targets:
            remote_dir = f"/data/local/tmp/{target_abi}"
            if remote_dir not in created_dirs:
                await self.adb.mkdir_remote(serial, remote_dir)
                created_dirs.add(remote_dir)
            await self.adb.push_file(serial, so, f"{remote_dir}/{so.name}")

        # Clean stale rule files on /sdcard/ so previous runs do not leak into this run
        for remote_rule in STALE_SDCARD_RULES:
            await self.adb.remove_remote_path(serial, remote_rule)

        opts = parse_fastbot_options(cfg)
        rules_dir = work_dir / "fastbot_rules"
        rules_dir.mkdir(parents=True, exist_ok=True)

        if opts.act_whitelist:
            awl_file = rules_dir / "awl.strings"
            awl_file.write_text("\n".join(opts.act_whitelist) + "\n", encoding="utf-8")
            await self.adb.push_file(serial, awl_file, "/sdcard/awl.strings")
        elif opts.act_blacklist:
            abl_file = rules_dir / "abl.strings"
            abl_file.write_text("\n".join(opts.act_blacklist) + "\n", encoding="utf-8")
            await self.adb.push_file(serial, abl_file, "/sdcard/abl.strings")

        if opts.max_config.strip():
            cfg_file = rules_dir / "max.config"
            cfg_file.write_text(opts.max_config.strip() + "\n", encoding="utf-8")
            await self.adb.push_file(serial, cfg_file, "/sdcard/max.config")

        if opts.widget_blacklist.strip():
            wb_file = rules_dir / "max.widget.black"
            wb_file.write_text(opts.widget_blacklist.strip(), encoding="utf-8")
            await self.adb.push_file(serial, wb_file, "/sdcard/max.widget.black")

        if opts.xpath_actions.strip():
            xp_file = rules_dir / "max.xpath.actions"
            xp_file.write_text(opts.xpath_actions.strip(), encoding="utf-8")
            await self.adb.push_file(serial, xp_file, "/sdcard/max.xpath.actions")

        self._remote_output_dir = (
            opts.output_directory.strip()
            or f"/sdcard/monkeyhub_fastbot_{self.run_id or 'run'}"
        )
        await self.adb.mkdir_remote(serial, self._remote_output_dir)

    def build_command(self, cfg: MonkeyConfig, seed_used: int) -> list[str]:
        return build_fastbot_command_args(cfg, remote_output_dir=self._remote_output_dir)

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
                logger.info(
                    "Fastbot duration limit %ss reached for %s, stopping",
                    cfg.duration_sec,
                    serial,
                )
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
            await self.adb.kill_monkey(serial)

    async def stop(self, serial: str) -> None:
        await self.adb.kill_monkey(serial)
        if self._proc and self._proc.returncode is None:
            try:
                self._proc.terminate()
                await asyncio.wait_for(self._proc.wait(), timeout=3.0)
            except asyncio.TimeoutError:
                self._proc.kill()
                await self._proc.wait()
            except ProcessLookupError:
                pass

    async def cleanup(self, serial: str) -> None:
        if self._remote_output_dir and self._work_dir:
            with contextlib.suppress(Exception):
                await self.adb.pull_path(
                    serial, self._remote_output_dir, self._work_dir / "fastbot_out"
                )
        for remote_rule in STALE_SDCARD_RULES:
            with contextlib.suppress(Exception):
                await self.adb.remove_remote_path(serial, remote_rule)
