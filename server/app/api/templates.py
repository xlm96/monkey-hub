import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.protocol.config_schema import MonkeyConfig, format_engine_command_preview
from shared.protocol.enums import EngineType

from ..db.models import ParamTemplate
from ..db.session import get_db
from ..services.auth import get_current_user_payload

router = APIRouter(prefix="/api/templates", tags=["templates"])


class TemplateUpsertRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    description: str = ""
    engine_type: EngineType = EngineType.ADB_MONKEY
    config: MonkeyConfig


class PreviewCommandRequest(BaseModel):
    engine_type: EngineType = EngineType.ADB_MONKEY
    config: MonkeyConfig
    serial: str = "<serial>"
    seed_override: Optional[int] = None


@router.get("")
async def list_templates(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    res = await db.execute(select(ParamTemplate).order_by(ParamTemplate.updated_at.desc()))
    items = []
    for t in res.scalars().all():
        items.append(
            {
                "id": t.id,
                "name": t.name,
                "description": t.description,
                "engine_type": t.engine_type,
                "config": t.config_json,
                "created_at": t.created_at,
                "updated_at": t.updated_at,
            }
        )
    return items


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_template(
    body: TemplateUpsertRequest,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    existing = await db.execute(
        select(ParamTemplate).where(ParamTemplate.name == body.name.strip())
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="模板名称已存在",
        )
    tpl = ParamTemplate(
        id=f"tpl-{uuid.uuid4().hex[:10]}",
        name=body.name.strip(),
        description=body.description.strip(),
        engine_type=body.engine_type.value,
        config_json=body.config.model_dump(mode="json"),
    )
    db.add(tpl)
    await db.commit()
    await db.refresh(tpl)
    return {
        "id": tpl.id,
        "name": tpl.name,
        "description": tpl.description,
        "engine_type": tpl.engine_type,
        "config": tpl.config_json,
        "created_at": tpl.created_at,
        "updated_at": tpl.updated_at,
    }


@router.put("/{template_id}")
async def update_template(
    template_id: str,
    body: TemplateUpsertRequest,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    tpl = await db.get(ParamTemplate, template_id)
    if not tpl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模板不存在")

    dup = await db.execute(
        select(ParamTemplate).where(
            ParamTemplate.name == body.name.strip(),
            ParamTemplate.id != template_id,
        )
    )
    if dup.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="模板名称已存在",
        )

    tpl.name = body.name.strip()
    tpl.description = body.description.strip()
    tpl.engine_type = body.engine_type.value
    tpl.config_json = body.config.model_dump(mode="json")
    await db.commit()
    await db.refresh(tpl)
    return {
        "id": tpl.id,
        "name": tpl.name,
        "description": tpl.description,
        "engine_type": tpl.engine_type,
        "config": tpl.config_json,
        "created_at": tpl.created_at,
        "updated_at": tpl.updated_at,
    }


@router.delete("/{template_id}")
async def delete_template(
    template_id: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    tpl = await db.get(ParamTemplate, template_id)
    if not tpl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模板不存在")
    await db.delete(tpl)
    await db.commit()
    return {"deleted": True, "id": template_id}


@router.post("/preview-command")
async def preview_command(
    body: PreviewCommandRequest,
    _: dict = Depends(get_current_user_payload),
):
    return {
        "command": format_engine_command_preview(
            body.engine_type,
            body.config,
            serial=body.serial,
            seed_override=body.seed_override,
        )
    }
