import hmac
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..db.models import ApkPackage, TaskDeviceRun
from ..db.session import get_db
from ..services.auth import decode_access_token, get_current_user_payload

router = APIRouter(prefix="/api/files", tags=["files"])


def verify_agent_header(x_agent_token: Optional[str] = Header(default=None)) -> None:
    if not x_agent_token or not hmac.compare_digest(x_agent_token, settings.agent_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid agent token",
        )


def _safe_filename(name: str) -> str:
    return Path(name).name


@router.post("/runs/{run_id}/upload")
async def upload_run_artifact(
    run_id: str,
    file_type: Literal["monkey_log", "logcat_log", "screenshot"] = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(verify_agent_header),
):
    run = await db.get(TaskDeviceRun, run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")

    run_dir = settings.storage_path() / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    if file_type == "monkey_log":
        target_name = "monkey.log"
    elif file_type == "logcat_log":
        target_name = "logcat.log"
    else:
        target_name = _safe_filename(file.filename or "screenshot.png")

    dest = run_dir / target_name
    content = await file.read()
    dest.write_bytes(content)

    rel_path = f"runs/{run_id}/{target_name}"
    if file_type == "monkey_log":
        run.monkey_log_path = rel_path
    elif file_type == "logcat_log":
        run.logcat_log_path = rel_path
    await db.commit()

    return {"uploaded": True, "path": rel_path, "size": len(content)}


@router.get("/runs/{run_id}/logs/{kind}")
async def download_run_log(
    run_id: str,
    kind: Literal["monkey", "logcat"],
    token: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    # Support either Bearer header or ?token= query param so direct browser links work
    jwt_token = token
    if not jwt_token and authorization and authorization.lower().startswith("bearer "):
        jwt_token = authorization.split(" ", 1)[1].strip()
    if not jwt_token or not decode_access_token(jwt_token):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未授权访问")

    run = await db.get(TaskDeviceRun, run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")

    rel = run.monkey_log_path if kind == "monkey" else run.logcat_log_path
    if not rel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="日志文件尚未上传")

    file_path = settings.storage_path() / rel
    if not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="日志文件不存在")

    return FileResponse(
        path=file_path,
        media_type="text/plain; charset=utf-8",
        filename=f"{run.device_serial}_{kind}.log",
    )


@router.get("/runs/{run_id}/screenshots/{filename}")
async def get_run_screenshot(
    run_id: str,
    filename: str,
    token: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
):
    jwt_token = token
    if not jwt_token and authorization and authorization.lower().startswith("bearer "):
        jwt_token = authorization.split(" ", 1)[1].strip()
    if not jwt_token or not decode_access_token(jwt_token):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未授权访问")

    safe_name = _safe_filename(filename)
    file_path = settings.storage_path() / "runs" / run_id / safe_name
    if not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="截图不存在")

    return FileResponse(path=file_path, media_type="image/png")


@router.get("/apks/{apk_id}/download")
async def download_apk_file(
    apk_id: str,
    x_agent_token: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    is_agent = bool(
        x_agent_token and hmac.compare_digest(x_agent_token, settings.agent_token)
    )
    if not is_agent:
        jwt_token = token
        if not jwt_token and authorization and authorization.lower().startswith("bearer "):
            jwt_token = authorization.split(" ", 1)[1].strip()
        if not jwt_token or not decode_access_token(jwt_token):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未授权访问")

    apk = await db.get(ApkPackage, apk_id)
    if not apk:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="APK 不存在")
    file_path = settings.storage_path() / apk.file_path
    if not file_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="APK 文件不存在")

    return FileResponse(
        path=file_path,
        media_type="application/vnd.android.package-archive",
        filename=apk.filename,
    )


@router.get("/engines/fastbot/bundle")
async def download_fastbot_bundle(
    x_agent_token: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
):
    is_agent = bool(
        x_agent_token and hmac.compare_digest(x_agent_token, settings.agent_token)
    )
    if not is_agent:
        jwt_token = token
        if not jwt_token and authorization and authorization.lower().startswith("bearer "):
            jwt_token = authorization.split(" ", 1)[1].strip()
        if not jwt_token or not decode_access_token(jwt_token):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未授权访问")

    bundle_path = settings.storage_path() / "engines" / "fastbot" / "bundle.zip"
    if not bundle_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fastbot 依赖包尚未上传")

    return FileResponse(
        path=bundle_path,
        media_type="application/zip",
        filename="fastbot-bundle.zip",
    )


@router.get("/engines/scrcpy/server")
async def download_scrcpy_server(
    x_agent_token: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
):
    is_agent = bool(
        x_agent_token and hmac.compare_digest(x_agent_token, settings.agent_token)
    )
    if not is_agent:
        jwt_token = token
        if not jwt_token and authorization and authorization.lower().startswith("bearer "):
            jwt_token = authorization.split(" ", 1)[1].strip()
        if not jwt_token or not decode_access_token(jwt_token):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未授权访问")

    hosted_path = settings.storage_path() / "engines" / "scrcpy" / "scrcpy-server"
    fallback_path = Path(__file__).resolve().parents[3] / "agent" / "assets" / "scrcpy" / "scrcpy-server"
    target = hosted_path if hosted_path.is_file() else fallback_path
    if not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="scrcpy-server 尚未配置")

    return FileResponse(
        path=target,
        media_type="application/java-archive",
        filename="scrcpy-server",
    )
