import hashlib
import re
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from shared.protocol.enums import IssueType

# Matches standard logcat -v threadtime prefix:
# 12-01 13:45:10.123  1234  5678 E AndroidRuntime: FATAL EXCEPTION: main
LOGCAT_LINE_RE = re.compile(
    r"^\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}\.\d+\s+\d+\s+\d+\s+[VDIWEFA]\s+([^:]+):\s*(.*)$"
)
PROCESS_RE = re.compile(r"Process:\s*([^\s,]+)")
ANR_IN_RE = re.compile(r"ANR in\s+([^\s(]+)")
NATIVE_BANNER = "*** *** *** *** *** *** *** *** *** *** *** *** *** *** *** ***"


@dataclass
class ParsedIssue:
    issue_type: IssueType
    fingerprint: str
    summary: str
    stack_trace: str
    log_excerpt: str
    occurred_at: datetime


def _compute_fingerprint(issue_type: IssueType, header: str, stack_lines: list[str]) -> str:
    # Normalize addresses/PIDs/line-specific hex noise for stable grouping
    normalized_frames = []
    for line in stack_lines[:6]:
        cleaned = re.sub(r"0x[0-9a-fA-F]+", "0xADDR", line.strip())
        cleaned = re.sub(r"\bpc\s+[0-9a-fA-F]+\b", "pc ADDR", cleaned)
        cleaned = re.sub(r"PID:\s*\d+", "PID:N", cleaned)
        normalized_frames.append(cleaned)
    raw = f"{issue_type.value}|{header.strip()}|" + "|".join(normalized_frames)
    return hashlib.md5(raw.encode("utf-8", errors="replace")).hexdigest()[:16]


class LogcatIssueParser:
    def __init__(self, target_package: str = "", context_size: int = 120):
        self.target_packages = {
            p.strip() for p in target_package.split(",") if p.strip()
        }
        self._ring: deque[str] = deque(maxlen=context_size)

        self._mode: Optional[str] = None  # "crash" | "anr" | "native"
        self._crash_pid_tag: str = ""
        self._current_lines: list[str] = []
        self._current_pkg: str = ""

    def _matches_target(self, pkg: str, text_block: str) -> bool:
        if not self.target_packages:
            return True
        if pkg and any(pkg == t or pkg.startswith(t + ":") for t in self.target_packages):
            return True
        return any(t in text_block for t in self.target_packages)

    def feed_line(self, line: str) -> Optional[ParsedIssue]:
        self._ring.append(line)
        m = LOGCAT_LINE_RE.match(line)
        tag = m.group(1).strip() if m else ""
        msg = m.group(2) if m else line

        emitted: Optional[ParsedIssue] = None

        if self._mode == "crash":
            if tag == "AndroidRuntime" or msg.startswith("FATAL EXCEPTION:") or msg.startswith("\tat ") or msg.startswith("Caused by:"):
                self._current_lines.append(msg)
                pm = PROCESS_RE.search(msg)
                if pm:
                    self._current_pkg = pm.group(1)
                if len(self._current_lines) < 60:
                    return None
            emitted = self._finalize_current()

        elif self._mode == "anr":
            if tag in ("ActivityManager", "AnrConsumer") and (
                msg.startswith("Reason:")
                or msg.startswith("Parent:")
                or msg.startswith("Load:")
                or msg.startswith("CPU usage")
                or msg.strip().startswith("%")
                or "TOTAL:" in msg
            ):
                self._current_lines.append(msg)
                if len(self._current_lines) < 40:
                    return None
            emitted = self._finalize_current()

        elif self._mode == "native":
            if tag in ("DEBUG", "libc", "google-breakpad") or msg.startswith("#") or "backtrace:" in msg or "Build fingerprint:" in msg or "pid:" in msg or "signal " in msg:
                self._current_lines.append(msg)
                if len(self._current_lines) < 60:
                    return None
            emitted = self._finalize_current()

        # Check if current line starts a new issue
        if "FATAL EXCEPTION:" in msg and (tag == "AndroidRuntime" or not tag):
            self._mode = "crash"
            self._current_lines = [msg]
            self._current_pkg = ""
        elif "ANR in " in msg and (tag in ("ActivityManager", "AnrConsumer") or not tag):
            self._mode = "anr"
            self._current_lines = [msg]
            am = ANR_IN_RE.search(msg)
            self._current_pkg = am.group(1) if am else ""
        elif NATIVE_BANNER in msg:
            self._mode = "native"
            self._current_lines = [msg]
            self._current_pkg = ""

        return emitted

    def flush(self) -> Optional[ParsedIssue]:
        if self._mode is not None:
            return self._finalize_current()
        return None

    def _finalize_current(self) -> Optional[ParsedIssue]:
        mode = self._mode
        lines = self._current_lines
        pkg = self._current_pkg
        self._mode = None
        self._current_lines = []
        self._current_pkg = ""

        if not mode or not lines:
            return None

        stack_trace = "\n".join(lines)
        if not self._matches_target(pkg, stack_trace):
            return None

        if mode == "crash":
            issue_type = IssueType.CRASH
            exc_line = next(
                (
                    l
                    for l in lines
                    if ("Exception" in l or "Error" in l)
                    and not l.startswith("FATAL EXCEPTION:")
                ),
                lines[0],
            )
            at_frames = [l for l in lines if l.strip().startswith("at ")]
            summary = f"[{pkg or 'App'}] {exc_line.strip()}"[:500]
            fp = _compute_fingerprint(issue_type, exc_line, at_frames or lines[1:6])

        elif mode == "anr":
            issue_type = IssueType.ANR
            reason_line = next((l for l in lines if l.strip().startswith("Reason:")), "")
            summary = f"ANR in {pkg or 'App'} {reason_line}".strip()[:500]
            fp = _compute_fingerprint(issue_type, pkg or lines[0], [reason_line] if reason_line else lines[:3])

        else:
            issue_type = IssueType.NATIVE_CRASH
            signal_line = next((l for l in lines if "signal " in l or "Abort message:" in l), lines[0])
            bt_frames = [l for l in lines if l.strip().startswith("#")]
            summary = f"Native Crash: {signal_line.strip()}"[:500]
            fp = _compute_fingerprint(issue_type, signal_line, bt_frames or lines[1:6])

        return ParsedIssue(
            issue_type=issue_type,
            fingerprint=fp,
            summary=summary,
            stack_trace=stack_trace,
            log_excerpt="\n".join(self._ring),
            occurred_at=datetime.now(timezone.utc),
        )
