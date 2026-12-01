from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import AlertConfig, AlertLog
from ..db.session import get_db
from ..services.auth import get_current_user_payload
from ..services.notifier import alert_service

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


class AlertConfigUpdateRequest(BaseModel):
    enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = Field(default=465, ge=1, le=65535)
    use_ssl: bool = True
    use_starttls: bool = False
    smtp_username: str = ""
    smtp_password: Optional[str] = None
    from_email: str = ""
    from_name: str = "MonkeyHub 压测告警"
    default_recipients: list[str] = Field(default_factory=list)
    notify_on_task_complete: bool = True
    notify_only_on_issue: bool = False
    notify_on_first_crash: bool = True
    notify_on_device_offline: bool = True
    notify_on_high_temp: bool = True
    temp_threshold_c: float = Field(default=45.0, ge=30.0, le=85.0)


class TestEmailRequest(BaseModel):
    recipients: Optional[list[str]] = None


def _serialize_config(cfg: AlertConfig) -> dict[str, Any]:
    return {
        "id": cfg.id,
        "enabled": cfg.enabled,
        "smtp_host": cfg.smtp_host,
        "smtp_port": cfg.smtp_port,
        "use_ssl": cfg.use_ssl,
        "use_starttls": cfg.use_starttls,
        "smtp_username": cfg.smtp_username,
        "has_password": bool(cfg.smtp_password),
        "from_email": cfg.from_email,
        "from_name": cfg.from_name,
        "default_recipients": cfg.default_recipients_json or [],
        "notify_on_task_complete": cfg.notify_on_task_complete,
        "notify_only_on_issue": cfg.notify_only_on_issue,
        "notify_on_first_crash": cfg.notify_on_first_crash,
        "notify_on_device_offline": cfg.notify_on_device_offline,
        "notify_on_high_temp": cfg.notify_on_high_temp,
        "temp_threshold_c": cfg.temp_threshold_c,
        "updated_at": cfg.updated_at,
    }


async def _get_or_create_config(db: AsyncSession) -> AlertConfig:
    cfg = await db.get(AlertConfig, "default")
    if cfg is None:
        cfg = AlertConfig(id="default")
        db.add(cfg)
        await db.commit()
        await db.refresh(cfg)
    return cfg


@router.get("/config")
async def get_alert_config(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    cfg = await _get_or_create_config(db)
    return _serialize_config(cfg)


@router.put("/config")
async def update_alert_config(
    body: AlertConfigUpdateRequest,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    cfg = await _get_or_create_config(db)
    cfg.enabled = body.enabled
    cfg.smtp_host = body.smtp_host.strip()
    cfg.smtp_port = body.smtp_port
    cfg.use_ssl = body.use_ssl
    cfg.use_starttls = body.use_starttls
    cfg.smtp_username = body.smtp_username.strip()
    if body.smtp_password is not None and body.smtp_password != "":
        cfg.smtp_password = body.smtp_password
    cfg.from_email = body.from_email.strip()
    cfg.from_name = body.from_name.strip() or "MonkeyHub 压测告警"
    cfg.default_recipients_json = [
        r.strip() for r in body.default_recipients if r.strip()
    ]
    cfg.notify_on_task_complete = body.notify_on_task_complete
    cfg.notify_only_on_issue = body.notify_only_on_issue
    cfg.notify_on_first_crash = body.notify_on_first_crash
    cfg.notify_on_device_offline = body.notify_on_device_offline
    cfg.notify_on_high_temp = body.notify_on_high_temp
    cfg.temp_threshold_c = body.temp_threshold_c

    await db.commit()
    await db.refresh(cfg)
    return _serialize_config(cfg)


@router.post("/test")
async def send_test_alert_email(
    body: TestEmailRequest,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    await _get_or_create_config(db)
    log_row = await alert_service.send_test_email(db, recipients_override=body.recipients)
    if log_row.status != "SENT":
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"测试邮件发送失败: {log_row.error_msg}",
        )
    return {
        "sent": True,
        "id": log_row.id,
        "recipients": log_row.recipients_json,
        "subject": log_row.subject,
    }


@router.get("/logs")
async def list_alert_logs(
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    res = await db.execute(
        select(AlertLog).order_by(AlertLog.created_at.desc()).limit(limit)
    )
    return [
        {
            "id": row.id,
            "channel": row.channel,
            "event_type": row.event_type,
            "task_id": row.task_id,
            "device_serial": row.device_serial,
            "recipients": row.recipients_json or [],
            "subject": row.subject,
            "status": row.status,
            "error_msg": row.error_msg,
            "created_at": row.created_at,
        }
        for row in res.scalars().all()
    ]
