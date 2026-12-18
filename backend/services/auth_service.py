"""Core authentication, session management, OTP verification, and account provisioning services."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from backend.core.config import Settings, get_settings
from backend.core.security import (
    constant_time_equals,
    create_access_token,
    decode_access_token,
    generate_otp_code,
    generate_secure_token,
    hash_otp_code,
    hash_password,
    hash_secret_value,
    password_needs_rehash,
    validate_password_strength,
    verify_password,
)
from backend.models import (
    AuthSession,
    EmployeeProfile,
    OTPVerification,
    Organisation,
    OrganisationMembership,
    Role,
    RolePermission,
    User,
    WeddingMembership,
    allocate_next_employee_code,
    normalize_org_code,
    seed_roles_and_permissions,
)
from backend.services.audit_service import record_audit
from backend.services.otp_provider import OTPProvider, get_otp_provider


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def normalize_email(email: str | None) -> str | None:
    if email is None:
        return None
    cleaned = email.strip().lower()
    return cleaned or None


def normalize_phone(phone: str | None) -> str | None:
    if phone is None:
        return None
    cleaned = "".join(ch for ch in phone.strip() if ch.isdigit() or ch == "+")
    return cleaned or None


def phone_variants(norm_phone: str) -> list[str]:
    """Return equivalent phone representations for 10-digit vs +91 numbers."""
    variants = [norm_phone]
    if norm_phone.isdigit() and len(norm_phone) == 10:
        variants.append(f"+91{norm_phone}")
    elif norm_phone.startswith("+91") and len(norm_phone) == 13 and norm_phone[3:].isdigit():
        variants.append(norm_phone[3:])
    return variants


def normalize_destination(destination: str, channel: str) -> str:
    if channel == "email":
        norm = normalize_email(destination)
        if not norm or "@" not in norm:
            raise HTTPException(status_code=400, detail="A valid email address is required.")
        return norm
    if channel == "sms":
        norm = normalize_phone(destination)
        if not norm or len(norm.replace("+", "")) < 8:
            raise HTTPException(status_code=400, detail="A valid phone number is required.")
        return norm
    raise HTTPException(status_code=400, detail="Channel must be 'email' or 'sms'.")


def _get_role(db: Session, code: str) -> Role:
    role = db.scalar(select(Role).where(Role.code == code))
    if role is None:
        roles = seed_roles_and_permissions(db)
        role = roles[code]
    return role


def get_user_permissions(db: Session, user: User) -> list[str]:
    """Return sorted permission codes granted to the user's role."""
    rows = db.scalars(
        select(RolePermission)
        .options(joinedload(RolePermission.permission))
        .where(RolePermission.role_id == user.role_id)
    ).all()
    return sorted({rp.permission.code for rp in rows if rp.permission})


def get_user_organisation_context(db: Session, user: User) -> tuple[Organisation | None, str | None]:
    """Return (Organisation, org_role) for an organisation or employee user."""
    membership = db.scalar(
        select(OrganisationMembership)
        .options(joinedload(OrganisationMembership.organisation))
        .where(OrganisationMembership.user_id == user.id)
    )
    if membership is None:
        return None, None
    return membership.organisation, membership.org_role


