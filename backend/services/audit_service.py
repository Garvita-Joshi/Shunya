"""Security and platform audit logging service."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from backend.models import AuditLog, User


def record_audit(
    db: Session,
    *,
    event_type: str,
    actor_user: User | None = None,
    actor_role: str | None = None,
    organisation_id: int | None = None,
    wedding_id: int | None = None,
    target_type: str = "",
    target_id: str | int = "",
    ip_address: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    """Persist an immutable security/platform audit log entry."""
    resolved_role = actor_role or (actor_user.role.code if actor_user and actor_user.role else "anonymous")
    entry = AuditLog(
        actor_user_id=actor_user.id if actor_user else None,
        actor_role=resolved_role,
        organisation_id=organisation_id,
        wedding_id=wedding_id,
        event_type=event_type,
        target_type=target_type,
        target_id=str(target_id) if target_id != "" else "",
        ip_address=ip_address,
        metadata_json=json.dumps(metadata or {}, ensure_ascii=False),
    )
    db.add(entry)
    db.flush()
    return entry
