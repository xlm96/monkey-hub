import sys
from pathlib import Path

import pytest

SERVER_ROOT = Path(__file__).resolve().parents[1] / "server"
AGENT_ROOT = Path(__file__).resolve().parents[1] / "agent"


def _import_perf_collector():
    for mod_name in list(sys.modules):
        if mod_name == "app" or mod_name.startswith("app."):
            del sys.modules[mod_name]
    if str(SERVER_ROOT) in sys.path:
        sys.path.remove(str(SERVER_ROOT))
    if str(AGENT_ROOT) in sys.path:
        sys.path.remove(str(AGENT_ROOT))
    sys.path.insert(0, str(AGENT_ROOT))
    from app.monitors.perf_collector import (
        PerfCollector,
        parse_battery,
        parse_meminfo,
        parse_top_cpu,
    )

    return PerfCollector, parse_battery, parse_meminfo, parse_top_cpu


def test_parse_meminfo_android14_and_legacy():
    _, _, parse_meminfo, _ = _import_perf_collector()

    modern_out = """
** MEMINFO in pid 12345 [com.demo.app] **
                   Pss  Private  Private  SwapPss     Heap     Heap     Heap
                 Total    Dirty    Clean    Dirty     Size    Alloc     Free
                ------   ------   ------   ------   ------   ------   ------
  Native Heap    45210    45100        0        0    65536    48000    17536
  Dalvik Heap    22528    22400        0        0    32768    20000    12768
        TOTAL   102400    85000     1200      512    98304    68000    30304

 App Summary
                       Pss(KB)                        Rss(KB)
                        ------                         ------
           TOTAL PSS:   102400            TOTAL RSS:   140000
    """
    pss, native, dalvik = parse_meminfo(modern_out)
    assert pss == 100.0
    assert native == round(45210 / 1024.0, 2)
    assert dalvik == 22.0

    legacy_out = """
  Native Heap    10240    10000        0
  Dalvik Heap     5120     5000        0
        TOTAL    30720    25000      200
    """
    pss2, native2, dalvik2 = parse_meminfo(legacy_out)
    assert pss2 == 30.0
    assert native2 == 10.0
    assert dalvik2 == 5.0


def test_parse_battery_and_top_cpu():
    _, parse_battery, _, parse_top_cpu = _import_perf_collector()

    bat_out = """
Current Battery Service state:
  AC powered: false
  USB powered: true
  status: 2
  level: 84
  scale: 100
  temperature: 396
    """
    level, temp = parse_battery(bat_out)
    assert level == 84
    assert temp == 39.6

    toybox_top = """
Tasks: 215 total,   1 running, 214 sleeping,   0 stopped,   0 zombie
  Mem:  7843210K total,  6123456K used
400%cpu  45%user   0%nice  25%sys 330%idle
  PID USER         PR  NI VIRT  RES  SHR S[%CPU] %MEM     TIME+ ARGS
 4321 u0_a210      10 -10 2.1G 180M 110M S 28.4   2.3   0:12.34 com.demo.app
 4322 u0_a210      10 -10 1.8G  90M  60M S  4.1   1.1   0:02.10 com.demo.app:push
    """
    assert parse_top_cpu(toybox_top, package_name="com.demo.app", pid=4321) == 28.4
    assert parse_top_cpu(toybox_top, package_name="com.demo.app", pid=None) == 32.5
    assert parse_top_cpu(toybox_top, package_name="", pid=None) == 70.0


@pytest.mark.asyncio
async def test_perf_collector_collect_and_flush():
    PerfCollector, _, _, _ = _import_perf_collector()

    class FakeAdb:
        async def get_package_pid(self, serial, package_name):
            return 1001

        async def get_meminfo(self, serial, package_name):
            return "  Native Heap 10240\n  Dalvik Heap 5120\n  TOTAL PSS: 51200\n"

        async def get_top_snapshot(self, serial):
            return "  PID USER PR NI VIRT RES SHR S %CPU %MEM TIME+ ARGS\n 1001 u0 10 0 1G 50M 20M S 15.5 1.0 0:01 com.demo.app\n"

        async def get_battery_info(self, serial):
            return "  level: 92\n  temperature: 365\n"

    batches = []

    async def _on_batch(payload):
        batches.append(payload)

    collector = PerfCollector(
        adb=FakeAdb(),
        serial="dev-1",
        run_id="run-1",
        target_package="com.demo.app",
        interval_sec=5,
        batch_size=2,
        on_batch=_on_batch,
    )
    sample = await collector.collect_once()
    assert sample.pss_mb == 50.0
    assert sample.cpu_pct == 15.5
    assert sample.temp_c == 36.5
    assert sample.battery_pct == 92

    collector._buffer.append(sample)
    await collector.flush()
    assert len(batches) == 1
    assert batches[0].run_id == "run-1"
    assert len(batches[0].samples) == 1
