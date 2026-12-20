"""Signed QR check-in token generation, verification, idempotent scan ledger, and outbox notifications."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.security import constant_time_equals, hash_secret_value
from backend.models import GuestCheckIn, GuestProfile, Notification, OutboxEvent, Wedding, WeddingMembership
from backend.services.redis_runtime import ws_hub

QR_TOKEN_PREFIX = "shunya_qr_v1"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(raw: str) -> bytes:
    pad = "=" * (-len(raw) % 4)
    return base64.urlsafe_b64decode(raw + pad)


def issue_qr_token(
    *,
    wedding_id: int,
    solver_guest_id: int,
    guest_profile_id: Optional[int] = None,
    ttl_hours: Optional[int] = None,
) -> dict[str, Any]:
    """Issue a compact HMAC-SHA256 signed QR check-in token for a wedding guest."""
    cfg = get_settings()
    exp_hours = ttl_hours if ttl_hours is not None else cfg.qr_checkin_ttl_hours
    expires_at = _utc_now() + timedelta(hours=max(1, exp_hours))
    payload = {
        "wid": int(wedding_id),
        "gid": int(solver_guest_id),
        "pid": int(guest_profile_id) if guest_profile_id is not None else None,
        "exp": int(expires_at.timestamp()),
    }
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    sig = hmac.new(
        cfg.jwt_secret_key.encode("utf-8"),
        f"{QR_TOKEN_PREFIX}.{payload_b64}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:32]
    token = f"{QR_TOKEN_PREFIX}.{payload_b64}.{sig}"
    return {
        "qr_token": token,
        "token_hash": hash_secret_value(token),
        "wedding_id": int(wedding_id),
        "solver_guest_id": int(solver_guest_id),
        "expires_at": expires_at.isoformat(),
    }


def verify_qr_token(token: str) -> dict[str, Any]:
    """Verify HMAC signature and expiry of a QR check-in token."""
    cfg = get_settings()
    parts = (token or "").strip().split(".")
    if len(parts) != 3 or parts[0] != QR_TOKEN_PREFIX:
        raise ValueError("Invalid QR check-in token format.")
    _, payload_b64, sig = parts
    expected_sig = hmac.new(
        cfg.jwt_secret_key.encode("utf-8"),
        f"{QR_TOKEN_PREFIX}.{payload_b64}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:32]
    if not constant_time_equals(sig, expected_sig):
        raise ValueError("QR check-in token signature verification failed.")
    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise ValueError("Corrupted QR check-in token payload.") from exc
    if int(payload.get("exp", 0)) < int(_utc_now().timestamp()):
        raise ValueError("QR check-in token has expired.")
    return payload


def _resolve_seat_for_guest(wedding: Wedding, solver_guest_id: int) -> Optional[int]:
    if not wedding.seating_result_json:
        return None
    try:
        res = json.loads(wedding.seating_result_json)
        assigns = (res.get("cpsat") or {}).get("assignments") or res.get("assignments") or {}
        raw = assigns.get(str(solver_guest_id))
        if raw is None:
            raw = assigns.get(solver_guest_id)
        return int(raw) if raw is not None else None
    except Exception:
        return None


def check_in_guest_by_token(
    db: Session,
    *,
    wedding_id: int,
    qr_token: str,
    scanner_user_id: int,
    source_gate: str = "main_gate",
    auto_reallocate_if_unseated: bool = False,
) -> dict[str, Any]:
    """Atomically check in a guest via QR token, preventing duplicate check-in side effects."""
    payload = verify_qr_token(qr_token)
    if int(payload["wid"]) != int(wedding_id):
        raise ValueError("QR token belongs to a different wedding.")

    solver_gid = int(payload["gid"])
    wedding = db.get(Wedding, wedding_id)
    if wedding is None:
        raise ValueError("Wedding not found.")

    guest = db.scalar(
        select(GuestProfile).where(
            GuestProfile.wedding_id == wedding_id,
            GuestProfile.solver_guest_id == solver_gid,
            GuestProfile.is_active.is_(True),
        )
    )
    if guest is None:
        raise ValueError(f"Guest #{solver_gid} is not an active guest on this wedding roster.")

    token_hash = hash_secret_value(qr_token.strip())
    now = _utc_now()
    seat_tid = _resolve_seat_for_guest(wedding, solver_gid)

    existing = db.scalar(
        select(GuestCheckIn).where(
            GuestCheckIn.wedding_id == wedding_id,
            GuestCheckIn.solver_guest_id == solver_gid,
        )
    )
    if existing is not None:
        existing.scan_count += 1
        existing.last_scan_at = now
        db.commit()
        return {
            "idempotent_duplicate": True,
            "already_checked_in": True,
            "scan_count": existing.scan_count,
            "wedding_id": wedding_id,
            "solver_guest_id": solver_gid,
            "guest_name": guest.full_name,
            "seat_table_id": existing.seat_table_id or seat_tid,
            "checked_in_at": existing.checked_in_at.isoformat(),
            "last_scan_at": existing.last_scan_at.isoformat(),
            "source_gate": existing.source_gate,
            "reallocation_triggered": False,
        }

    checkin = GuestCheckIn(
        wedding_id=wedding_id,
        guest_profile_id=guest.id,
        solver_guest_id=solver_gid,
        token_hash=token_hash,
        source_gate=source_gate.strip() or "main_gate",
        scan_count=1,
        checked_in_by_user_id=scanner_user_id,
        checked_in_at=now,
        last_scan_at=now,
        seat_table_id=seat_tid,
    )
    db.add(checkin)

    # Transactional outbox + planner/guest notifications inside the same DB commit
    outbox = OutboxEvent(
        event_id=f"qr-{wedding_id}-{solver_gid}-{uuid.uuid4().hex[:8]}",
        aggregate_type="wedding",
        aggregate_id=str(wedding_id),
        event_type="guest.checked_in",
        payload_json=json.dumps(
            {
                "wedding_id": wedding_id,
                "solver_guest_id": solver_gid,
                "guest_name": guest.full_name,
                "seat_table_id": seat_tid,
                "source_gate": checkin.source_gate,
                "checked_in_at": now.isoformat(),
            }
        ),
        status="PENDING",
    )
    db.add(outbox)

    if guest.linked_user_id is not None:
        db.add(
            Notification(
                user_id=guest.linked_user_id,
                wedding_id=wedding_id,
                category="checkin",
                title="Welcome! Check-In Confirmed",
                message=(
                    f"Checked in at {checkin.source_gate}. Your assigned seat is Table {seat_tid}."
                    if seat_tid is not None
                    else f"Checked in at {checkin.source_gate}. Our coordinator is assigning your seat shortly."
                ),
            )
        )

    members = db.scalars(
        select(WeddingMembership).where(WeddingMembership.wedding_id == wedding_id)
    ).all()
    for m in members:
        if m.role_in_wedding in {"bride", "groom", "couple"}:
            db.add(
                Notification(
                    user_id=m.user_id,
                    wedding_id=wedding_id,
                    category="checkin",
                    title=f"Guest Arrived: {guest.full_name}",
                    message=(
                        f"{guest.full_name} (#{solver_gid}) checked in at {checkin.source_gate}"
                        + (f" (Table {seat_tid})." if seat_tid is not None else " (seat pending).")
                    ),
                )
            )

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(GuestCheckIn).where(
                GuestCheckIn.wedding_id == wedding_id,
                GuestCheckIn.solver_guest_id == solver_gid,
            )
        )
        if existing is not None:
            return {
                "idempotent_duplicate": True,
                "already_checked_in": True,
                "scan_count": existing.scan_count,
                "wedding_id": wedding_id,
                "solver_guest_id": solver_gid,
                "guest_name": guest.full_name,
                "seat_table_id": existing.seat_table_id or seat_tid,
                "checked_in_at": existing.checked_in_at.isoformat(),
                "last_scan_at": existing.last_scan_at.isoformat(),
                "source_gate": existing.source_gate,
                "reallocation_triggered": False,
            }
        raise

    # Publish outbox & WebSocket notification after durable DB commit
    ws_hub.broadcast(
        [f"wedding:{wedding_id}"],
        {
            "type": "guest.checked_in",
            "wedding_id": wedding_id,
            "solver_guest_id": solver_gid,
            "guest_name": guest.full_name,
            "seat_table_id": seat_tid,
            "source_gate": checkin.source_gate,
            "checked_in_at": now.isoformat(),
        },
    )
    outbox.status = "PUBLISHED"
    outbox.published_at = _utc_now()
    db.commit()

    return {
        "idempotent_duplicate": False,
        "already_checked_in": False,
        "scan_count": 1,
        "wedding_id": wedding_id,
        "solver_guest_id": solver_gid,
        "guest_name": guest.full_name,
        "seat_table_id": seat_tid,
        "checked_in_at": now.isoformat(),
        "last_scan_at": now.isoformat(),
        "source_gate": checkin.source_gate,
        "reallocation_triggered": bool(auto_reallocate_if_unseated and seat_tid is None),
    }
