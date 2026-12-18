"""Invitation issuance, validation, revocation, regeneration, and OTP onboarding services (Phase C2.3)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from backend.core.config import Settings, get_settings
from backend.core.security import generate_access_code, hash_secret_value
from backend.models import (
    GuestProfile,
    Invitation,
    Organisation,
    User,
    Wedding,
    WeddingMembership,
    seed_roles_and_permissions,
)
from backend.services.audit_service import record_audit
from backend.services.auth_service import (
    ensure_utc,
    normalize_destination,
    normalize_email,
    normalize_phone,
    phone_variants,
    utc_now,
    verify_otp_challenge,
)


def _mask_destination(email: str | None, phone: str | None) -> str:
    if phone:
        return f"{phone[:4]}****{phone[-2:]}" if len(phone) >= 6 else "****"
    if email and "@" in email:
        local, domain = email.split("@", 1)
        return f"{local[:2]}***@{domain}"
    return "****"


def _assert_invitation_usable(db: Session, inv: Invitation | None) -> Invitation:
    if inv is None:
        raise HTTPException(status_code=404, detail="Invalid invitation access code.")
    if inv.status == "revoked" or inv.revoked_at is not None:
        raise HTTPException(status_code=400, detail="This invitation has been revoked.")
    if inv.status == "accepted" or inv.used_at is not None:
        raise HTTPException(status_code=400, detail="This invitation has already been used.")
    exp = ensure_utc(inv.expires_at)
    if exp is None or exp <= utc_now():
        inv.status = "expired"
        db.commit()
        raise HTTPException(status_code=400, detail="This invitation has expired.")
    if inv.status != "pending":
        raise HTTPException(status_code=400, detail="Invitation is not active.")
    return inv


def _assert_destination_matches_invitation(inv: Invitation, destination: str, channel: str) -> str:
    norm_dest = normalize_destination(destination, channel)
    if channel == "email":
        if not inv.intended_email or inv.intended_email.lower() != norm_dest:
            raise HTTPException(
                status_code=403,
                detail="This email does not match the intended recipient of the invitation.",
            )
    elif channel == "sms":
        if not inv.intended_phone or inv.intended_phone not in phone_variants(norm_dest):
            raise HTTPException(
                status_code=403,
                detail="This phone number does not match the intended recipient of the invitation.",
            )
    return norm_dest


def create_invitation(
    db: Session,
    *,
    wedding_id: int,
    invite_type: str,
    intended_name: str,
    actor_user: User,
    intended_email: str | None = None,
    intended_phone: str | None = None,
    guest_profile_id: int | None = None,
    expiry_hours: int | None = None,
    ip_address: str | None = None,
    settings: Settings | None = None,
) -> tuple[Invitation, str]:
    """Create a single-use expiring individual invitation (bride, groom, or individual guest)."""
    cfg = settings or get_settings()
    if invite_type not in {"bride", "groom", "guest"}:
        raise HTTPException(status_code=400, detail="invite_type must be 'bride', 'groom', or 'guest'.")

    wedding = db.scalar(
        select(Wedding)
        .options(joinedload(Wedding.organisation))
        .where(Wedding.id == wedding_id)
    )
    if wedding is None:
        raise HTTPException(status_code=404, detail="Wedding not found.")
    org = wedding.organisation
    if org is None or org.approval_status != "APPROVED":
        raise HTTPException(status_code=403, detail="Organisation must be APPROVED to issue invitations.")

    norm_email = normalize_email(intended_email)
    norm_phone = normalize_phone(intended_phone)
    if not norm_email and not norm_phone:
        raise HTTPException(status_code=400, detail="Invitation requires intended_email or intended_phone.")

    # Bride/groom cannot be invited again if an active bride/groom membership already exists
    if invite_type in {"bride", "groom"}:
        existing_member = db.scalar(
            select(WeddingMembership).where(
                WeddingMembership.wedding_id == wedding.id,
                WeddingMembership.member_role == invite_type,
                WeddingMembership.is_active.is_(True),
            )
        )
        if existing_member is not None:
            raise HTTPException(
                status_code=409,
                detail=f"An active {invite_type} account is already linked to this wedding.",
            )

    if guest_profile_id is not None:
        gp = db.get(GuestProfile, guest_profile_id)
        if gp is None or gp.wedding_id != wedding.id:
            raise HTTPException(status_code=404, detail="Guest profile does not belong to this wedding.")

    prefix = f"{org.org_code}{invite_type[:2].upper()}"
    raw_code = generate_access_code(prefix)
    code_hash = hash_secret_value(raw_code)
    hours = max(1, expiry_hours or cfg.invitation_expiry_hours)

    inv = Invitation(
        organisation_id=org.id,
        wedding_id=wedding.id,
        invite_type=invite_type,
        intended_name=intended_name.strip(),
        intended_email=norm_email,
        intended_phone=norm_phone,
        guest_profile_id=guest_profile_id,
        code_hash=code_hash,
        code_prefix=raw_code[:10],
        status="pending",
        expires_at=utc_now() + timedelta(hours=hours),
        created_by_user_id=actor_user.id,
    )
    db.add(inv)
    db.flush()

    record_audit(
        db,
        event_type="invitation.created",
        actor_user=actor_user,
        organisation_id=org.id,
        wedding_id=wedding.id,
        target_type="invitation",
        target_id=inv.id,
        ip_address=ip_address,
        metadata={"invite_type": invite_type, "code_prefix": inv.code_prefix},
    )
    db.commit()
    db.refresh(inv)
    return inv, raw_code


def revoke_invitation(
    db: Session,
    *,
    invitation_id: int,
    actor_user: User,
    ip_address: str | None = None,
) -> Invitation:
    """Revoke a pending invitation so it can no longer be used."""
    inv = db.get(Invitation, invitation_id)
    if inv is None:
        raise HTTPException(status_code=404, detail="Invitation not found.")
    if inv.status == "accepted":
        raise HTTPException(status_code=400, detail="Cannot revoke an invitation that was already accepted.")
    inv.status = "revoked"
    inv.revoked_at = utc_now()
    inv.revoked_by_user_id = actor_user.id
    record_audit(
        db,
        event_type="invitation.revoked",
        actor_user=actor_user,
        organisation_id=inv.organisation_id,
        wedding_id=inv.wedding_id,
        target_type="invitation",
        target_id=inv.id,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(inv)
    return inv


def regenerate_invitation(
    db: Session,
    *,
    invitation_id: int,
    actor_user: User,
    expiry_hours: int | None = None,
    ip_address: str | None = None,
    settings: Settings | None = None,
) -> tuple[Invitation, str]:
    """Revoke the previous pending/expired invitation and issue a fresh single-use code."""
    old = db.get(Invitation, invitation_id)
    if old is None:
        raise HTTPException(status_code=404, detail="Invitation not found.")
    if old.status == "accepted":
        raise HTTPException(status_code=400, detail="Cannot regenerate an already-accepted invitation.")

    old.status = "revoked"
    old.revoked_at = utc_now()
    old.revoked_by_user_id = actor_user.id
    db.flush()

    return create_invitation(
        db,
        wedding_id=old.wedding_id,
        invite_type=old.invite_type,
        intended_name=old.intended_name,
        actor_user=actor_user,
        intended_email=old.intended_email,
        intended_phone=old.intended_phone,
        guest_profile_id=old.guest_profile_id,
        expiry_hours=expiry_hours,
        ip_address=ip_address,
        settings=settings,
    )


def validate_invitation_code(db: Session, *, access_code: str) -> dict[str, Any]:
    """Validate an individual invitation code without consuming it and return safe preview info."""
    clean_code = access_code.strip().upper()
    if not clean_code:
        raise HTTPException(status_code=400, detail="Access code is required.")

    inv = db.scalar(
        select(Invitation)
        .options(joinedload(Invitation.wedding))
        .where(Invitation.code_hash == hash_secret_value(clean_code))
    )
    inv = _assert_invitation_usable(db, inv)

    allowed_channels = []
    if inv.intended_phone:
        allowed_channels.append("sms")
    if inv.intended_email:
        allowed_channels.append("email")

    return {
        "valid": True,
        "invite_type": inv.invite_type,
        "intended_name": inv.intended_name,
        "wedding_title": inv.wedding.title if inv.wedding else "",
        "couple_names": inv.wedding.couple_names if inv.wedding else "",
        "city": inv.wedding.city if inv.wedding else "",
        "start_date": inv.wedding.start_date if inv.wedding else "",
        "allowed_channels": allowed_channels,
        "masked_destination": _mask_destination(inv.intended_email, inv.intended_phone),
        "expires_at": ensure_utc(inv.expires_at).isoformat() if inv.expires_at else None,
    }


def resolve_pending_invitation_for_otp(
    db: Session,
    *,
    access_code: str,
    destination: str,
    channel: str,
    purpose: str,
) -> Invitation:
    """Resolve and verify an invitation before issuing an onboarding OTP."""
    expected_type = {
        "bride_onboard": "bride",
        "groom_onboard": "groom",
        "guest_onboard": "guest",
    }.get(purpose)
    if expected_type is None:
        raise HTTPException(status_code=400, detail="Invalid onboarding OTP purpose.")

    clean_code = access_code.strip().upper()
    if not clean_code:
        raise HTTPException(status_code=400, detail="A valid wedding access code is required.")

    inv = db.scalar(
        select(Invitation).where(Invitation.code_hash == hash_secret_value(clean_code))
    )
    inv = _assert_invitation_usable(db, inv)
    if inv.invite_type != expected_type:
        raise HTTPException(
            status_code=403,
            detail=f"This invitation is for '{inv.invite_type}', not '{expected_type}'.",
        )
    _assert_destination_matches_invitation(inv, destination, channel)
    return inv


def complete_couple_onboarding(
    db: Session,
    *,
    access_code: str,
    destination: str,
    channel: str,
    otp_code: str,
    full_name: str | None = None,
    ip_address: str | None = None,
    settings: Settings | None = None,
) -> tuple[User, WeddingMembership, Invitation]:
    """Onboard an independent bride or groom account using a single-use invitation + OTP."""
    clean_code = access_code.strip().upper()
    inv = db.scalar(
        select(Invitation)
        .options(joinedload(Invitation.wedding))
        .where(Invitation.code_hash == hash_secret_value(clean_code))
    )
    inv = _assert_invitation_usable(db, inv)
    if inv.invite_type not in {"bride", "groom"}:
        raise HTTPException(status_code=403, detail="This invitation is not a bride/groom invitation.")

    norm_dest = _assert_destination_matches_invitation(inv, destination, channel)
    purpose = f"{inv.invite_type}_onboard"

    verify_otp_challenge(
        db,
        destination=norm_dest,
        channel=channel,
        purpose=purpose,
        otp_code=otp_code,
        invitation_id=inv.id,
        settings=settings,
    )

    roles = seed_roles_and_permissions(db)
    existing_user = (
        db.scalar(select(User).options(joinedload(User.role)).where(User.email == norm_dest))
        if channel == "email"
        else db.scalar(select(User).options(joinedload(User.role)).where(User.phone == norm_dest))
    )

    if existing_user is not None:
        if existing_user.role.code != inv.invite_type:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="This contact already belongs to another account role.",
            )
        user = existing_user
        if not user.is_active:
            db.rollback()
            raise HTTPException(status_code=403, detail="Account is deactivated.")
    else:
        user = User(
            email=norm_dest if channel == "email" else inv.intended_email,
            phone=norm_dest if channel == "sms" else inv.intended_phone,
            full_name=(full_name or inv.intended_name).strip(),
            role_id=roles[inv.invite_type].id,
            is_active=True,
            email_verified=(channel == "email"),
            phone_verified=(channel == "sms"),
            last_login_at=utc_now(),
        )
        db.add(user)
        db.flush()

    if channel == "email":
        user.email_verified = True
    else:
        user.phone_verified = True
    user.last_login_at = utc_now()

    membership = WeddingMembership(
        wedding_id=inv.wedding_id,
        user_id=user.id,
        member_role=inv.invite_type,
        rsvp_status="confirmed",
        invitation_id=inv.id,
        is_active=True,
    )
    db.add(membership)

    now = utc_now()
    inv.status = "accepted"
    inv.used_at = now
    inv.accepted_by_user_id = user.id

    record_audit(
        db,
        event_type=f"onboarding.{inv.invite_type}_completed",
        actor_user=user,
        organisation_id=inv.organisation_id,
        wedding_id=inv.wedding_id,
        target_type="invitation",
        target_id=inv.id,
        ip_address=ip_address,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail=f"A {inv.invite_type} account is already linked to this wedding.",
        ) from exc

    db.refresh(user)
    db.refresh(membership)
    db.refresh(inv)
    return user, membership, inv


def complete_guest_onboarding(
    db: Session,
    *,
    access_code: str,
    destination: str,
    channel: str,
    otp_code: str,
    full_name: str | None = None,
    ip_address: str | None = None,
    settings: Settings | None = None,
) -> tuple[User, WeddingMembership, Invitation]:
    """Onboard a guest via individual access code + OTP, linking existing guest accounts across weddings."""
    clean_code = access_code.strip().upper()
    inv = db.scalar(
        select(Invitation)
        .options(joinedload(Invitation.wedding))
        .where(Invitation.code_hash == hash_secret_value(clean_code))
    )
    inv = _assert_invitation_usable(db, inv)
    if inv.invite_type != "guest":
        raise HTTPException(status_code=403, detail="This invitation is not a guest invitation.")

    norm_dest = _assert_destination_matches_invitation(inv, destination, channel)
    verify_otp_challenge(
        db,
        destination=norm_dest,
        channel=channel,
        purpose="guest_onboard",
        otp_code=otp_code,
        invitation_id=inv.id,
        settings=settings,
    )

    roles = seed_roles_and_permissions(db)
    existing_user = (
        db.scalar(select(User).options(joinedload(User.role)).where(User.email == norm_dest))
        if channel == "email"
        else db.scalar(select(User).options(joinedload(User.role)).where(User.phone == norm_dest))
    )

    if existing_user is not None:
        if existing_user.role.code != "guest":
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="This contact is registered under a non-guest account role.",
            )
        if not existing_user.is_active:
            db.rollback()
            raise HTTPException(status_code=403, detail="Guest account is deactivated.")
        user = existing_user
    else:
        user = User(
            email=norm_dest if channel == "email" else inv.intended_email,
            phone=norm_dest if channel == "sms" else inv.intended_phone,
            full_name=(full_name or inv.intended_name).strip(),
            role_id=roles["guest"].id,
            is_active=True,
            email_verified=(channel == "email"),
            phone_verified=(channel == "sms"),
            last_login_at=utc_now(),
        )
        db.add(user)
        db.flush()

    if channel == "email":
        user.email_verified = True
    else:
        user.phone_verified = True
    user.last_login_at = utc_now()

    solver_guest_id: int | None = None
    if inv.guest_profile_id is not None:
        gp = db.get(GuestProfile, inv.guest_profile_id)
        if gp is not None:
            solver_guest_id = gp.solver_guest_id
            gp.linked_user_id = user.id

    existing_membership = db.scalar(
        select(WeddingMembership).where(
            WeddingMembership.wedding_id == inv.wedding_id,
            WeddingMembership.user_id == user.id,
        )
    )
    if existing_membership is not None:
        existing_membership.is_active = True
        existing_membership.invitation_id = inv.id
        if solver_guest_id is not None:
            existing_membership.solver_guest_id = solver_guest_id
        membership = existing_membership
    else:
        membership = WeddingMembership(
            wedding_id=inv.wedding_id,
            user_id=user.id,
            member_role="guest",
            solver_guest_id=solver_guest_id,
            rsvp_status="confirmed",
            invitation_id=inv.id,
            is_active=True,
        )
        db.add(membership)

    now = utc_now()
    inv.status = "accepted"
    inv.used_at = now
    inv.accepted_by_user_id = user.id

    record_audit(
        db,
        event_type="onboarding.guest_completed",
        actor_user=user,
        organisation_id=inv.organisation_id,
        wedding_id=inv.wedding_id,
        target_type="invitation",
        target_id=inv.id,
        ip_address=ip_address,
        metadata={"solver_guest_id": solver_guest_id},
    )
    db.commit()
    db.refresh(user)
    db.refresh(membership)
    db.refresh(inv)
    return user, membership, inv
