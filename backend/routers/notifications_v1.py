"""Phase D8 Persisted User Notifications API (/api/v1/notifications/*)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.rbac import AuthContext, get_current_auth_context
from backend.models import Notification
from backend.services.auth_service import ensure_utc, utc_now

router = APIRouter(prefix="/api/v1/notifications", tags=["Notifications v1"])


@router.get("")
def list_my_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=40, ge=1, le=100),
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = (
        select(Notification)
        .where(Notification.user_id == ctx.user.id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
    )
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    rows = list(db.scalars(stmt).all())
    all_unread = len(
        db.scalars(
            select(Notification.id).where(
                Notification.user_id == ctx.user.id,
                Notification.is_read.is_(False),
            )
        ).all()
    )
    return {
        "unread_count": all_unread,
        "notifications": [
            {
                "id": n.id,
                "category": n.category,
                "title": n.title,
                "message": n.message,
                "wedding_id": n.wedding_id,
                "is_read": n.is_read,
                "created_at": ensure_utc(n.created_at).isoformat() if n.created_at else None,
            }
            for n in rows
        ],
    }


@router.post("/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    notif = db.get(Notification, notification_id)
    if notif is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    if notif.user_id != ctx.user.id:
        raise HTTPException(status_code=403, detail="Cannot modify another user's notification.")
    notif.is_read = True
    notif.read_at = utc_now()
    db.commit()
    return {"id": notif.id, "is_read": True}


@router.post("/read-all")
def mark_all_notifications_read(
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    now = utc_now()
    unread = db.scalars(
        select(Notification).where(
            Notification.user_id == ctx.user.id,
            Notification.is_read.is_(False),
        )
    ).all()
    for n in unread:
        n.is_read = True
        n.read_at = now
    db.commit()
    return {"marked_count": len(unread)}
