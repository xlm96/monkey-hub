import asyncio
import contextlib
import logging
import re
from typing import Awaitable, Callable, Optional

from shared.protocol.messages import PerfMetricSample, RunPerfBatchPayload, utc_now

from ..adb.client import AdbClient

logger = logging.getLogger("monkeyhub.agent.monitor.perf")

PerfBatchCallback = Callable[[RunPerfBatchPayload], Awaitable[None]]

_TOTAL_PSS_RE = re.compile(r"TOTAL\s+PSS:\s*(\d+)", re.IGNORECASE)
_TOTAL_ROW_RE = re.compile(r"^\s*TOTAL\s+(\d+)\b", re.MULTILINE)
_NATIVE_HEAP_RE = re.compile(r"^\s*Native\s+Heap\s+(\d+)\b", re.MULTILINE | re.IGNORECASE)
_DALVIK_HEAP_RE = re.compile(r"^\s*Dalvik\s+Heap\s+(\d+)\b", re.MULTILINE | re.IGNORECASE)

_BATTERY_LEVEL_RE = re.compile(r"^\s*level:\s*(\d+)", re.MULTILINE | re.IGNORECASE)
_BATTERY_TEMP_RE = re.compile(r"^\s*temperature:\s*(-?\d+)", re.MULTILINE | re.IGNORECASE)

_LEGACY_PCT_RE = re.compile(r"(\d+(?:\.\d+)?)%")
_SYS_CPU_USER_SYS_RE = re.compile(
    r"(\d+(?:\.\d+)?)%user.*?(\d+(?:\.\d+)?)%sys", re.IGNORECASE
)
_LEGACY_CPU_HEADER_RE = re.compile(
    r"User\s+(\d+(?:\.\d+)?)%\s*,\s*System\s+(\d+(?:\.\d+)?)%", re.IGNORECASE
)


def parse_meminfo(output: str) -> tuple[Optional[float], Optional[float], Optional[float]]:
    """Parse `dumpsys meminfo <pkg>` into (pss_mb, native_heap_mb, dalvik_heap_mb)."""
    if not output:
        return None, None, None

    pss_kb: Optional[int] = None
    m_pss = _TOTAL_PSS_RE.search(output)
    if m_pss:
        pss_kb = int(m_pss.group(1))
    else:
        m_row = _TOTAL_ROW_RE.search(output)
        if m_row:
            pss_kb = int(m_row.group(1))

    native_match = _NATIVE_HEAP_RE.search(output)
    dalvik_match = _DALVIK_HEAP_RE.search(output)

    pss_mb = round(pss_kb / 1024.0, 2) if pss_kb is not None else None
    native_mb = round(int(native_match.group(1)) / 1024.0, 2) if native_match else None
    dalvik_mb = round(int(dalvik_match.group(1)) / 1024.0, 2) if dalvik_match else None
    return pss_mb, native_mb, dalvik_mb


def parse_battery(output: str) -> tuple[Optional[int], Optional[float]]:
    """Parse `dumpsys battery` into (battery_pct, temp_c)."""
    if not output:
        return None, None
    level_match = _BATTERY_LEVEL_RE.search(output)
    temp_match = _BATTERY_TEMP_RE.search(output)
    battery_pct = int(level_match.group(1)) if level_match else None
    temp_c = round(int(temp_match.group(1)) / 10.0, 1) if temp_match else None
    return battery_pct, temp_c


def parse_top_cpu(
    output: str,
    package_name: str = "",
    pid: Optional[int] = None,
) -> Optional[float]:
    """Parse `top -b -n 1` / `top -n 1` for target process CPU% or system CPU%."""
    if not output:
        return None

    lines = output.splitlines()
    target_pkg = package_name.strip()

    if not target_pkg and pid is None:
        for line in lines[:12]:
            m_sys = _SYS_CPU_USER_SYS_RE.search(line)
            if m_sys:
                return round(float(m_sys.group(1)) + float(m_sys.group(2)), 2)
            m_leg = _LEGACY_CPU_HEADER_RE.search(line)
            if m_leg:
                return round(float(m_leg.group(1)) + float(m_leg.group(2)), 2)
        return None

    cpu_col_idx: Optional[int] = None
    for line in lines[:20]:
        norm_line = (
            line.replace("S[%CPU]", "S %CPU")
            .replace("[", " ")
            .replace("]", " ")
        )
        cols = norm_line.split()
        if "PID" in cols and ("%CPU" in cols or "CPU%" in cols):
            for idx, col in enumerate(cols):
                if col in ("%CPU", "CPU%"):
                    cpu_col_idx = idx
                    break
            break

    matched_cpus: list[float] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        cols = stripped.split()
        is_match = False
        if pid is not None:
            if cols and cols[0].isdigit() and int(cols[0]) == pid:
                is_match = True
        elif target_pkg and target_pkg in cols[-1]:
            is_match = True

        if not is_match:
            continue

        if cpu_col_idx is not None and cpu_col_idx < len(cols):
            val_str = cols[cpu_col_idx].rstrip("%")
            try:
                matched_cpus.append(float(val_str))
                continue
            except ValueError:
                pass

        m_pct = _LEGACY_PCT_RE.search(stripped)
        if m_pct:
            matched_cpus.append(float(m_pct.group(1)))

    if not matched_cpus:
        return None
    return round(sum(matched_cpus), 2)


