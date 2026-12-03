from __future__ import annotations

import json
import os
import plistlib
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, urlencode, urlparse


PROTOCOL_SCHEME = "monkeyhub"


@dataclass(frozen=True)
class ConnectUriParams:
    server: str
    token: str
    name: Optional[str] = None


def build_connect_uri(server: str, token: str, name: Optional[str] = None) -> str:
    params: dict[str, str] = {"server": server, "token": token}
    if name and name.strip():
        params["name"] = name.strip()
    return f"{PROTOCOL_SCHEME}://connect?{urlencode(params)}"


def parse_connect_uri(uri: str) -> ConnectUriParams:
    raw = (uri or "").strip().strip('"').strip("'")
    parsed = urlparse(raw)
    if parsed.scheme.lower() != PROTOCOL_SCHEME:
        raise ValueError(f"不支持的协议前缀: {parsed.scheme!r}，应为 {PROTOCOL_SCHEME}://")

    action = (parsed.netloc or parsed.path.lstrip("/")).strip("/").lower()
    if action != "connect":
        raise ValueError(f"不支持的操作: {action!r}，仅支持 {PROTOCOL_SCHEME}://connect")

    query = parse_qs(parsed.query)
    server = (query.get("server", [""])[0] or "").strip()
    token = (query.get("token", [""])[0] or "").strip()
    name = (query.get("name", [""])[0] or "").strip() or None

    if not server:
        raise ValueError("URI 缺少 server 参数")
    server_parsed = urlparse(server)
    if server_parsed.scheme.lower() not in ("ws", "wss") or not server_parsed.hostname:
        raise ValueError(f"无效的 WebSocket 地址: {server!r}（仅允许 ws:// 或 wss://）")
    if not token:
        raise ValueError("URI 缺少 token 参数")

    return ConnectUriParams(server=server, token=token, name=name)


def is_pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        try:
            exit_code = ctypes.c_ulong()
            if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return exit_code.value == STILL_ACTIVE
            return False
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


class AgentInstanceLock:
    """PID-file based single-instance guard to prevent duplicate agents on repeated clicks."""

    def __init__(self, work_dir: Path, server_url: str) -> None:
        self.work_dir = work_dir
        self.pid_file = work_dir / "agent.pid"
        self.server_url = server_url
        self._acquired = False

    def check_existing(self) -> Optional[dict]:
        if not self.pid_file.exists():
            return None
        try:
            data = json.loads(self.pid_file.read_text(encoding="utf-8"))
            pid = int(data.get("pid", 0))
            if pid and pid != os.getpid() and is_pid_alive(pid):
                return data
        except Exception:
            pass
        return None

    def acquire(self) -> tuple[bool, Optional[dict]]:
        self.work_dir.mkdir(parents=True, exist_ok=True)
        existing = self.check_existing()
        if existing is not None:
            return False, existing
        payload = {
            "pid": os.getpid(),
            "server": self.server_url,
            "started_at": int(time.time()),
        }
        self.pid_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        self._acquired = True
        return True, None

    def release(self) -> None:
        if not self._acquired:
            return
        try:
            if self.pid_file.exists():
                data = json.loads(self.pid_file.read_text(encoding="utf-8"))
                if int(data.get("pid", 0)) == os.getpid():
                    self.pid_file.unlink(missing_ok=True)
        except Exception:
            pass
        self._acquired = False


def install_protocol(
    python_executable: Optional[str] = None,
    run_py_path: Optional[Path] = None,
) -> str:
    py_exe = str(Path(python_executable or sys.executable).resolve())
    script = (run_py_path or (Path(__file__).resolve().parents[1] / "run.py")).resolve()

    if sys.platform == "win32":
        return _install_windows(py_exe, script)
    if sys.platform == "darwin":
        return _install_macos(py_exe, script)
    return _install_linux(py_exe, script)


def uninstall_protocol() -> str:
    if sys.platform == "win32":
        return _uninstall_windows()
    if sys.platform == "darwin":
        return _uninstall_macos()
    return _uninstall_linux()


def _install_windows(py_exe: str, script: Path) -> str:
    import winreg

    base_key = rf"Software\Classes\{PROTOCOL_SCHEME}"
    cmd = f'"{py_exe}" "{script}" --uri "%1"'

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base_key) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, "URL:MonkeyHub Agent Protocol")
        winreg.SetValueEx(key, "URL Protocol", 0, winreg.REG_SZ, "")

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{base_key}\DefaultIcon") as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, f'"{py_exe}",0')

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{base_key}\shell\open\command") as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, cmd)

    return f"已为当前用户注册 {PROTOCOL_SCHEME}:// 协议 (HKCU\\{base_key}) -> {cmd}"


