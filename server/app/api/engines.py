import hashlib
import io
import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from ..config import settings
from ..services.auth import get_current_user_payload

router = APIRouter(prefix="/api/engines", tags=["engines"])

REQUIRED_FASTBOT_JARS = ("monkeyq.jar", "framework.jar", "fastbot-thirdpart.jar")


def _bundle_dir() -> Path:
    return settings.storage_path() / "engines" / "fastbot"


def _local_fallback_dir() -> Path:
    repo_root = Path(__file__).resolve().parents[3]
    return repo_root / "agent" / "assets" / "fastbot"


def _has_local_fallback() -> bool:
    d = _local_fallback_dir()
    return d.is_dir() and all((d / jar).is_file() for jar in REQUIRED_FASTBOT_JARS)


def get_fastbot_bundle_status() -> dict[str, Any]:
    bdir = _bundle_dir()
    bundle_zip = bdir / "bundle.zip"
    meta_file = bdir / "meta.json"
    local_ok = _has_local_fallback()

    if bundle_zip.is_file() and meta_file.is_file():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            return {
                "ready": True,
                "source": "uploaded",
                "md5": meta.get("md5", ""),
                "size_bytes": meta.get("size_bytes", bundle_zip.stat().st_size),
                "jars_found": meta.get("jars_found", list(REQUIRED_FASTBOT_JARS)),
                "missing_jars": [],
                "abis": meta.get("abis", []),
                "uploaded_at": meta.get("uploaded_at"),
                "uploaded_by": meta.get("uploaded_by"),
                "local_fallback_available": local_ok,
            }
        except Exception:
            pass

    return {
        "ready": local_ok,
        "source": "local_fallback" if local_ok else "none",
        "md5": None,
        "size_bytes": 0,
        "jars_found": list(REQUIRED_FASTBOT_JARS) if local_ok else [],
        "missing_jars": [] if local_ok else list(REQUIRED_FASTBOT_JARS),
        "abis": [],
        "uploaded_at": None,
        "uploaded_by": None,
        "local_fallback_available": local_ok,
    }


@router.get("/fastbot/status")
async def api_fastbot_status(_: dict = Depends(get_current_user_payload)):
    return get_fastbot_bundle_status()


