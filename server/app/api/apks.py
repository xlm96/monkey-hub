import hashlib
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..db.models import ApkPackage
from ..db.session import get_db
from ..services.apk_parser import parse_apk_metadata
from ..services.auth import get_current_user_payload

router = APIRouter(prefix="/api/apks", tags=["apks"])


def _serialize_apk(apk: ApkPackage) -> dict:
    return {
        "id": apk.id,
        "filename": apk.filename,
        "md5": apk.md5,
        "size_bytes": apk.size_bytes,
        "package_name": apk.package_name,
        "version_name": apk.version_name,
        "version_code": apk.version_code,
        "uploaded_by": apk.uploaded_by,
        "created_at": apk.created_at,
    }


@router.get("")
async def list_apks(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    res = await db.execute(select(ApkPackage).order_by(ApkPackage.created_at.desc()))
    return [_serialize_apk(a) for a in res.scalars().all()]


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_apk(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(get_current_user_payload),
):
    raw_name = Path(file.filename or "app.apk").name
    if not raw_name.lower().endswith(".apk"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="仅支持上传 .apk 文件",
        )

    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="上传的 APK 文件为空",
        )

    md5_hex = hashlib.md5(content).hexdigest()
    existing_res = await db.execute(select(ApkPackage).where(ApkPackage.md5 == md5_hex))
    existing = existing_res.scalar_one_or_none()
    if existing:
        dest = settings.storage_path() / existing.file_path
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
        data = _serialize_apk(existing)
        data["deduplicated"] = True
        return data

    meta = parse_apk_metadata(content)
    apks_dir = settings.storage_path() / "apks"
    apks_dir.mkdir(parents=True, exist_ok=True)
    rel_path = f"apks/{md5_hex}.apk"
    (settings.storage_path() / rel_path).write_bytes(content)

    apk = ApkPackage(
        id=f"apk-{uuid.uuid4().hex[:12]}",
        filename=raw_name,
        md5=md5_hex,
        size_bytes=len(content),
        package_name=meta.get("package_name") or "",
        version_name=meta.get("version_name") or "",
        version_code=meta.get("version_code"),
        file_path=rel_path,
        uploaded_by=user.get("sub", "admin"),
    )
    db.add(apk)
    await db.commit()
    await db.refresh(apk)
    data = _serialize_apk(apk)
    data["deduplicated"] = False
    return data


@router.delete("/{apk_id}")
async def delete_apk(
    apk_id: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    apk = await db.get(ApkPackage, apk_id)
    if not apk:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="APK 不存在")
    file_path = settings.storage_path() / apk.file_path
    if file_path.is_file():
        file_path.unlink(missing_ok=True)
    await db.delete(apk)
    await db.commit()
    return {"deleted": True, "id": apk_id}
