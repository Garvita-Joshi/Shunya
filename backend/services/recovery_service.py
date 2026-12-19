"""Password recovery, employee org-initiated reset, and account/org status services (Phase C2.4)."""

from __future__ import annotations

import logging
import html
import smtplib
from dataclasses import dataclass
from datetime import timedelta
from email.message import EmailMessage
from urllib.parse import quote

from fastapi import HTTPException, status
from sqlalchemy import select, update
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
    reset_url: str = ""


class ResetDeliverySpy:
    """In-memory capture for automated password-reset tests."""

    def __init__(self) -> None:
        self.sent: list[ResetDeliveryRecord] = []

    def send(self, *, destination: str, token: str, expires_minutes: int, reset_url: str = "") -> None:
        self.sent.append(
            ResetDeliveryRecord(
                destination=destination,
                token=token,
                expires_minutes=expires_minutes,
                reset_url=reset_url,
            )
        )


_reset_delivery_override: ResetDeliverySpy | None = None


def set_reset_delivery_override(spy: ResetDeliverySpy | None) -> None:
    global _reset_delivery_override
    _reset_delivery_override = spy


class EmailDeliveryError(RuntimeError):
    """Sanitized exception when password reset email dispatch fails."""


def build_reset_url(raw_token: str, cfg: Settings) -> str:
    """Build password reset link strictly from trusted PUBLIC_APP_URL (never request headers)."""
    base = (cfg.public_app_url or "").strip().rstrip("/")
    if not base:
        if cfg.app_env == "development":
            base = "http://127.0.0.1:5173"
        else:
            raise EmailDeliveryError("PUBLIC_APP_URL is not configured.")
    return f"{base}/auth/reset?token={quote(raw_token, safe='')}"


def _send_via_smtp(destination: str, subject: str, text_body: str, html_body: str, cfg: Settings) -> None:
    if not cfg.smtp_host or not cfg.email_from:
        raise EmailDeliveryError("SMTP delivery settings are incomplete.")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.email_from
    msg["To"] = destination
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        if cfg.smtp_use_ssl:
            with smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=cfg.smtp_timeout_seconds) as client:
                if cfg.smtp_username and cfg.smtp_password:
                    client.login(cfg.smtp_username, cfg.smtp_password)
                client.send_message(msg)
        else:
            with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=cfg.smtp_timeout_seconds) as client:
                client.ehlo()
                if cfg.smtp_use_tls:
                    client.starttls()
                    client.ehlo()
                if cfg.smtp_username and cfg.smtp_password:
                    client.login(cfg.smtp_username, cfg.smtp_password)
                client.send_message(msg)
    except Exception as exc:
        raise EmailDeliveryError(f"SMTP dispatch failed ({type(exc).__name__})") from exc


def _send_via_ses(destination: str, subject: str, text_body: str, html_body: str, cfg: Settings) -> None:
    if not cfg.email_from or not cfg.aws_ses_region:
        raise EmailDeliveryError("Amazon SES delivery settings are incomplete.")
    try:
        import boto3  # type: ignore
    except ImportError as exc:
        raise EmailDeliveryError("boto3 is required when EMAIL_PROVIDER=ses.") from exc

    try:
        ses = boto3.client("ses", region_name=cfg.aws_ses_region)
        ses.send_email(
            Source=cfg.email_from,
            Destination={"ToAddresses": [destination]},
            Message={
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {
                    "Text": {"Data": text_body, "Charset": "UTF-8"},
                    "Html": {"Data": html_body, "Charset": "UTF-8"},
                },
            },
        )
    except Exception as exc:
        raise EmailDeliveryError(f"SES dispatch failed ({type(exc).__name__})") from exc


def _deliver_reset_link(destination: str, raw_token: str, cfg: Settings) -> None:
    if _reset_delivery_override is not None:
        _reset_delivery_override.send(
            destination=destination,
            token=raw_token,
            expires_minutes=cfg.password_reset_minutes,
            reset_url="",
        )
        return

    provider = (cfg.email_provider or "disabled").strip().lower()
    if cfg.app_env == "development" and provider == "console":
        msg = (
            f"[SHUNYA DEV PASSWORD RESET] destination={destination} "
            f"token={raw_token} expires_in={cfg.password_reset_minutes}m"
        )
        logger.warning(msg)
        print(msg, flush=True)
        return

    if provider == "console" and cfg.app_env != "development":
        raise EmailDeliveryError("Console email delivery is disabled outside development.")

    safe_token = html.escape(raw_token)
    subject = "Your Shunya password reset token"
    text_body = (
        f"You requested a password reset for your Shunya account.\n\n"
        f"Your single-use reset token (expires in {cfg.password_reset_minutes} minutes):\n"
        f"{raw_token}\n\n"
        f"Copy and paste this token on the Password Reset screen to set a new password.\n"
        f"If you did not request this reset, you can safely ignore this email."
    )
    html_body = (
        f"<p>You requested a password reset for your Shunya account.</p>"
        f"<p>Enter this single-use reset token on the Password Reset screen "
        f"(valid for {cfg.password_reset_minutes} minutes):</p>"
        f"<p style=\"display:inline-block;padding:12px 16px;background:#fdf0f5;"
        f"border:1px solid #e5a3ba;border-radius:8px;font-family:monospace;"
        f"font-size:15px;font-weight:bold;color:#7a1837;letter-spacing:0.5px;"
        f"user-select:all;\">{safe_token}</p>"
        f"<p>If you did not request this change, you can safely ignore this message.</p>"
    )

    if provider == "smtp":
        _send_via_smtp(destination, subject, text_body, html_body, cfg)
    elif provider == "ses":
        _send_via_ses(destination, subject, text_body, html_body, cfg)
    else:
        raise EmailDeliveryError("No transactional email provider configured for production recovery.")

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
    """Initiate email password reset for eligible email-based accounts without enumeration.

    Employees cannot self-reset via public email recovery; they must use organisation-initiated reset.
    """
    cfg = settings or get_settings()
    norm_email = normalize_email(email)
    if not norm_email:
        return

    user = db.scalar(
        select(User).options(joinedload(User.role)).where(User.email == norm_email)
    )
    # Silent no-op for unknown emails, inactive accounts, and employee accounts
    if user is None or not user.is_active or user.role.code not in {"admin", "organisation", "bride", "groom", "guest"}:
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
    db.refresh(record)
    try:
        _deliver_reset_link(norm_email, raw_token, cfg)
    except Exception as exc:
        # Never keep an undelivered token active or expose raw credentials/tokens
        record.revoked_at = utc_now()
        db.commit()
        logger.error(
            "Password reset email delivery failed (provider=%s, reason=%s)",
            cfg.email_provider,
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password recovery email could not be delivered right now. Please try again later.",
        ) from None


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
    """Confirm a single-use password reset token atomically, update Argon2id hash, and invalidate sessions."""
    try:
        validate_password_strength(new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    token_clean = (token or "").strip()
    if not token_clean:
        raise HTTPException(status_code=400, detail="Invalid or already-used password reset token.")

    token_hash = hash_secret_value(token_clean)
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

    # Atomic single-use consumption prevents parallel replay race conditions
    claim_res = db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.id == record.id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.revoked_at.is_(None),
        )
        .values(used_at=now)
    )
    if claim_res.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=400, detail="Invalid or already-used password reset token.")

    user.password_hash = hash_password(new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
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