def serialize_user_profile(db: Session, user: User) -> dict[str, Any]:
    """Return safe, non-sensitive user identity payload (never exposes hashes/secrets)."""
    role_code = user.role.code if user.role else db.get(Role, user.role_id).code  # type: ignore[union-attr]
    org, org_role = get_user_organisation_context(db, user)
    emp = db.scalar(select(EmployeeProfile).where(EmployeeProfile.user_id == user.id))
    wedding_memberships = db.scalars(
        select(WeddingMembership).where(
            WeddingMembership.user_id == user.id,
            WeddingMembership.is_active.is_(True),
        )
    ).all()

    return {
        "id": user.id,
        "email": user.email,
        "phone": user.phone,
        "full_name": user.full_name,
        "role": role_code,
        "is_active": user.is_active,
        "email_verified": user.email_verified,
        "phone_verified": user.phone_verified,
        "permissions": get_user_permissions(db, user),
        "organisation": (
            {
                "id": org.id,
                "name": org.name,
                "org_code": org.org_code,
                "city": org.city,
                "approval_status": org.approval_status,
                "org_role": org_role,
            }
            if org
            else None
        ),
        "employee": (
            {
                "employee_code": emp.employee_code,
                "designation": emp.designation,
                "organisation_id": emp.organisation_id,
                "must_change_password": emp.must_change_password,
                "is_active": emp.is_active,
            }
            if emp
            else None
        ),
        "wedding_memberships": [
            {
                "wedding_id": wm.wedding_id,
                "member_role": wm.member_role,
                "solver_guest_id": wm.solver_guest_id,
                "rsvp_status": wm.rsvp_status,
            }
            for wm in wedding_memberships
        ],
    }


def provision_initial_admin(
    db: Session,
    *,
    email: str | None = None,
    password: str | None = None,
    full_name: str | None = None,
    settings: Settings | None = None,
) -> User | None:
    """Idempotently provision the initial Admin strictly from environment variables."""
    cfg = settings or get_settings()
    admin_email = normalize_email(email or cfg.initial_admin_email)
    admin_password = password or cfg.initial_admin_password
    admin_name = (full_name or cfg.initial_admin_name).strip() or "Shunya Platform Admin"

    if not admin_email or not admin_password:
        return None

    validate_password_strength(admin_password)
    roles = seed_roles_and_permissions(db)
    existing = db.scalar(select(User).where(User.email == admin_email))
    if existing is not None:
        return existing

    admin = User(
        email=admin_email,
        full_name=admin_name,
        password_hash=hash_password(admin_password),
        role_id=roles["admin"].id,
        is_active=True,
        email_verified=True,
    )
    db.add(admin)
    db.flush()
    record_audit(
        db,
        event_type="admin.provisioned",
        actor_user=admin,
        target_type="user",
        target_id=admin.id,
        metadata={"email": admin_email},
    )
    db.commit()
    db.refresh(admin)
    return admin


