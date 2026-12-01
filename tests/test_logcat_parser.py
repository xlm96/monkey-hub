import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[1] / "agent"
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from app.monitors.logcat_parser import LogcatIssueParser
from shared.protocol.enums import IssueType


def test_java_crash_parsing_and_fingerprint_dedup():
    parser = LogcatIssueParser(target_package="com.demo.app", context_size=20)
    sample_crash_1 = [
        "12-01 13:50:00.100  1000  1001 D DemoTag: user clicked button",
        "12-01 13:50:00.200  2000  2001 E AndroidRuntime: FATAL EXCEPTION: main",
        "12-01 13:50:00.200  2000  2001 E AndroidRuntime: Process: com.demo.app, PID: 2000",
        "12-01 13:50:00.200  2000  2001 E AndroidRuntime: java.lang.NullPointerException: Attempt to invoke virtual method",
        "12-01 13:50:00.200  2000  2001 E AndroidRuntime: \tat com.demo.app.MainActivity.onClick(MainActivity.java:42)",
        "12-01 13:50:00.200  2000  2001 E AndroidRuntime: \tat android.view.View.performClick(View.java:7125)",
        "12-01 13:50:00.210  1000  1001 I ActivityManager: Process com.demo.app has died",
    ]
    issues = []
    for line in sample_crash_1:
        ev = parser.feed_line(line)
        if ev:
            issues.append(ev)

    assert len(issues) == 1
    first = issues[0]
    assert first.issue_type == IssueType.CRASH
    assert "NullPointerException" in first.summary
    assert "user clicked button" in first.log_excerpt

    # Same crash with different PID should produce identical fingerprint
    sample_crash_2 = [
        l.replace("PID: 2000", "PID: 9999").replace("2000  2001", "9999  9998")
        for l in sample_crash_1
    ]
    issues2 = []
    for line in sample_crash_2:
        ev = parser.feed_line(line)
        if ev:
            issues2.append(ev)
    assert len(issues2) == 1
    assert issues2[0].fingerprint == first.fingerprint


def test_anr_and_native_crash_parsing():
    parser = LogcatIssueParser(target_package="com.demo.app")
    lines = [
        "12-01 13:55:00.100   900   910 E ActivityManager: ANR in com.demo.app (com.demo.app/.MainActivity)",
        "12-01 13:55:00.100   900   910 E ActivityManager: Reason: Input dispatching timed out",
        "12-01 13:55:00.100   900   910 E ActivityManager: Load: 4.5 / 3.2 / 2.1",
        "12-01 13:55:05.000   500   500 D OtherTag: normal log",
        "12-01 13:56:00.000   300   300 F DEBUG   : *** *** *** *** *** *** *** *** *** *** *** *** *** *** *** ***",
        "12-01 13:56:00.000   300   300 F DEBUG   : Build fingerprint: 'google/sdk/generic:14'",
        "12-01 13:56:00.000   300   300 F DEBUG   : pid: 4512, tid: 4512, name: main  >>> com.demo.app <<<",
        "12-01 13:56:00.000   300   300 F DEBUG   : signal 11 (SIGSEGV), code 1 (SEGV_MAPERR), fault addr 0x0",
        "12-01 13:56:00.000   300   300 F DEBUG   :       #00 pc 0000000000012340  /data/app/com.demo.app/libnative.so",
    ]
    found = []
    for line in lines:
        ev = parser.feed_line(line)
        if ev:
            found.append(ev)
    tail = parser.flush()
    if tail:
        found.append(tail)

    assert len(found) == 2
    assert found[0].issue_type == IssueType.ANR
    assert "Input dispatching timed out" in found[0].summary
    assert found[1].issue_type == IssueType.NATIVE_CRASH
    assert "SIGSEGV" in found[1].summary
