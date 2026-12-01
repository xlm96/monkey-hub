from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import Agent, Device
from ..db.session import get_db
from ..services.auth import get_current_user_payload
from ..ws.manager import ws_manager

router = APIRouter(prefix="/api/devices", tags=["devices"])


class UpdateTagsRequest(BaseModel):
    tags: list[str]


@router.get("")
async def list_devices(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    res = await db.execute(
        select(Device, Agent.name.label("agent_name"), Agent.status.label("agent_status"))
        .join(Agent, Device.agent_id == Agent.id, isouter=True)
        .order_by(Device.status.asc(), Device.serial.asc())
    )
    items = []
    for dev, agent_name, agent_status in res.all():
        items.append(
            {
                "serial": dev.serial,
                "agent_id": dev.agent_id,
                "agent_name": agent_name or dev.agent_id,
                "agent_status": agent_status or "OFFLINE",
                "brand": dev.brand,
                "model": dev.model,
                "android_version": dev.android_version,
                "api_level": dev.api_level,
                "resolution": dev.resolution,
                "status": dev.status,
                "tags": dev.tags_json or [],
                "last_seen_at": dev.last_seen_at,
            }
        )
    return items


@router.patch("/{serial}/tags")
async def update_device_tags(
    serial: str,
    body: UpdateTagsRequest,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    dev = await db.get(Device, serial)
    if not dev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="设备不存在")
    cleaned = [t.strip() for t in body.tags if t.strip()]
    dev.tags_json = cleaned
    await db.commit()
    return {"serial": dev.serial, "tags": cleaned}


@router.get("/{serial}/packages")
async def list_device_packages(
    serial: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    dev = await db.get(Device, serial)
    if not dev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="设备不存在")
    try:
        packages = await ws_manager.request_packages(dev.agent_id, serial)
    except TimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="查询设备应用列表超时",
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    return {"serial": serial, "packages": packages}