def register_organisation(
    db: Session,
    *,
    name: str,
    org_code: str,
    owner_name: str,
    email: str,
    password: str,
    city: str = "Jaipur",
    contact_phone: str | None = None,
    ip_address: str | None = None,
) -> tuple[Organisation, User]:
    """Public organisation registration starting strictly in PENDING_APPROVAL."""
    norm_email = normalize_email(email)
    if not norm_email or "@" not in norm_email:
        raise HTTPException(status_code=400, detail="A valid email address is required.")

    try:
        clean_code = normalize_org_code(org_code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        validate_password_strength(password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    norm_phone = normalize_phone(contact_phone)
    roles = seed_roles_and_permissions(db)

    if db.scalar(select(Organisation).where(Organisation.org_code == clean_code)) is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Organisation code '{clean_code}' is already registered.",
        )
    if db.scalar(select(Organisation).where(Organisation.contact_email == norm_email)) is not None:
        raise HTTPException(status_code=409, detail="An organisation with this email already exists.")
    if db.scalar(select(User).where(User.email == norm_email)) is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    if norm_phone and db.scalar(select(User).where(User.phone == norm_phone)) is not None:
        raise HTTPException(status_code=409, detail="An account with this phone number already exists.")

    org = Organisation(
        name=name.strip(),
        org_code=clean_code,
        city=city.strip() or "Jaipur",
        contact_email=norm_email,
        contact_phone=norm_phone,
        approval_status="PENDING_APPROVAL",
    )
    user = User(
        email=norm_email,
        phone=norm_phone,
        password_hash=hash_password(password),
        full_name=owner_name.strip(),
        role_id=roles["organisation"].id,
        is_active=True,
        email_verified=False,
    )
    db.add_all([org, user])
    db.flush()

    membership = OrganisationMembership(
        organisation_id=org.id,
        user_id=user.id,
        org_role="owner",
        is_active=True,
    )
    db.add(membership)
    record_audit(
        db,
        event_type="organisation.registered",
        actor_user=user,
        organisation_id=org.id,
        target_type="organisation",
        target_id=org.id,
        ip_address=ip_address,
        metadata={"org_code": clean_code, "approval_status": "PENDING_APPROVAL"},
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Organisation registration conflict.") from exc

    db.refresh(org)
    db.refresh(user)
    return org, user


def create_employee_account(
    db: Session,
    *,
    organisation_id: int,
    creator_user: User,
    full_name: str,
    password: str,
    email: str | None = None,
    phone: str | None = None,
    designation: str = "Coordinator",
    ip_address: str | None = None,
) -> tuple[User, EmployeeProfile]:
    """Create an organisation-owned employee with backend-generated globally unique ORGCODE-0001."""
    org = db.get(Organisation, organisation_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organisation not found.")
    if org.approval_status != "APPROVED":
        raise HTTPException(
            status_code=403,
            detail="Organisation must be APPROVED by an Admin before creating employee accounts.",
        )

    norm_email = normalize_email(email)
    norm_phone = normalize_phone(phone)
    if not norm_email and not norm_phone:
        raise HTTPException(
            status_code=400,
            detail="Employee requires at least an email address or phone number.",
        )

    try:
        validate_password_strength(password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if norm_email and db.scalar(select(User).where(User.email == norm_email)) is not None:
        raise HTTPException(status_code=409, detail="A user with this email already exists.")
    if norm_phone and db.scalar(select(User).where(User.phone == norm_phone)) is not None:
        raise HTTPException(status_code=409, detail="A user with this phone already exists.")

    roles = seed_roles_and_permissions(db)
    employee_code = allocate_next_employee_code(db, org.id)

    user = User(
        email=norm_email,
        phone=norm_phone,
        password_hash=hash_password(password),
        full_name=full_name.strip(),
        role_id=roles["employee"].id,
        is_active=True,
    )
    db.add(user)
    db.flush()

    db.add(
        OrganisationMembership(
            organisation_id=org.id,
            user_id=user.id,
            org_role="employee",
            is_active=True,
        )
    )
    profile = EmployeeProfile(
        user_id=user.id,
        organisation_id=org.id,
        employee_code=employee_code,
        designation=designation.strip() or "Coordinator",
        must_change_password=True,
        is_active=True,
        created_by_user_id=creator_user.id,
    )
    db.add(profile)
    record_audit(
        db,
        event_type="employee.created",
        actor_user=creator_user,
        organisation_id=org.id,
        target_type="employee",
        target_id=employee_code,
        ip_address=ip_address,
        metadata={"employee_code": employee_code, "user_id": user.id},
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Duplicate employee identifier or contact.") from exc

    db.refresh(user)
    db.refresh(profile)
    return user, profile


def _check_account_lockout(user: User, now: datetime) -> None:
    locked_until = ensure_utc(user.locked_until)
    if locked_until and locked_until > now:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Account temporarily locked due to repeated failed login attempts. Try again later.",
        )


def _handle_failed_password(db: Session, user: User, cfg: Settings, ip_address: str | None) -> None:
    now = utc_now()
    user.failed_login_attempts += 1
    if user.failed_login_attempts >= cfg.max_failed_logins:
        user.locked_until = now + timedelta(minutes=cfg.lockout_minutes)
    record_audit(
        db,
        event_type="auth.login_failed",
        actor_user=user,
        target_type="user",
        target_id=user.id,
        ip_address=ip_address,
        metadata={"attempts": user.failed_login_attempts},
    )
    db.commit()


def _handle_successful_password(db: Session, user: User, raw_password: str) -> None:
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = utc_now()
    if user.password_hash and password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(raw_password)
    db.flush()


def authenticate_admin(
    db: Session,
    *,
    email: str,
    password: str,
    ip_address: str | None = None,
    settings: Settings | None = None,
) -> User:
    """Authenticate Admin / Developer strictly via Email + Password."""
    cfg = settings or get_settings()
    norm_email = normalize_email(email)
    user = (
        db.scalar(
            select(User)
            .options(joinedload(User.role))
            .where(User.email == norm_email)
        )
        if norm_email
        else None
    )
    if user is None or user.role.code != "admin":
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is deactivated.")
    _check_account_lockout(user, utc_now())

    if not verify_password(password, user.password_hash):
        _handle_failed_password(db, user, cfg, ip_address)
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    _handle_successful_password(db, user, password)
    record_audit(
        db,
        event_type="auth.admin_login",
        actor_user=user,
        target_type="user",
        target_id=user.id,
        ip_address=ip_address,
    )
    db.commit()
    return user


def authenticate_organisation(
    db: Session,
    *,
    email: str,
    password: str,
    ip_address: str | None = None,
    settings: Settings | None = None,
) -> tuple[User, Organisation]:
    """Authenticate Organisation strictly via Email + Password."""
    cfg = settings or get_settings()
    norm_email = normalize_email(email)
    user = (
        db.scalar(
            select(User)
            .options(joinedload(User.role))
            .where(User.email == norm_email)
        )
        if norm_email
        else None
    )
    if user is None or user.role.code != "organisation":
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is deactivated.")
    _check_account_lockout(user, utc_now())

    if not verify_password(password, user.password_hash):
        _handle_failed_password(db, user, cfg, ip_address)
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    org, _ = get_user_organisation_context(db, user)
    if org is None:
        raise HTTPException(status_code=403, detail="No organisation is associated with this account.")
    if org.approval_status in {"REJECTED", "SUSPENDED"}:
        raise HTTPException(
            status_code=403,
            detail=f"Organisation access is blocked (status: {org.approval_status}).",
        )

    _handle_successful_password(db, user, password)
    record_audit(
        db,
        event_type="auth.organisation_login",
        actor_user=user,
        organisation_id=org.id,
        target_type="organisation",
        target_id=org.id,
        ip_address=ip_address,
        metadata={"approval_status": org.approval_status},
    )
    db.commit()
    return user, org


def authenticate_employee(
    db: Session,
    *,
    employee_code: str,
    password: str,
    ip_address: str | None = None,
    settings: Settings | None = None,
) -> tuple[User, EmployeeProfile, Organisation]:
    """Authenticate Employee strictly via globally unique Employee ID (ORGCODE-0001) + Password."""
    cfg = settings or get_settings()
    clean_code = employee_code.strip().upper()
    profile = db.scalar(
        select(EmployeeProfile)
        .options(
            joinedload(EmployeeProfile.user).joinedload(User.role),
            joinedload(EmployeeProfile.organisation),
        )
        .where(EmployeeProfile.employee_code == clean_code)
    )
    if profile is None or profile.user is None or profile.user.role.code != "employee":
        raise HTTPException(status_code=401, detail="Invalid Employee ID or password.")

    user = profile.user
    org = profile.organisation
    if not user.is_active or not profile.is_active:
        raise HTTPException(status_code=403, detail="Employee account is deactivated.")
    if org is None or org.approval_status != "APPROVED":
        raise HTTPException(status_code=403, detail="Organisation is not approved for employee access.")

    _check_account_lockout(user, utc_now())

    if not verify_password(password, user.password_hash):
        _handle_failed_password(db, user, cfg, ip_address)
        raise HTTPException(status_code=401, detail="Invalid Employee ID or password.")

    _handle_successful_password(db, user, password)
    record_audit(
        db,
        event_type="auth.employee_login",
        actor_user=user,
        organisation_id=org.id,
        target_type="employee",
        target_id=profile.employee_code,
        ip_address=ip_address,
    )
    db.commit()
    return user, profile, org


def request_otp_challenge(
    db: Session,
    *,
    destination: str,
    channel: str,
    purpose: str,
    invitation_id: int | None = None,
    requester_ip: str | None = None,
    otp_provider: OTPProvider | None = None,
    settings: Settings | None = None,
) -> OTPVerification:
    """Generate, hash, rate-limit, store, and dispatch a single-use OTP challenge."""
    cfg = settings or get_settings()
    if purpose not in {"bride_onboard", "groom_onboard", "guest_onboard", "otp_login"}:
        raise HTTPException(status_code=400, detail="Unsupported OTP purpose.")

    norm_dest = normalize_destination(destination, channel)
    now = utc_now()

    recent = db.scalars(
        select(OTPVerification)
        .where(
            OTPVerification.destination == norm_dest,
            OTPVerification.purpose == purpose,
            OTPVerification.created_at >= now - timedelta(hours=1),
        )
        .order_by(OTPVerification.created_at.desc())
    ).all()

    if len(recent) >= cfg.otp_max_requests_per_hour:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many OTP requests. Please wait before requesting another code.",
        )

    if recent and cfg.otp_resend_cooldown_seconds > 0:
        latest_created = ensure_utc(recent[0].created_at)
        assert latest_created is not None
        elapsed = (now - latest_created).total_seconds()
        if elapsed < cfg.otp_resend_cooldown_seconds:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Please wait before requesting a new OTP code.",
            )

    # Invalidate prior unconsumed OTPs for the same destination & purpose
    for old in recent:
        if old.consumed_at is None:
            old.consumed_at = now

    otp_code = generate_otp_code(6)
    otp_record = OTPVerification(
        purpose=purpose,
        channel=channel,
        destination=norm_dest,
        otp_hash=hash_otp_code(norm_dest, purpose, otp_code, cfg),
        invitation_id=invitation_id,
        attempts=0,
        max_attempts=cfg.otp_max_attempts,
        expires_at=now + timedelta(minutes=cfg.otp_expiry_minutes),
        requester_ip=requester_ip,
    )
    db.add(otp_record)
    db.flush()

    provider = otp_provider or get_otp_provider(cfg)
    provider.send_otp(
        channel=channel,
        destination=norm_dest,
        code=otp_code,
        purpose=purpose,
        expires_minutes=cfg.otp_expiry_minutes,
    )

    record_audit(
        db,
        event_type="auth.otp_requested",
        target_type="otp_verification",
        target_id=otp_record.id,
        ip_address=requester_ip,
        metadata={"channel": channel, "purpose": purpose},
    )
    db.commit()
    db.refresh(otp_record)
    return otp_record


def verify_otp_challenge(
    db: Session,
    *,
    destination: str,
    channel: str,
    purpose: str,
    otp_code: str,
    invitation_id: int | None = None,
    settings: Settings | None = None,
) -> OTPVerification:
    """Verify a hashed OTP code with expiry, attempt cap, and single-use consumption."""
    cfg = settings or get_settings()
    norm_dest = normalize_destination(destination, channel)
    now = utc_now()

    query = (
        select(OTPVerification)
        .where(
            OTPVerification.destination == norm_dest,
            OTPVerification.channel == channel,
            OTPVerification.purpose == purpose,
        )
        .order_by(OTPVerification.created_at.desc())
    )
    if invitation_id is not None:
        query = query.where(OTPVerification.invitation_id == invitation_id)

    record = db.scalars(query).first()
    if record is None:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP code.")
    if record.consumed_at is not None:
        raise HTTPException(status_code=400, detail="OTP code has already been used.")
    exp = ensure_utc(record.expires_at)
    if exp is None or exp <= now:
        raise HTTPException(status_code=400, detail="OTP code has expired.")
    if record.attempts >= record.max_attempts:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum OTP verification attempts exceeded. Request a new code.",
        )

    expected_hash = hash_otp_code(norm_dest, purpose, otp_code, cfg)
    if not constant_time_equals(expected_hash, record.otp_hash):
        record.attempts += 1
        db.commit()
        raise HTTPException(status_code=400, detail="Invalid OTP code.")

    record.consumed_at = now
    db.flush()
    return record


def authenticate_otp_login(
    db: Session,
    *,
    destination: str,
    channel: str,
    otp_code: str,
    ip_address: str | None = None,
    settings: Settings | None = None,
) -> User:
    """Returning OTP login for already-onboarded bride, groom, or guest accounts."""
    norm_dest = normalize_destination(destination, channel)
    verify_otp_challenge(
        db,
        destination=norm_dest,
        channel=channel,
        purpose="otp_login",
        otp_code=otp_code,
        settings=settings,
    )

    if channel == "email":
        user = db.scalar(select(User).options(joinedload(User.role)).where(User.email == norm_dest))
    else:
        variants = phone_variants(norm_dest)
        user = db.scalar(select(User).options(joinedload(User.role)).where(User.phone.in_(variants)))

    if user is None or user.role.code not in {"bride", "groom", "guest"}:
        db.commit()  # Keep OTP consumed
        raise HTTPException(
            status_code=401,
            detail="No eligible OTP account found. Please onboard with your wedding invitation first.",
        )
    if not user.is_active:
        db.commit()
        raise HTTPException(status_code=403, detail="Account is deactivated.")

    if channel == "email":
        user.email_verified = True
    else:
        user.phone_verified = True
    user.last_login_at = utc_now()
    record_audit(
        db,
        event_type="auth.otp_login",
        actor_user=user,
        target_type="user",
        target_id=user.id,
        ip_address=ip_address,
        metadata={"channel": channel},
    )
    db.commit()
    return user


def create_auth_session(
    db: Session,
    *,
    user: User,
    user_agent: str | None = None,
    ip_address: str | None = None,
    token_family_id: str | None = None,
    settings: Settings | None = None,
) -> tuple[str, int, str, AuthSession]:
    """Issue a short-lived Access JWT and create a DB-backed refresh session."""
    cfg = settings or get_settings()
    role_code = user.role.code if user.role else db.get(Role, user.role_id).code  # type: ignore[union-attr]
    org, _ = get_user_organisation_context(db, user)

    access_token, expires_in = create_access_token(
        user_id=user.id,
        role_code=role_code,
        token_version=user.token_version,
        organisation_id=org.id if org else None,
        settings=cfg,
    )
    raw_refresh = generate_secure_token(32)
    family_id = token_family_id or uuid.uuid4().hex
    session = AuthSession(
        user_id=user.id,
        token_family_id=family_id,
        refresh_token_hash=hash_secret_value(raw_refresh),
        user_agent=(user_agent or "")[:300] or None,
        ip_address=ip_address,
        expires_at=utc_now() + timedelta(days=cfg.refresh_token_days),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return access_token, expires_in, raw_refresh, session


def rotate_refresh_session(
    db: Session,
    *,
    raw_refresh_token: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
    settings: Settings | None = None,
) -> tuple[User, str, int, str]:
    """Validate and rotate a refresh token; revoke entire token family on reuse detection."""
    cfg = settings or get_settings()
    now = utc_now()
    token_hash = hash_secret_value(raw_refresh_token)
    session = db.scalar(
        select(AuthSession)
        .options(joinedload(AuthSession.user).joinedload(User.role))
        .where(AuthSession.refresh_token_hash == token_hash)
    )
    if session is None:
        raise HTTPException(status_code=401, detail="Invalid refresh session.")

    # Reuse detection: an already-revoked refresh token was presented again!
    if session.revoked_at is not None:
        family_sessions = db.scalars(
            select(AuthSession).where(
                AuthSession.token_family_id == session.token_family_id,
                AuthSession.revoked_at.is_(None),
            )
        ).all()
        for active in family_sessions:
            active.revoked_at = now
        record_audit(
            db,
            event_type="auth.refresh_reuse_detected",
            actor_user=session.user,
            target_type="auth_session",
            target_id=session.token_family_id,
            ip_address=ip_address,
        )
        db.commit()
        raise HTTPException(
            status_code=401,
            detail="Refresh token reuse detected. Session family revoked; please sign in again.",
        )

    exp = ensure_utc(session.expires_at)
    if exp is None or exp <= now:
        session.revoked_at = now
        db.commit()
        raise HTTPException(status_code=401, detail="Refresh session expired.")

    user = session.user
    if user is None or not user.is_active:
        session.revoked_at = now
        db.commit()
        raise HTTPException(status_code=403, detail="Account is deactivated.")

    # Rotate: issue replacement session linked to the same token family
    role_code = user.role.code
    org, _ = get_user_organisation_context(db, user)
    access_token, expires_in = create_access_token(
        user_id=user.id,
        role_code=role_code,
        token_version=user.token_version,
        organisation_id=org.id if org else None,
        settings=cfg,
    )
    new_raw_refresh = generate_secure_token(32)
    replacement = AuthSession(
        user_id=user.id,
        token_family_id=session.token_family_id,
        refresh_token_hash=hash_secret_value(new_raw_refresh),
        user_agent=(user_agent or "")[:300] or None,
        ip_address=ip_address,
        expires_at=now + timedelta(days=cfg.refresh_token_days),
    )
    db.add(replacement)
    db.flush()

    session.revoked_at = now
    session.replaced_by_session_id = replacement.id
    db.commit()
    return user, access_token, expires_in, new_raw_refresh


def revoke_all_user_sessions(db: Session, user: User) -> None:
    """Invalidate all active refresh sessions AND bump token_version to revoke active access JWTs."""
    now = utc_now()
    user.token_version += 1
    active_sessions = db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
        )
    ).all()
    for sess in active_sessions:
        sess.revoked_at = now
    db.flush()