def _uninstall_windows() -> str:
    import winreg

    base_key = rf"Software\Classes\{PROTOCOL_SCHEME}"
    subkeys = [
        rf"{base_key}\shell\open\command",
        rf"{base_key}\shell\open",
        rf"{base_key}\shell",
        rf"{base_key}\DefaultIcon",
        base_key,
    ]
    removed = False
    for sub in subkeys:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
            removed = True
        except FileNotFoundError:
            pass
    if removed:
        return f"已卸载 {PROTOCOL_SCHEME}:// 协议 (HKCU\\{base_key})"
    return f"未发现已注册的 {PROTOCOL_SCHEME}:// 协议"


def _install_macos(py_exe: str, script: Path) -> str:
    apps_dir = Path.home() / "Applications"
    apps_dir.mkdir(parents=True, exist_ok=True)
    app_path = apps_dir / "MonkeyHubAgent.app"
    if app_path.exists():
        shutil.rmtree(app_path)

    escaped_py = py_exe.replace("\\", "\\\\").replace('"', '\\"')
    escaped_script = str(script).replace("\\", "\\\\").replace('"', '\\"')
    applescript = (
        "on open location this_URL\n"
        f'  set cmd to quoted form of "{escaped_py}" & " " & quoted form of "{escaped_script}" & " --uri " & quoted form of this_URL\n'
        '  tell application "Terminal"\n'
        "    activate\n"
        "    do script cmd\n"
        "  end tell\n"
        "end open location\n"
    )

    subprocess.run(
        ["osacompile", "-o", str(app_path), "-e", applescript],
        check=True,
    )

    plist_path = app_path / "Contents" / "Info.plist"
    with plist_path.open("rb") as fp:
        plist_data = plistlib.load(fp)
    plist_data["CFBundleIdentifier"] = "com.monkeyhub.agent"
    plist_data["CFBundleName"] = "MonkeyHubAgent"
    plist_data["CFBundleURLTypes"] = [
        {
            "CFBundleURLName": "MonkeyHub Agent Protocol",
            "CFBundleURLSchemes": [PROTOCOL_SCHEME],
        }
    ]
    with plist_path.open("wb") as fp:
        plistlib.dump(plist_data, fp)

    lsregister = (
        "/System/Library/Frameworks/CoreServices.framework/Frameworks/"
        "LaunchServices.framework/Support/lsregister"
    )
    if Path(lsregister).exists():
        subprocess.run([lsregister, "-f", str(app_path)], check=False)

    return f"已注册 {PROTOCOL_SCHEME}:// 协议 -> {app_path}"


def _uninstall_macos() -> str:
    app_path = Path.home() / "Applications" / "MonkeyHubAgent.app"
    if app_path.exists():
        shutil.rmtree(app_path)
        return f"已卸载 {PROTOCOL_SCHEME}:// 协议并移除 {app_path}"
    return f"未发现已注册的 {app_path}"


def _install_linux(py_exe: str, script: Path) -> str:
    apps_dir = Path.home() / ".local" / "share" / "applications"
    apps_dir.mkdir(parents=True, exist_ok=True)
    desktop_file = apps_dir / "monkeyhub-agent.desktop"
    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=MonkeyHub Agent\n"
        f'Exec="{py_exe}" "{script}" --uri %u\n'
        "Terminal=true\n"
        "NoDisplay=true\n"
        f"MimeType=x-scheme-handler/{PROTOCOL_SCHEME};\n"
    )
    desktop_file.write_text(content, encoding="utf-8")
    subprocess.run(
        ["xdg-mime", "default", desktop_file.name, f"x-scheme-handler/{PROTOCOL_SCHEME}"],
        check=False,
    )
    return f"已注册 {PROTOCOL_SCHEME}:// 协议 -> {desktop_file}"


def _uninstall_linux() -> str:
    desktop_file = Path.home() / ".local" / "share" / "applications" / "monkeyhub-agent.desktop"
    if desktop_file.exists():
        desktop_file.unlink()
        return f"已卸载 {PROTOCOL_SCHEME}:// 协议并移除 {desktop_file}"
    return f"未发现已注册的 {desktop_file}"
