import asyncio
import logging
import os
import re
import shutil
from pathlib import Path
from typing import Awaitable, Callable, Optional

from shared.protocol.messages import DeviceInfo

logger = logging.getLogger("monkeyhub.agent.adb")


class AdbClient:
    def __init__(self, adb_path: Optional[str] = None):
        self.adb_path = (
            adb_path
            or os.environ.get("ADB_PATH")
            or shutil.which("adb")
            or "adb"
        )

    async def run_cmd(
        self,
        *args: str,
        serial: Optional[str] = None,
        timeout: float = 15.0,
    ) -> tuple[int, str, str]:
        cmd = [self.adb_path]
        if serial:
            cmd.extend(["-s", serial])
        cmd.extend(args)
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return -1, "", "Command timed out"
        return (
            proc.returncode or 0,
            out_b.decode("utf-8", errors="replace"),
            err_b.decode("utf-8", errors="replace"),
        )

    async def start_server(self) -> None:
        await self.run_cmd("start-server", timeout=15.0)

    async def spawn_shell_stream(
        self,
        serial: str,
        shell_args: list[str],
    ) -> asyncio.subprocess.Process:
        cmd = [self.adb_path, "-s", serial, "shell", *shell_args]
        return await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )

    async def spawn_logcat(self, serial: str) -> asyncio.subprocess.Process:
        cmd = [self.adb_path, "-s", serial, "logcat", "-v", "threadtime"]
        return await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )

    async def _get_device_details(self, serial: str, adb_state: str) -> DeviceInfo:
        if adb_state != "device":
            return DeviceInfo(serial=serial, adb_state=adb_state)

        brand_t = self.run_cmd("shell", "getprop", "ro.product.brand", serial=serial, timeout=5.0)
        model_t = self.run_cmd("shell", "getprop", "ro.product.model", serial=serial, timeout=5.0)
        ver_t = self.run_cmd("shell", "getprop", "ro.build.version.release", serial=serial, timeout=5.0)
        sdk_t = self.run_cmd("shell", "getprop", "ro.build.version.sdk", serial=serial, timeout=5.0)
        wm_t = self.run_cmd("shell", "wm", "size", serial=serial, timeout=5.0)

        results = await asyncio.gather(
            brand_t, model_t, ver_t, sdk_t, wm_t, return_exceptions=True
        )

        def _val(idx: int) -> str:
            r = results[idx]
            if isinstance(r, Exception) or r[0] != 0:
                return ""
            return r[1].strip()

        api_level: Optional[int] = None
        sdk_str = _val(3)
        if sdk_str.isdigit():
            api_level = int(sdk_str)

        resolution = ""
        wm_out = _val(4)
        m = re.search(r"(\d+x\d+)", wm_out)
        if m:
            resolution = m.group(1)

        return DeviceInfo(
            serial=serial,
            brand=_val(0),
            model=_val(1),
            android_version=_val(2),
            api_level=api_level,
            resolution=resolution,
            adb_state="device",
        )

    async def list_devices(self) -> list[DeviceInfo]:
        rc, out, err = await self.run_cmd("devices", timeout=10.0)
        if rc != 0:
            logger.warning("adb devices failed: %s", err)
            return []

        raw_entries: list[tuple[str, str]] = []
        for line in out.splitlines():
            line = line.strip()
            if not line or line.startswith("List of devices"):
                continue
            parts = line.split()
            if len(parts) >= 2:
                raw_entries.append((parts[0], parts[1]))

        if not raw_entries:
            return []

        infos = await asyncio.gather(
            *(self._get_device_details(serial, state) for serial, state in raw_entries)
        )
        return list(infos)

    async def list_third_party_packages(self, serial: str) -> list[str]:
        rc, out, err = await self.run_cmd(
            "shell", "pm", "list", "packages", "-3", serial=serial, timeout=15.0
        )
        if rc != 0:
            raise RuntimeError(err.strip() or "Failed to list packages")
        pkgs: list[str] = []
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("package:"):
                pkgs.append(line.removeprefix("package:").strip())
        return sorted(set(pkgs))

    async def install_apk(self, serial: str, apk_path: Path) -> None:
        rc, out, err = await self.run_cmd(
            "install", "-r", "-g", str(apk_path), serial=serial, timeout=120.0
        )
        combined = f"{out}\n{err}"
        if rc != 0 and ("Unknown option" in combined or "unknown option" in combined or "-g" in combined):
            rc, out, err = await self.run_cmd(
                "install", "-r", str(apk_path), serial=serial, timeout=120.0
            )
            combined = f"{out}\n{err}"
        if rc != 0 or "Success" not in combined:
            raise RuntimeError(f"APK 安装失败: {combined.strip() or f'exit={rc}'}")

    async def get_meminfo(self, serial: str, package_name: str) -> str:
        if not package_name:
            return ""
        rc, out, _ = await self.run_cmd(
            "shell", "dumpsys", "meminfo", package_name, serial=serial, timeout=8.0
        )
        return out if rc == 0 else ""

    async def get_top_snapshot(self, serial: str) -> str:
        rc, out, _ = await self.run_cmd(
            "shell", "top", "-b", "-n", "1", serial=serial, timeout=8.0
        )
        if rc == 0 and out.strip():
            return out
        rc2, out2, _ = await self.run_cmd(
            "shell", "top", "-n", "1", serial=serial, timeout=8.0
        )
        return out2 if rc2 == 0 else ""

    async def get_battery_info(self, serial: str) -> str:
        rc, out, _ = await self.run_cmd(
            "shell", "dumpsys", "battery", serial=serial, timeout=6.0
        )
        return out if rc == 0 else ""

    async def get_package_pid(self, serial: str, package_name: str) -> Optional[int]:
        if not package_name:
            return None
        rc, out, _ = await self.run_cmd(
            "shell", "pidof", package_name, serial=serial, timeout=5.0
        )
        if rc == 0 and out.strip():
            for tok in out.strip().split():
                if tok.isdigit():
                    return int(tok)
        rc2, out2, _ = await self.run_cmd("shell", "ps", "-A", serial=serial, timeout=6.0)
        if rc2 != 0:
            rc2, out2, _ = await self.run_cmd("shell", "ps", serial=serial, timeout=6.0)
        if rc2 == 0 and out2:
            for line in out2.splitlines():
                cols = line.split()
                if cols and cols[-1] == package_name and len(cols) >= 2 and cols[1].isdigit():
                    return int(cols[1])
        return None

    async def clear_logcat(self, serial: str) -> None:
        await self.run_cmd("logcat", "-c", serial=serial, timeout=5.0)

    async def keep_screen_awake(self, serial: str) -> None:
        await self.run_cmd("shell", "svc", "power", "stayon", "usb", serial=serial, timeout=5.0)

    async def capture_screenshot(self, serial: str, output_path: Path) -> bool:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [self.adb_path, "-s", serial, "exec-out", "screencap", "-p"]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            out_b, _ = await asyncio.wait_for(proc.communicate(), timeout=10.0)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return False
        if proc.returncode == 0 and len(out_b) > 100:
            output_path.write_bytes(out_b)
            return True
        return False

    async def find_monkey_pids(self, serial: str) -> list[int]:
        rc, out, _ = await self.run_cmd("shell", "ps", "-A", serial=serial, timeout=8.0)
        if rc != 0 or ("com.android.commands.monkey" not in out and "fastbot" not in out):
            rc2, out2, _ = await self.run_cmd("shell", "ps", serial=serial, timeout=8.0)
            if rc2 == 0 and out2:
                out = out + "\n" + out2

        # Also check ps -A -o PID,ARGS on newer Android (toybox) so app_process cmdline is visible
        rc3, out3, _ = await self.run_cmd(
            "shell", "ps", "-A", "-o", "PID,ARGS", serial=serial, timeout=8.0
        )
        if rc3 == 0 and out3:
            out = out + "\n" + out3

        pids: list[int] = []
        for line in out.splitlines():
            if "com.android.commands.monkey" not in line and "fastbot-thirdpart.jar" not in line:
                continue
            cols = line.split()
            # When using -o PID,ARGS the first column is PID; standard ps has USER PID PPID ...
            if len(cols) >= 2 and cols[0].isdigit() and not cols[1].isdigit():
                pids.append(int(cols[0]))
            elif len(cols) >= 2 and cols[1].isdigit():
                pids.append(int(cols[1]))
            else:
                for col in cols:
                    if col.isdigit():
                        pids.append(int(col))
                        break
        return sorted(set(pids))

    async def push_file(
        self, serial: str, local_path: Path, remote_path: str, timeout: float = 60.0
    ) -> None:
        rc, out, err = await self.run_cmd(
            "push", str(local_path), remote_path, serial=serial, timeout=timeout
        )
        if rc != 0:
            raise RuntimeError(f"adb push 失败 ({local_path.name} -> {remote_path}): {(err or out).strip()}")

    async def pull_path(
        self, serial: str, remote_path: str, local_path: Path, timeout: float = 60.0
    ) -> bool:
        local_path.parent.mkdir(parents=True, exist_ok=True)
        rc, _, _ = await self.run_cmd(
            "pull", remote_path, str(local_path), serial=serial, timeout=timeout
        )
        return rc == 0

    async def remove_remote_path(self, serial: str, remote_path: str) -> None:
        await self.run_cmd("shell", "rm", "-rf", remote_path, serial=serial, timeout=8.0)

    async def mkdir_remote(self, serial: str, remote_path: str) -> None:
        await self.run_cmd("shell", "mkdir", "-p", remote_path, serial=serial, timeout=8.0)

    async def forward_localabstract(
        self, serial: str, local_port: int, remote_name: str
    ) -> None:
        rc, out, err = await self.run_cmd(
            "forward",
            f"tcp:{local_port}",
            f"localabstract:{remote_name}",
            serial=serial,
            timeout=10.0,
        )
        if rc != 0:
            raise RuntimeError(
                f"adb forward 失败 ({local_port} -> {remote_name}): {(err or out).strip()}"
            )

    async def remove_forward(self, serial: str, local_port: int) -> None:
        await self.run_cmd(
            "forward", "--remove", f"tcp:{local_port}", serial=serial, timeout=5.0
        )

    async def capture_screenshot_bytes(
        self, serial: str, timeout: float = 5.0
    ) -> Optional[bytes]:
        cmd = [self.adb_path, "-s", serial, "exec-out", "screencap", "-p"]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            out_b, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return None
        if proc.returncode == 0 and len(out_b) > 100:
            return out_b
        return None

    async def get_device_abi(self, serial: str) -> str:
        rc, out, _ = await self.run_cmd(
            "shell", "getprop", "ro.product.cpu.abi", serial=serial, timeout=5.0
        )
        abi = out.strip() if rc == 0 else ""
        return abi or "arm64-v8a"

    async def kill_monkey(self, serial: str) -> list[int]:
        pids = await self.find_monkey_pids(serial)
        if not pids:
            return []
        for pid in pids:
            await self.run_cmd("shell", "kill", "-9", str(pid), serial=serial, timeout=5.0)
        await asyncio.sleep(0.3)
        remaining = await self.find_monkey_pids(serial)
        for pid in remaining:
            await self.run_cmd("shell", "kill", "-9", str(pid), serial=serial, timeout=5.0)
        return pids

    async def watch_devices(
        self,
        on_change: Callable[[list[DeviceInfo]], Awaitable[None]],
        stop_event: asyncio.Event,
    ) -> None:
        await self.start_server()
        last_signature: Optional[list[tuple[str, str]]] = None

        async def _sync_if_changed() -> None:
            nonlocal last_signature
            devices = await self.list_devices()
            sig = sorted((d.serial, d.adb_state) for d in devices)
            if sig != last_signature:
                last_signature = sig
                await on_change(devices)

        await _sync_if_changed()

        while not stop_event.is_set():
            try:
                reader, writer = await asyncio.open_connection("127.0.0.1", 5037)
                try:
                    req = b"host:track-devices"
                    header = f"{len(req):04x}".encode("ascii")
                    writer.write(header + req)
                    await writer.drain()
                    status_bytes = await asyncio.wait_for(reader.readexactly(4), timeout=5.0)
                    if status_bytes != b"OKAY":
                        raise RuntimeError(f"track-devices rejected: {status_bytes!r}")

                    while not stop_event.is_set():
                        len_hex = await reader.readexactly(4)
                        msg_len = int(len_hex.decode("ascii"), 16)
                        if msg_len > 0:
                            await reader.readexactly(msg_len)
                        await _sync_if_changed()
                finally:
                    writer.close()
                    try:
                        await writer.wait_closed()
                    except Exception:
                        pass
            except Exception as exc:
                logger.debug("track-devices fallback to polling (%s)", exc)
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=2.0)
                except asyncio.TimeoutError:
                    pass
                await _sync_if_changed()