def logout_session(
    db: Session,
    *,
    raw_refresh_token: str | None = None,
    user: User | None = None,
    revoke_all: bool = False,
    ip_address: str | None = None,
) -> None:
    """Revoke the current refresh session (or all sessions for the user)."""
    now = utc_now()
    if revoke_all and user is not None:
        revoke_all_user_sessions(db, user)
    elif raw_refresh_token:
        sess = db.scalar(
            select(AuthSession).where(
                AuthSession.refresh_token_hash == hash_secret_value(raw_refresh_token)
            )
        )
        if sess is not None and sess.revoked_at is None:
            sess.revoked_at = now
            if user is None:
                user = db.get(User, sess.user_id)
    if user is not None:
        # Bump token_version when explicitly logging out with access token so immediate JWT reuse fails
        user.token_version += 1
        record_audit(
            db,
            event_type="auth.logout",
            actor_user=user,
            target_type="user",
            target_id=user.id,
            ip_address=ip_address,
            metadata={"revoke_all": revoke_all},
        )
    db.commit()


def get_user_from_access_token(
    db: Session,
    token: str,
    settings: Settings | None = None,
) -> User:
    """Validate an access JWT and load the active User verifying token_version."""
    cfg = settings or get_settings()
    try:
        payload = decode_access_token(token, cfg)
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=401, detail="Access token expired.") from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid access token.") from exc

    try:
        user_id = int(payload["sub"])
        token_version = int(payload["tv"])
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=401, detail="Malformed access token.") from exc

    user = db.scalar(select(User).options(joinedload(User.role)).where(User.id == user_id))
    if user is None:
        raise HTTPException(status_code=401, detail="Authenticated user no longer exists.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is deactivated.")
    if user.token_version != token_version:
        raise HTTPException(status_code=401, detail="Session has been invalidated. Please sign in again.")
    return user
