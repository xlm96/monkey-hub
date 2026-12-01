import asyncio
import contextlib
import logging
import time
import uuid
from pathlib import Path
from typing import Awaitable, Callable, Optional

from shared.protocol.messages import RunIssuePayload

from ..adb.client import AdbClient
from .logcat_parser import LogcatIssueParser, ParsedIssue

logger = logging.getLogger("monkeyhub.agent.monitor.logcat")

IssueCallback = Callable[[RunIssuePayload, Optional[Path]], Awaitable[None]]
LogLineCallback = Callable[[str], Awaitable[None]]


class LogcatMonitor:
    def __init__(
        self,
        adb: AdbClient,
        serial: str,
        run_id: str,
        target_package: str,
        work_dir: Path,
        on_issue: IssueCallback,
        on_line: Optional[LogLineCallback] = None,
    ):
        self.adb = adb
        self.serial = serial
        self.run_id = run_id
        self.work_dir = work_dir
        self.on_issue = on_issue
        self.on_line = on_line
        self.parser = LogcatIssueParser(target_package=target_package)
        self._proc: Optional[asyncio.subprocess.Process] = None
        self._task: Optional[asyncio.Task] = None
        self._last_screenshot_ts: float = 0.0

    async def start(self) -> None:
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self._proc = await self.adb.spawn_logcat(self.serial)
        self._task = asyncio.create_task(self._read_loop())

    async def _emit_issue(self, parsed: ParsedIssue) -> None:
        screenshot_path: Optional[Path] = None
        screenshot_filename: Optional[str] = None
        now = time.monotonic()
        # Rate-limit screenshots to max 1 per 5 seconds during crash storms
        if now - self._last_screenshot_ts >= 5.0:
            self._last_screenshot_ts = now
            fname = f"issue_{uuid.uuid4().hex[:8]}.png"
            candidate = self.work_dir / fname
            ok = await self.adb.capture_screenshot(self.serial, candidate)
            if ok:
                screenshot_path = candidate
                screenshot_filename = fname

        payload = RunIssuePayload(
            run_id=self.run_id,
            serial=self.serial,
            issue_type=parsed.issue_type,
            fingerprint=parsed.fingerprint,
            summary=parsed.summary,
            stack_trace=parsed.stack_trace,
            log_excerpt=parsed.log_excerpt,
            occurred_at=parsed.occurred_at,
            screenshot_filename=screenshot_filename,
        )
        await self.on_issue(payload, screenshot_path)

    async def _read_loop(self) -> None:
        logcat_file = self.work_dir / "logcat.log"
        try:
            with logcat_file.open("w", encoding="utf-8", errors="replace") as f:
                if self._proc and self._proc.stdout:
                    while True:
                        raw = await self._proc.stdout.readline()
                        if not raw:
                            break
                        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                        f.write(line + "\n")
                        if self.on_line:
                            await self.on_line(line)
                        parsed = self.parser.feed_line(line)
                        if parsed:
                            await self._emit_issue(parsed)
            tail = self.parser.flush()
            if tail:
                await self._emit_issue(tail)
        except asyncio.CancelledError:
            tail = self.parser.flush()
            if tail:
                await self._emit_issue(tail)
            raise
        except Exception as exc:
            logger.warning("Logcat read loop error for %s: %s", self.serial, exc)

    async def stop(self) -> Path:
        if self._proc and self._proc.returncode is None:
            try:
                self._proc.terminate()
                await asyncio.wait_for(self._proc.wait(), timeout=2.0)
            except asyncio.TimeoutError:
                self._proc.kill()
                await self._proc.wait()
            except ProcessLookupError:
                pass
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        return self.work_dir / "logcat.log"