class PerfCollector:
    """Periodic lightweight performance sampler for Android device runs."""

    def __init__(
        self,
        adb: AdbClient,
        serial: str,
        run_id: str,
        target_package: str,
        interval_sec: int = 10,
        batch_size: int = 3,
        on_batch: Optional[PerfBatchCallback] = None,
    ):
        self.adb = adb
        self.serial = serial
        self.run_id = run_id
        # Handle comma-separated package names by taking the primary package
        self.target_package = (
            target_package.split(",")[0].strip() if target_package else ""
        )
        self.interval_sec = max(5, interval_sec)
        self.batch_size = max(1, batch_size)
        self.on_batch = on_batch

        self._stop_event = asyncio.Event()
        self._task: Optional[asyncio.Task] = None
        self._buffer: list[PerfMetricSample] = []

    async def start(self) -> None:
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop())

    async def collect_once(self) -> PerfMetricSample:
        pid_task = (
            self.adb.get_package_pid(self.serial, self.target_package)
            if self.target_package
            else asyncio.sleep(0, result=None)
        )
        mem_task = (
            self.adb.get_meminfo(self.serial, self.target_package)
            if self.target_package
            else asyncio.sleep(0, result="")
        )
        top_task = self.adb.get_top_snapshot(self.serial)
        bat_task = self.adb.get_battery_info(self.serial)

        pid, mem_out, top_out, bat_out = await asyncio.gather(
            pid_task, mem_task, top_task, bat_task, return_exceptions=True
        )

        safe_pid = pid if isinstance(pid, int) else None
        safe_mem = mem_out if isinstance(mem_out, str) else ""
        safe_top = top_out if isinstance(top_out, str) else ""
        safe_bat = bat_out if isinstance(bat_out, str) else ""

        pss_mb, native_mb, dalvik_mb = parse_meminfo(safe_mem)
        battery_pct, temp_c = parse_battery(safe_bat)
        cpu_pct = parse_top_cpu(safe_top, package_name=self.target_package, pid=safe_pid)

        return PerfMetricSample(
            ts=utc_now(),
            cpu_pct=cpu_pct,
            pss_mb=pss_mb,
            native_heap_mb=native_mb,
            dalvik_heap_mb=dalvik_mb,
            temp_c=temp_c,
            battery_pct=battery_pct,
        )

    async def flush(self) -> None:
        if not self._buffer or not self.on_batch:
            self._buffer.clear()
            return
        batch = list(self._buffer)
        self._buffer.clear()
        payload = RunPerfBatchPayload(
            run_id=self.run_id,
            serial=self.serial,
            samples=batch,
        )
        await self.on_batch(payload)

    async def _loop(self) -> None:
        # Initial brief warm-up so target app is launched by Monkey first
        try:
            await asyncio.wait_for(self._stop_event.wait(), timeout=2.0)
            return
        except asyncio.TimeoutError:
            pass

        while not self._stop_event.is_set():
            try:
                sample = await self.collect_once()
                if any(
                    v is not None
                    for v in (
                        sample.cpu_pct,
                        sample.pss_mb,
                        sample.temp_c,
                        sample.battery_pct,
                    )
                ):
                    self._buffer.append(sample)
                    if len(self._buffer) >= self.batch_size:
                        await self.flush()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.debug("Perf sample error on %s: %s", self.serial, exc)

            try:
                await asyncio.wait_for(
                    self._stop_event.wait(), timeout=float(self.interval_sec)
                )
            except asyncio.TimeoutError:
                pass

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        with contextlib.suppress(Exception):
            await self.flush()
