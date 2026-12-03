from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import User
from ..db.session import get_db
from ..services.auth import ROLE_ADMIN, ROLE_USER, require_admin

router = APIRouter(prefix="/api/users", tags=["users"])


class UpdateRoleRequest(BaseModel):
    role: Literal["admin", "user"]


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "created_at": user.created_at,
    }


@router.get("")
async def list_users(
    q: Optional[str] = Query(default=None),
    role: Optional[Literal["admin", "user"]] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    stmt = select(User)
    keyword = (q or "").strip()
    if keyword:
        stmt = stmt.where(User.username.ilike(f"%{keyword}%"))
    if role:
        stmt = stmt.where(User.role == role)
    stmt = stmt.order_by(User.created_at.desc(), User.id.asc())
    res = await db.execute(stmt)
    return [_serialize_user(user) for user in res.scalars().all()]


@router.patch("/{user_id}/role")
async def update_user_role(
    user_id: int,
    body: UpdateRoleRequest,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    target = await db.get(User, user_id)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="用户不存在",
        )

    if target.role == ROLE_ADMIN and body.role == ROLE_USER:
        admin_count = await db.scalar(
            select(func.count()).select_from(User).where(User.role == ROLE_ADMIN)
        )
        if (admin_count or 0) <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="系统至少需要保留一名管理员",
            )

    target.role = body.role
    await db.commit()
    await db.refresh(target)
    return _serialize_user(target)
