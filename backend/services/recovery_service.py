"""Password recovery, employee org-initiated reset, and account/org status services (Phase C2.4)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.core.config import Settings, get_settings
from backend.core.security import (
    generate_secure_token,
    hash_password,
    hash_secret_value,
    validate_password_strength,
    verify_password,
)
from backend.models import (
    EmployeeProfile,
    Organisation,
    OrganisationMembership,
    PasswordResetToken,
    User,
)
from backend.services.audit_service import record_audit
from backend.services.auth_service import (
    ensure_utc,
    normalize_email,
    revoke_all_user_sessions,
    utc_now,
)

logger = logging.getLogger("shunya.recovery")


@dataclass(frozen=True)
class ResetDeliveryRecord:
    destination: str
    token: str
    expires_minutes: int


class ResetDeliverySpy:
    """In-memory capture for automated password-reset tests."""

    def __init__(self) -> None:
        self.sent: list[ResetDeliveryRecord] = []

    def send(self, *, destination: str, token: str, expires_minutes: int) -> None:
        self.sent.append(
            ResetDeliveryRecord(destination=destination, token=token, expires_minutes=expires_minutes)
        )


_reset_delivery_override: ResetDeliverySpy | None = None


def set_reset_delivery_override(spy: ResetDeliverySpy | None) -> None:
    global _reset_delivery_override
    _reset_delivery_override = spy


def _deliver_reset_link(destination: str, raw_token: str, cfg: Settings) -> None:
    if _reset_delivery_override is not None:
        _reset_delivery_override.send(
            destination=destination,
            token=raw_token,
            expires_minutes=cfg.password_reset_minutes,
        )
        return
    if cfg.app_env == "development":
        msg = (
            f"[SHUNYA DEV PASSWORD RESET] destination={destination} "
            f"token={raw_token} expires_in={cfg.password_reset_minutes}m"
        )
        logger.warning(msg)
        print(msg, flush=True)
    else:
        # Never log raw reset tokens in production.
        logger.info("Dispatched password reset link (expiry=%sm)", cfg.password_reset_minutes)


def _revoke_unused_reset_tokens(db: Session, user_id: int) -> None:
    now = utc_now()
    open_tokens = db.scalars(
        select(PasswordResetToken).where(
            PasswordResetToken.user_id == user_id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.revoked_at.is_(None),
        )
    ).all()
    for tok in open_tokens:
        tok.revoked_at = now


def request_public_password_reset(
    db: Session,
    *,
    email: str,
    requester_ip: str | None = None,
    settings: Settings | None = None,
) -> None:
    """Initiate email password reset ONLY for Admin or Organisation accounts without enumeration.

    Employees cannot self-reset via public email recovery; they must use organisation-initiated reset.
    """
    cfg = settings or get_settings()
    norm_email = normalize_email(email)
    if not norm_email:
        return

    user = db.scalar(
        select(User).options(joinedload(User.role)).where(User.email == norm_email)
    )
    # Silent no-op for unknown emails, inactive accounts, employees, bride/groom, and guests
    if user is None or not user.is_active or user.role.code not in {"admin", "organisation"}:
        return

    now = utc_now()
    recent_count = len(
        db.scalars(
            select(PasswordResetToken).where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.created_at >= now - timedelta(hours=1),
            )
        ).all()
    )
    if recent_count >= cfg.password_reset_max_per_hour:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many password reset requests. Please try again later.",
        )

    _revoke_unused_reset_tokens(db, user.id)
    raw_token = generate_secure_token(32)
    record = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_secret_value(raw_token),
        initiated_by_user_id=None,
        expires_at=now + timedelta(minutes=cfg.password_reset_minutes),
        requester_ip=requester_ip,
    )
    db.add(record)
    record_audit(
        db,
        event_type="auth.password_reset_requested",
        actor_user=user,
        target_type="user",
        target_id=user.id,
        ip_address=requester_ip,
    )
    db.commit()
    _deliver_reset_link(norm_email, raw_token, cfg)


def initiate_employee_password_reset(
    db: Session,
    *,
    organisation_id: int,
    employee_user_id: int,
    actor_user: User,
    requester_ip: str | None = None,
    settings: Settings | None = None,
) -> tuple[PasswordResetToken, str]:
    """Organisation-initiated password reset for an employee belonging to that organisation."""
    cfg = settings or get_settings()
    profile = db.scalar(
        select(EmployeeProfile)
        .options(joinedload(EmployeeProfile.user).joinedload(User.role))
        .where(
            EmployeeProfile.user_id == employee_user_id,
            EmployeeProfile.organisation_id == organisation_id,
        )
    )
    if profile is None or profile.user is None:
        raise HTTPException(status_code=404, detail="Employee not found in this organisation.")
    if not profile.is_active or not profile.user.is_active:
        raise HTTPException(status_code=400, detail="Cannot reset password for a deactivated employee.")

    now = utc_now()
    _revoke_unused_reset_tokens(db, profile.user_id)
    revoke_all_user_sessions(db, profile.user)
    profile.must_change_password = True

    raw_token = generate_secure_token(32)
    token_row = PasswordResetToken(
        user_id=profile.user_id,
        token_hash=hash_secret_value(raw_token),
        initiated_by_user_id=actor_user.id,
        expires_at=now + timedelta(minutes=cfg.password_reset_minutes),
        requester_ip=requester_ip,
    )
    db.add(token_row)
    record_audit(
        db,
        event_type="employee.password_reset_initiated",
        actor_user=actor_user,
        organisation_id=organisation_id,
        target_type="employee",
        target_id=profile.employee_code,
        ip_address=requester_ip,
    )
    db.commit()
    db.refresh(token_row)
    return token_row, raw_token


def confirm_password_reset(
    db: Session,
    *,
    token: str,
    new_password: str,
    ip_address: str | None = None,
) -> User:
    """Confirm a single-use password reset token, update Argon2id hash, and invalidate all sessions."""
    try:
        validate_password_strength(new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    token_hash = hash_secret_value(token.strip())
    record = db.scalar(
        select(PasswordResetToken)
        .options(joinedload(PasswordResetToken.user).joinedload(User.role))
        .where(PasswordResetToken.token_hash == token_hash)
    )
    if record is None or record.used_at is not None or record.revoked_at is not None:
        raise HTTPException(status_code=400, detail="Invalid or already-used password reset token.")

    now = utc_now()
    exp = ensure_utc(record.expires_at)
    if exp is None or exp <= now:
        record.revoked_at = now
        db.commit()
        raise HTTPException(status_code=400, detail="Password reset token has expired.")

    user = record.user
    if user is None or not user.is_active:
        raise HTTPException(status_code=403, detail="Account is deactivated.")

    user.password_hash = hash_password(new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    record.used_at = now
    _revoke_unused_reset_tokens(db, user.id)
    revoke_all_user_sessions(db, user)

    emp = db.scalar(select(EmployeeProfile).where(EmployeeProfile.user_id == user.id))
    if emp is not None:
        emp.must_change_password = False

    record_audit(
        db,
        event_type="auth.password_reset_completed",
        actor_user=user,
        target_type="user",
        target_id=user.id,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(user)
    return user


def change_own_password(
    db: Session,
    *,
    user: User,
    current_password: str,
    new_password: str,
    ip_address: str | None = None,
) -> User:
    """Authenticated password change (used by employees on first login or password rotation)."""
    if user.role.code not in {"admin", "organisation", "employee"}:
        raise HTTPException(status_code=403, detail="Password change is only supported for password-based roles.")
    if not verify_password(current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    try:
        validate_password_strength(new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if verify_password(new_password, user.password_hash):
        raise HTTPException(status_code=400, detail="New password must differ from current password.")

    user.password_hash = hash_password(new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    revoke_all_user_sessions(db, user)

    emp = db.scalar(select(EmployeeProfile).where(EmployeeProfile.user_id == user.id))
    if emp is not None:
        emp.must_change_password = False

    record_audit(
        db,
        event_type="auth.password_changed",
        actor_user=user,
        target_type="user",
        target_id=user.id,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(user)
    return user


def set_user_active_status(
    db: Session,
    *,
    target_user_id: int,
    is_active: bool,
    actor_user: User,
    ip_address: str | None = None,
) -> User:
    """Activate or deactivate a user account; deactivation immediately revokes all active sessions."""
    target = db.scalar(
        select(User).options(joinedload(User.role)).where(User.id == target_user_id)
    )
    if target is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if target.id == actor_user.id and not is_active:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account.")

    target.is_active = is_active
    emp = db.scalar(select(EmployeeProfile).where(EmployeeProfile.user_id == target.id))
    if emp is not None:
        emp.is_active = is_active
        emp.deactivated_at = None if is_active else utc_now()

    if not is_active:
        revoke_all_user_sessions(db, target)

    record_audit(
        db,
        event_type="user.activated" if is_active else "user.deactivated",
        actor_user=actor_user,
        target_type="user",
        target_id=target.id,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(target)
    return target


def update_organisation_approval(
    db: Session,
    *,
    organisation_id: int,
    decision: str,
    actor_user: User,
    reason: str | None = None,
    ip_address: str | None = None,
) -> Organisation:
    """Admin action to approve, reject, or suspend an organisation."""
    if decision not in {"APPROVED", "REJECTED", "SUSPENDED"}:
        raise HTTPException(status_code=400, detail="Decision must be APPROVED, REJECTED, or SUSPENDED.")
    org = db.get(Organisation, organisation_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organisation not found.")

    org.approval_status = decision
    if decision == "APPROVED":
        org.approved_by_user_id = actor_user.id
        org.approved_at = utc_now()
        org.rejection_reason = None
    else:
        org.rejection_reason = (reason or "").strip() or None
        # Immediately revoke sessions of all users belonging to a rejected/suspended org
        member_users = db.scalars(
            select(User)
            .join(OrganisationMembership, OrganisationMembership.user_id == User.id)
            .where(OrganisationMembership.organisation_id == org.id)
        ).all()
        for member in member_users:
            revoke_all_user_sessions(db, member)

    record_audit(
        db,
        event_type=f"organisation.{decision.lower()}",
        actor_user=actor_user,
        organisation_id=org.id,
        target_type="organisation",
        target_id=org.id,
        ip_address=ip_address,
        metadata={"reason": org.rejection_reason},
    )
    db.commit()
    db.refresh(org)
    return org
