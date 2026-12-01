import asyncio
import contextlib
import hashlib
import logging
import shutil
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Awaitable, Callable, Optional

import httpx

from shared.protocol.config_schema import MonkeyConfig
from shared.protocol.enums import EngineType, RunStatus
from shared.protocol.messages import (
    RunIssuePayload,
    RunLogChunkPayload,
    RunPerfBatchPayload,
    RunStatusPayload,
    TaskDispatchPayload,
    TaskStopPayload,
)

from .adb.client import AdbClient
from .engines.adb_monkey import create_engine
from .engines.base import BaseStressEngine
from .monitors.logcat_monitor import LogcatMonitor
from .monitors.perf_collector import PerfCollector

logger = logging.getLogger("monkeyhub.agent.runner")

SendFn = Callable[[str, dict], Awaitable[bool]]


@dataclass
class ActiveRun:
    dispatch: TaskDispatchPayload
    work_dir: Path
    stop_event: asyncio.Event = field(default_factory=asyncio.Event)
    manual_stop: bool = False
    subscribed_logs: bool = False
    task: Optional[asyncio.Task] = None
    engine: Optional[BaseStressEngine] = None
    log_buffer: list[str] = field(default_factory=list)


class DeviceRunCoordinator:
    def __init__(
        self,
        adb: AdbClient,
        work_root: Path,
        http_base_url: str,
        agent_token: str,
        send_critical: SendFn,
        send_best_effort: SendFn,
        fastbot_dir: Optional[Path] = None,
    ):
        self.adb = adb
        self.work_root = work_root
        self.http_base_url = http_base_url.rstrip("/")
        self.agent_token = agent_token
        self.send_critical = send_critical
        self.send_best_effort = send_best_effort
        self.fastbot_dir = fastbot_dir
        self.active_runs: dict[str, ActiveRun] = {}
        self._apk_locks: dict[str, asyncio.Lock] = {}
        self._engine_bundle_locks: dict[str, asyncio.Lock] = {}

    @staticmethod
    def _read_log_tail(log_path: Path, max_lines: int = 25, max_chars: int = 2000) -> str:
        if not log_path.is_file():
            return ""
        try:
            text = log_path.read_text(encoding="utf-8", errors="replace")
            lines = [ln for ln in text.splitlines() if ln.strip()]
            if not lines:
                return ""
            tail = "\n".join(lines[-max_lines:])
            if len(tail) > max_chars:
                tail = tail[-max_chars:]
            return tail
        except Exception:
            return ""

    @staticmethod
    def _file_md5(path: Path) -> str:
        h = hashlib.md5()
        with path.open("rb") as f:
            while chunk := f.read(65536):
                h.update(chunk)
        return h.hexdigest()

    async def _ensure_cached_apk(
        self, download_url: str, expected_md5: str, filename: Optional[str] = None
    ) -> Path:
        lock = self._apk_locks.setdefault(expected_md5, asyncio.Lock())
        async with lock:
            cache_dir = self.work_root / "apk_cache"
            cache_dir.mkdir(parents=True, exist_ok=True)
            target_path = cache_dir / f"{expected_md5}.apk"
            if target_path.exists() and self._file_md5(target_path) == expected_md5:
                logger.info("Reusing cached APK %s (%s)", filename or target_path.name, expected_md5)
                return target_path

            full_url = (
                f"{self.http_base_url}{download_url}"
                if download_url.startswith("/")
                else download_url
            )
            tmp_path = cache_dir / f"{expected_md5}.apk.part"
            logger.info("Downloading APK %s from %s", filename or expected_md5, full_url)
            async with httpx.AsyncClient(timeout=120.0) as client:
                async with client.stream(
                    "GET",
                    full_url,
                    headers={"X-Agent-Token": self.agent_token},
                ) as resp:
                    if resp.status_code >= 400:
                        body = await resp.aread()
                        raise RuntimeError(
                            f"下载 APK 失败 ({resp.status_code}): {body.decode('utf-8', errors='replace')}"
                        )
                    h = hashlib.md5()
                    with tmp_path.open("wb") as f:
                        async for chunk in resp.aiter_bytes(chunk_size=65536):
                            f.write(chunk)
                            h.update(chunk)
                    actual_md5 = h.hexdigest()
                    if expected_md5 and actual_md5 != expected_md5:
                        tmp_path.unlink(missing_ok=True)
                        raise RuntimeError(
                            f"APK MD5 校验失败: 期望 {expected_md5}，实际 {actual_md5}"
                        )
            tmp_path.replace(target_path)
            return target_path

    async def _ensure_fastbot_bundle(self, download_url: str, expected_md5: str) -> Path:
        lock = self._engine_bundle_locks.setdefault(f"fastbot:{expected_md5}", asyncio.Lock())
        async with lock:
            cache_base = self.work_root / "engine_cache" / "fastbot"
            extract_dir = cache_base / expected_md5
            marker = extract_dir / ".ready"
            if marker.is_file() and (extract_dir / "monkeyq.jar").is_file():
                return extract_dir

            cache_base.mkdir(parents=True, exist_ok=True)
            full_url = (
                f"{self.http_base_url}{download_url}"
                if download_url.startswith("/")
                else download_url
            )
            zip_tmp = cache_base / f"{expected_md5}.zip.part"
            logger.info("Downloading Fastbot bundle (%s) from %s", expected_md5, full_url)
            async with httpx.AsyncClient(timeout=120.0) as client:
                async with client.stream(
                    "GET",
                    full_url,
                    headers={"X-Agent-Token": self.agent_token},
                ) as resp:
                    if resp.status_code >= 400:
                        body = await resp.aread()
                        raise RuntimeError(
                            f"下载 Fastbot 依赖包失败 ({resp.status_code}): {body.decode('utf-8', errors='replace')}"
                        )
                    h = hashlib.md5()
                    with zip_tmp.open("wb") as f:
                        async for chunk in resp.aiter_bytes(chunk_size=65536):
                            f.write(chunk)
                            h.update(chunk)
                    actual_md5 = h.hexdigest()
                    if expected_md5 and actual_md5 != expected_md5:
                        zip_tmp.unlink(missing_ok=True)
                        raise RuntimeError(
                            f"Fastbot 依赖包 MD5 校验失败: 期望 {expected_md5}，实际 {actual_md5}"
                        )

            if extract_dir.exists():
                shutil.rmtree(extract_dir, ignore_errors=True)
            extract_dir.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(zip_tmp, "r") as zf:
                zf.extractall(extract_dir)
            zip_tmp.unlink(missing_ok=True)
            marker.write_text(expected_md5, encoding="utf-8")
            return extract_dir

    @property
    def active_count(self) -> int:
        return len(self.active_runs)

    def set_log_subscription(self, run_id: str, enabled: bool) -> None:
        run = self.active_runs.get(run_id)
        if run:
            run.subscribed_logs = enabled

    async def start_run(self, dispatch: TaskDispatchPayload) -> None:
        if dispatch.run_id in self.active_runs:
            return
        work_dir = self.work_root / "runs" / dispatch.run_id
        work_dir.mkdir(parents=True, exist_ok=True)
        active = ActiveRun(dispatch=dispatch, work_dir=work_dir)
        self.active_runs[dispatch.run_id] = active
        active.task = asyncio.create_task(self._execute(active))

    async def stop_run(self, payload: TaskStopPayload) -> None:
        active = self.active_runs.get(payload.run_id)
        if not active:
            return
        active.manual_stop = True
        active.stop_event.set()
        if active.engine:
            await active.engine.stop(active.dispatch.serial)

    async def _upload_file(self, run_id: str, file_type: str, file_path: Path) -> None:
        if not file_path.exists() or not self.http_base_url:
            return
        url = f"{self.http_base_url}/api/files/runs/{run_id}/upload"
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                with file_path.open("rb") as f:
                    resp = await client.post(
                        url,
                        headers={"X-Agent-Token": self.agent_token},
                        data={"file_type": file_type},
                        files={"file": (file_path.name, f)},
                    )
                    if resp.status_code >= 400:
                        logger.warning("Upload %s failed (%s): %s", file_type, resp.status_code, resp.text)
        except Exception as exc:
            logger.warning("Upload %s exception for %s: %s", file_type, run_id, exc)

    async def _execute(self, active: ActiveRun) -> None:
        d = active.dispatch
        run_id = d.run_id
        serial = d.serial
        monkey_log = active.work_dir / "monkey.log"
        logcat_monitor: Optional[LogcatMonitor] = None
        perf_collector: Optional[PerfCollector] = None

        async def _flush_log_loop() -> None:
            while not active.stop_event.is_set():
                await asyncio.sleep(0.5)
                if active.subscribed_logs and active.log_buffer:
                    lines = active.log_buffer[:100]
                    del active.log_buffer[:100]
                    await self.send_best_effort(
                        "run.log_chunk",
                        RunLogChunkPayload(run_id=run_id, stream="monkey", lines=lines).model_dump(
                            mode="json"
                        ),
                    )
                elif not active.subscribed_logs and len(active.log_buffer) > 200:
                    del active.log_buffer[:-200]

        flush_task = asyncio.create_task(_flush_log_loop())
        started_at = datetime.now(timezone.utc)

        try:
            await self.send_critical(
                "run.status",
                RunStatusPayload(
                    run_id=run_id,
                    status=RunStatus.PREPARING,
                    seed_used=d.seed_used,
                ).model_dump(mode="json"),
            )

            cfg = MonkeyConfig.model_validate(d.effective_config)
            engine_assets_dir: Optional[Path] = None
            if d.engine_type == EngineType.FASTBOT:
                if d.engine_bundle_url and d.engine_bundle_md5:
                    engine_assets_dir = await self._ensure_fastbot_bundle(
                        d.engine_bundle_url, d.engine_bundle_md5
                    )
                elif self.fastbot_dir and self.fastbot_dir.is_dir():
                    engine_assets_dir = self.fastbot_dir

            engine = create_engine(
                d.engine_type,
                self.adb,
                assets_dir=engine_assets_dir,
                run_id=run_id,
            )
            active.engine = engine

            if d.apk_download_url and d.apk_md5:
                apk_path = await self._ensure_cached_apk(
                    d.apk_download_url, d.apk_md5, d.apk_filename
                )
                await self.adb.install_apk(serial, apk_path)

            await engine.prepare(serial, cfg, active.work_dir)

            async def _on_issue(issue: RunIssuePayload, screenshot_path: Optional[Path]) -> None:
                if screenshot_path:
                    await self._upload_file(run_id, "screenshot", screenshot_path)
                await self.send_critical("run.issue", issue.model_dump(mode="json"))

            async def _on_log_line(line: str) -> None:
                if active.subscribed_logs:
                    active.log_buffer.append(line)

            async def _on_perf_batch(batch: RunPerfBatchPayload) -> None:
                await self.send_critical("run.perf_batch", batch.model_dump(mode="json"))

            logcat_monitor = LogcatMonitor(
                adb=self.adb,
                serial=serial,
                run_id=run_id,
                target_package=cfg.package_name,
                work_dir=active.work_dir,
                on_issue=_on_issue,
            )
            await logcat_monitor.start()

            if cfg.enable_perf_monitor:
                perf_collector = PerfCollector(
                    adb=self.adb,
                    serial=serial,
                    run_id=run_id,
                    target_package=cfg.package_name,
                    interval_sec=cfg.perf_interval_sec,
                    batch_size=3,
                    on_batch=_on_perf_batch,
                )
                await perf_collector.start()

            await self.send_critical(
                "run.status",
                RunStatusPayload(
                    run_id=run_id,
                    status=RunStatus.RUNNING,
                    seed_used=d.seed_used,
                    started_at=started_at,
                ).model_dump(mode="json"),
            )

            rc = await engine.run(
                serial=serial,
                cfg=cfg,
                seed_used=d.seed_used,
                log_path=monkey_log,
                stop_event=active.stop_event,
                on_line=_on_log_line,
            )

            if perf_collector:
                await perf_collector.stop()
                perf_collector = None

            logcat_path = await logcat_monitor.stop()
            logcat_monitor = None

            # Upload collected artifacts before finalizing status
            with contextlib.suppress(Exception):
                await engine.cleanup(serial)
            await self._upload_file(run_id, "monkey_log", monkey_log)
            await self._upload_file(run_id, "logcat_log", logcat_path)

            ended_at = datetime.now(timezone.utc)
            timed_out = bool(getattr(engine, "timed_out", False))
            if active.manual_stop:
                final_status = RunStatus.STOPPED
                err_msg = None
            elif timed_out or rc == 0:
                final_status = RunStatus.COMPLETED
                err_msg = None
            else:
                final_status = RunStatus.FAILED
                tail = self._read_log_tail(monkey_log)
                if tail:
                    err_msg = f"压测进程异常退出 (exit code {rc})\n\n--- 进程输出尾部 ---\n{tail}"
                else:
                    err_msg = f"压测进程异常退出 (exit code {rc})"

            await self.send_critical(
                "run.status",
                RunStatusPayload(
                    run_id=run_id,
                    status=final_status,
                    seed_used=d.seed_used,
                    error_msg=err_msg,
                    ended_at=ended_at,
                ).model_dump(mode="json"),
            )

        except Exception as exc:
            logger.exception("Execution failed for run %s (%s): %s", run_id, serial, exc)
            if perf_collector:
                with contextlib.suppress(Exception):
                    await perf_collector.stop()
            if logcat_monitor:
                with contextlib.suppress(Exception):
                    logcat_path = await logcat_monitor.stop()
                    await self._upload_file(run_id, "logcat_log", logcat_path)
            if monkey_log.exists():
                await self._upload_file(run_id, "monkey_log", monkey_log)
            await self.send_critical(
                "run.status",
                RunStatusPayload(
                    run_id=run_id,
                    status=RunStatus.FAILED,
                    seed_used=d.seed_used,
                    error_msg=str(exc),
                    ended_at=datetime.now(timezone.utc),
                ).model_dump(mode="json"),
            )
        finally:
            active.stop_event.set()
            flush_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await flush_task
            if active.subscribed_logs and active.log_buffer:
                await self.send_best_effort(
                    "run.log_chunk",
                    RunLogChunkPayload(
                        run_id=run_id, stream="monkey", lines=list(active.log_buffer)
                    ).model_dump(mode="json"),
                )
            self.active_runs.pop(run_id, None)