@router.post("/fastbot/upload", status_code=status.HTTP_201_CREATED)
async def api_upload_fastbot_bundle(
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user_payload),
):
    raw_name = Path(file.filename or "fastbot.zip").name
    if not raw_name.lower().endswith(".zip"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请上传包含 Fastbot 依赖的 .zip 压缩包",
        )
    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="上传的压缩包为空",
        )

    jars: dict[str, tuple[int, bytes]] = {}
    compat_jar: tuple[int, bytes] | None = None
    so_entries: dict[str, bytes] = {}
    abis: set[str] = set()

    try:
        with zipfile.ZipFile(io.BytesIO(content), "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                norm = info.filename.replace("\\", "/")
                parts = [p for p in norm.split("/") if p and p != "."]
                if not parts:
                    continue
                fname = parts[-1]
                depth = len(parts)
                if fname in REQUIRED_FASTBOT_JARS:
                    prev = jars.get(fname)
                    if prev is None or depth < prev[0]:
                        jars[fname] = (depth, zf.read(info.filename))
                elif fname == "fastbot-compat.jar":
                    if compat_jar is None or depth < compat_jar[0]:
                        compat_jar = (depth, zf.read(info.filename))
                elif fname.endswith(".so"):
                    # Preserve libs/<abi>/<name>.so if present
                    abi_name = ""
                    if "libs" in parts:
                        lib_idx = parts.index("libs")
                        if lib_idx + 2 < len(parts):
                            abi_name = parts[lib_idx + 1]
                    elif len(parts) >= 2 and parts[-2] in (
                        "arm64-v8a",
                        "armeabi-v7a",
                        "x86_64",
                        "x86",
                    ):
                        abi_name = parts[-2]

                    if abi_name:
                        abis.add(abi_name)
                        arc_path = f"libs/{abi_name}/{fname}"
                    else:
                        arc_path = f"libs/{fname}"
                    so_entries[arc_path] = zf.read(info.filename)
    except zipfile.BadZipFile as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"无效的 ZIP 文件: {exc}",
        ) from exc

    missing = [j for j in REQUIRED_FASTBOT_JARS if j not in jars]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"压缩包缺少必要 Fastbot JAR 文件: {', '.join(missing)}",
        )

    out_buf = io.BytesIO()
    with zipfile.ZipFile(out_buf, "w", compression=zipfile.ZIP_DEFLATED) as out_zf:
        for jar_name in REQUIRED_FASTBOT_JARS:
            out_zf.writestr(jar_name, jars[jar_name][1])
        if compat_jar is not None:
            out_zf.writestr("fastbot-compat.jar", compat_jar[1])
        else:
            local_compat = _local_fallback_dir() / "fastbot-compat.jar"
            if local_compat.is_file():
                out_zf.writestr("fastbot-compat.jar", local_compat.read_bytes())
        for arc_path, data in sorted(so_entries.items()):
            out_zf.writestr(arc_path, data)

    bundle_bytes = out_buf.getvalue()
    md5_hex = hashlib.md5(bundle_bytes).hexdigest()

    bdir = _bundle_dir()
    bdir.mkdir(parents=True, exist_ok=True)
    (bdir / "bundle.zip").write_bytes(bundle_bytes)

    meta = {
        "md5": md5_hex,
        "size_bytes": len(bundle_bytes),
        "jars_found": list(REQUIRED_FASTBOT_JARS),
        "abis": sorted(abis),
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
        "uploaded_by": user.get("sub", "admin"),
    }
    (bdir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return get_fastbot_bundle_status()


@router.delete("/fastbot")
async def api_delete_fastbot_bundle(_: dict = Depends(get_current_user_payload)):
    bdir = _bundle_dir()
    for fname in ("bundle.zip", "meta.json"):
        p = bdir / fname
        if p.is_file():
            p.unlink(missing_ok=True)
    return get_fastbot_bundle_status()


def _scrcpy_dir() -> Path:
    return settings.storage_path() / "engines" / "scrcpy"


def _local_scrcpy_dir() -> Path:
    repo_root = Path(__file__).resolve().parents[3]
    return repo_root / "agent" / "assets" / "scrcpy"


def _local_scrcpy_info() -> tuple[bool, Optional[str], Optional[str], int]:
    d = _local_scrcpy_dir()
    server_file = d / "scrcpy-server"
    if not server_file.is_file():
        return False, None, None, 0
    ver_file = d / "VERSION"
    ver = ver_file.read_text(encoding="utf-8").strip() if ver_file.is_file() else "3.1"
    data = server_file.read_bytes()
    return True, ver or "3.1", hashlib.md5(data).hexdigest(), len(data)


def _detect_scrcpy_version(data: bytes, filename: str) -> str:
    m = re.search(r"v?(\d+\.\d+(?:\.\d+)?)", filename or "")
    if m:
        return m.group(1)
    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            if "classes.dex" in zf.namelist():
                dex = zf.read("classes.dex")
                # Search short ascii version strings near Scrcpy server references
                matches = re.findall(rb"\b([2-9]\.\d+(?:\.\d+)?)\b", dex)
                if matches:
                    for raw in matches:
                        s = raw.decode("ascii", errors="ignore")
                        if s.count(".") >= 1:
                            return s
    except Exception:
        pass
    return "3.1"


def get_scrcpy_server_status() -> dict[str, Any]:
    sdir = _scrcpy_dir()
    server_file = sdir / "scrcpy-server"
    meta_file = sdir / "meta.json"
    local_ok, local_ver, local_md5, local_size = _local_scrcpy_info()

    if server_file.is_file() and meta_file.is_file():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            return {
                "ready": True,
                "source": "uploaded",
                "version": meta.get("version") or local_ver or "3.1",
                "md5": meta.get("md5", ""),
                "size_bytes": meta.get("size_bytes", server_file.stat().st_size),
                "uploaded_at": meta.get("uploaded_at"),
                "uploaded_by": meta.get("uploaded_by"),
                "local_fallback_available": local_ok,
            }
        except Exception:
            pass

    return {
        "ready": local_ok,
        "source": "local_fallback" if local_ok else "none",
        "version": local_ver,
        "md5": local_md5,
        "size_bytes": local_size,
        "uploaded_at": None,
        "uploaded_by": None,
        "local_fallback_available": local_ok,
    }


@router.get("/scrcpy/status")
async def api_scrcpy_status(_: dict = Depends(get_current_user_payload)):
    return get_scrcpy_server_status()


@router.post("/scrcpy/upload", status_code=status.HTTP_201_CREATED)
async def api_upload_scrcpy_server(
    file: UploadFile = File(...),
    version: Optional[str] = Form(default=None),
    user: dict = Depends(get_current_user_payload),
):
    raw_name = Path(file.filename or "scrcpy-server").name
    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="上传文件为空")

    server_bytes: Optional[bytes] = None
    source_name = raw_name

    try:
        with zipfile.ZipFile(io.BytesIO(content), "r") as zf:
            names = zf.namelist()
            if "classes.dex" in names:
                server_bytes = content
            else:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    fname = Path(info.filename.replace("\\", "/")).name
                    if fname.startswith("scrcpy-server"):
                        candidate = zf.read(info.filename)
                        with zipfile.ZipFile(io.BytesIO(candidate), "r") as inner_zf:
                            if "classes.dex" in inner_zf.namelist():
                                server_bytes = candidate
                                source_name = fname
                                break
    except zipfile.BadZipFile as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"无效的 scrcpy-server JAR / ZIP 文件: {exc}",
        ) from exc

    if not server_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="压缩包内未找到包含 classes.dex 的 scrcpy-server 文件",
        )

    detected_ver = (version or "").strip() or _detect_scrcpy_version(server_bytes, source_name)
    md5_hex = hashlib.md5(server_bytes).hexdigest()

    sdir = _scrcpy_dir()
    sdir.mkdir(parents=True, exist_ok=True)
    (sdir / "scrcpy-server").write_bytes(server_bytes)
    meta = {
        "md5": md5_hex,
        "size_bytes": len(server_bytes),
        "version": detected_ver,
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
        "uploaded_by": user.get("sub", "admin"),
    }
    (sdir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return get_scrcpy_server_status()


@router.delete("/scrcpy")
async def api_delete_scrcpy_server(_: dict = Depends(get_current_user_payload)):
    sdir = _scrcpy_dir()
    for fname in ("scrcpy-server", "meta.json"):
        p = sdir / fname
        if p.is_file():
            p.unlink(missing_ok=True)
    return get_scrcpy_server_status()
