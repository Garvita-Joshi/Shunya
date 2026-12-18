"""FastAPI router for Phase C2.2 Core Authentication (/api/v1/auth/*)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.database import get_db
from backend.core.security import clear_refresh_cookie, set_refresh_cookie
from backend.schemas.auth import (
    AdminLoginRequest,
    EmployeeLoginRequest,
    InvitationOnboardRequest,
    InvitationValidateRequest,
    LogoutRequest,
    OTPLoginPayload,
    OTPRequestPayload,
    OrganisationLoginRequest,
    OrganisationRegisterRequest,
    PasswordChangePayload,
    PasswordResetConfirmPayload,
    PasswordResetRequestPayload,
)
from backend.services.invitation_service import (
    complete_couple_onboarding,
    complete_guest_onboarding,
    validate_invitation_code,
)
from backend.services.recovery_service import (
    change_own_password,
    confirm_password_reset,
    request_public_password_reset,
)
from backend.services.auth_service import (
    authenticate_admin,
    authenticate_employee,
    authenticate_organisation,
    authenticate_otp_login,
    create_auth_session,
    get_user_from_access_token,
    logout_session,
    normalize_destination,
    phone_variants,
    register_organisation,
    request_otp_challenge,
    rotate_refresh_session,
    serialize_user_profile,
)
from backend.services.otp_provider import get_latest_dev_otp

router = APIRouter(prefix="/api/v1/auth", tags=["Auth v1"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _extract_bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
        return parts[1].strip()
    return None


@router.post("/admin/login")
def admin_login(
    payload: AdminLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cfg = get_settings()
    user = authenticate_admin(
        db,
        email=payload.email,
        password=payload.password,
        ip_address=_client_ip(request),
        settings=cfg,
    )
    access_token, expires_in, raw_refresh, _ = create_auth_session(
        db,
        user=user,
        user_agent=request.headers.get("user-agent"),
        ip_address=_client_ip(request),
        settings=cfg,
    )
    set_refresh_cookie(response, raw_refresh, cfg)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "user": serialize_user_profile(db, user),
    }


@router.post("/organisation/register", status_code=201)
def organisation_register(
    payload: OrganisationRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    org, user = register_organisation(
        db,
        name=payload.name,
        org_code=payload.org_code,
        owner_name=payload.owner_name,
        email=payload.email,
        password=payload.password,
        city=payload.city,
        contact_phone=payload.contact_phone,
        ip_address=_client_ip(request),
    )
    return {
        "message": "Organisation registered and awaiting Admin approval.",
        "organisation": {
            "id": org.id,
            "name": org.name,
            "org_code": org.org_code,
            "city": org.city,
            "approval_status": org.approval_status,
        },
        "user": serialize_user_profile(db, user),
    }


@router.post("/organisation/login")
def organisation_login(
    payload: OrganisationLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cfg = get_settings()
    user, org = authenticate_organisation(
        db,
        email=payload.email,
        password=payload.password,
        ip_address=_client_ip(request),
        settings=cfg,
    )
    access_token, expires_in, raw_refresh, _ = create_auth_session(
        db,
        user=user,
        user_agent=request.headers.get("user-agent"),
        ip_address=_client_ip(request),
        settings=cfg,
    )
    set_refresh_cookie(response, raw_refresh, cfg)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "approval_status": org.approval_status,
        "user": serialize_user_profile(db, user),
    }


@router.post("/employee/login")
def employee_login(
    payload: EmployeeLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cfg = get_settings()
    user, profile, _ = authenticate_employee(
        db,
        employee_code=payload.employee_code,
        password=payload.password,
        ip_address=_client_ip(request),
        settings=cfg,
    )
    access_token, expires_in, raw_refresh, _ = create_auth_session(
        db,
        user=user,
        user_agent=request.headers.get("user-agent"),
        ip_address=_client_ip(request),
        settings=cfg,
    )
    set_refresh_cookie(response, raw_refresh, cfg)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "must_change_password": profile.must_change_password,
        "user": serialize_user_profile(db, user),
    }


@router.post("/otp/request")
def otp_request(
    payload: OTPRequestPayload,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cfg = get_settings()
    # Onboarding purposes require a valid invitation; otp_login is for returning accounts.
    invitation_id: int | None = None
    if payload.purpose in {"bride_onboard", "groom_onboard", "guest_onboard"}:
        from backend.services.invitation_service import resolve_pending_invitation_for_otp

        inv = resolve_pending_invitation_for_otp(
            db,
            access_code=payload.access_code or "",
            destination=payload.destination,
            channel=payload.channel,
            purpose=payload.purpose,
        )
        invitation_id = inv.id

    request_otp_challenge(
        db,
        destination=payload.destination,
        channel=payload.channel,
        purpose=payload.purpose,
        invitation_id=invitation_id,
        requester_ip=_client_ip(request),
        settings=cfg,
    )
    # Never expose OTP value in API response
    return {
        "message": "OTP dispatched if the request is eligible.",
        "expires_in_minutes": cfg.otp_expiry_minutes,
    }


@router.get("/dev-otp/latest")
def get_dev_latest_otp(
    destination: str,
    channel: str = "sms",
) -> dict[str, Any]:
    """Development-only helper returning the latest console-dispatched OTP for browser testing."""
    cfg = get_settings()
    if cfg.app_env != "development" or cfg.otp_provider.lower() != "console":
        raise HTTPException(status_code=404, detail="Not available.")
    norm_dest = normalize_destination(destination, channel)
    candidates = phone_variants(norm_dest) if channel == "sms" else [norm_dest]
    rec = get_latest_dev_otp(candidates, channel=channel)
    if rec is None:
        return {"available": False}
    return {
        "available": True,
        "channel": rec.channel,
        "destination": rec.destination,
        "purpose": rec.purpose,
        "code": rec.code,
        "expires_minutes": rec.expires_minutes,
    }


@router.post("/otp/login")
def otp_login(
    payload: OTPLoginPayload,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cfg = get_settings()
    user = authenticate_otp_login(
        db,
        destination=payload.destination,
        channel=payload.channel,
        otp_code=payload.otp_code,
        ip_address=_client_ip(request),
        settings=cfg,
    )
    access_token, expires_in, raw_refresh, _ = create_auth_session(
        db,
        user=user,
        user_agent=request.headers.get("user-agent"),
        ip_address=_client_ip(request),
        settings=cfg,
    )
    set_refresh_cookie(response, raw_refresh, cfg)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "user": serialize_user_profile(db, user),
    }


@router.post("/refresh")
def refresh_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cfg = get_settings()
    raw_refresh = request.cookies.get(cfg.refresh_cookie_name)
    if not raw_refresh:
        raise HTTPException(status_code=401, detail="Refresh cookie missing.")
    try:
        user, access_token, expires_in, new_raw_refresh = rotate_refresh_session(
            db,
            raw_refresh_token=raw_refresh,
            user_agent=request.headers.get("user-agent"),
            ip_address=_client_ip(request),
            settings=cfg,
        )
    except HTTPException:
        clear_refresh_cookie(response, cfg)
        raise

    set_refresh_cookie(response, new_raw_refresh, cfg)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "user": serialize_user_profile(db, user),
    }


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    payload: LogoutRequest | None = None,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cfg = get_settings()
    raw_refresh = request.cookies.get(cfg.refresh_cookie_name)
    token = _extract_bearer_token(authorization)
    user = None
    if token:
        try:
            user = get_user_from_access_token(db, token, cfg)
        except HTTPException:
            user = None

    logout_session(
        db,
        raw_refresh_token=raw_refresh,
        user=user,
        revoke_all=bool(payload.revoke_all) if payload else False,
        ip_address=_client_ip(request),
    )
    clear_refresh_cookie(response, cfg)
    return {"message": "Signed out successfully."}


@router.get("/me")
def get_me(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    token = _extract_bearer_token(authorization)
    if not token:
        raise HTTPException(status_code=401, detail="Missing bearer access token.")
    user = get_user_from_access_token(db, token, get_settings())
    return {"user": serialize_user_profile(db, user)}


@router.post("/invitations/validate")
def invitations_validate(
    payload: InvitationValidateRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return validate_invitation_code(db, access_code=payload.access_code)


@router.post("/couple/onboard")
def couple_onboard(
    payload: InvitationOnboardRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cfg = get_settings()
    user, membership, _ = complete_couple_onboarding(
        db,
        access_code=payload.access_code,
        destination=payload.destination,
        channel=payload.channel,
        otp_code=payload.otp_code,
        full_name=payload.full_name,
        ip_address=_client_ip(request),
        settings=cfg,
    )
    access_token, expires_in, raw_refresh, _ = create_auth_session(
        db,
        user=user,
        user_agent=request.headers.get("user-agent"),
        ip_address=_client_ip(request),
        settings=cfg,
    )
    set_refresh_cookie(response, raw_refresh, cfg)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "wedding_id": membership.wedding_id,
        "member_role": membership.member_role,
        "user": serialize_user_profile(db, user),
    }


@router.post("/guest/onboard")
def guest_onboard(
    payload: InvitationOnboardRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cfg = get_settings()
    user, membership, _ = complete_guest_onboarding(
        db,
        access_code=payload.access_code,
        destination=payload.destination,
        channel=payload.channel,
        otp_code=payload.otp_code,
        full_name=payload.full_name,
        ip_address=_client_ip(request),
        settings=cfg,
    )
    access_token, expires_in, raw_refresh, _ = create_auth_session(
        db,
        user=user,
        user_agent=request.headers.get("user-agent"),
        ip_address=_client_ip(request),
        settings=cfg,
    )
    set_refresh_cookie(response, raw_refresh, cfg)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "wedding_id": membership.wedding_id,
        "solver_guest_id": membership.solver_guest_id,
        "user": serialize_user_profile(db, user),
    }


@router.post("/password-reset/request")
def password_reset_request(
    payload: PasswordResetRequestPayload,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    request_public_password_reset(
        db,
        email=payload.email,
        requester_ip=_client_ip(request),
        settings=get_settings(),
    )
    # Generic response prevents email/role enumeration
    return {
        "message": "If an eligible Admin or Organisation account exists for that email, a reset link has been sent."
    }


@router.post("/password-reset/confirm")
def password_reset_confirm(
    payload: PasswordResetConfirmPayload,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    confirm_password_reset(
        db,
        token=payload.token,
        new_password=payload.new_password,
        ip_address=_client_ip(request),
    )
    clear_refresh_cookie(response, get_settings())
    return {"message": "Password reset successfully. Please sign in with your new password."}


@router.post("/password/change")
def password_change(
    payload: PasswordChangePayload,
    request: Request,
    response: Response,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cfg = get_settings()
    token = _extract_bearer_token(authorization)
    if not token:
        raise HTTPException(status_code=401, detail="Missing bearer access token.")
    user = get_user_from_access_token(db, token, cfg)
    user = change_own_password(
        db,
        user=user,
        current_password=payload.current_password,
        new_password=payload.new_password,
        ip_address=_client_ip(request),
    )
    # Issue a fresh session immediately after password change
    access_token, expires_in, raw_refresh, _ = create_auth_session(
        db,
        user=user,
        user_agent=request.headers.get("user-agent"),
        ip_address=_client_ip(request),
        settings=cfg,
    )
    set_refresh_cookie(response, raw_refresh, cfg)
    return {
        "message": "Password changed successfully.",
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "user": serialize_user_profile(db, user),
    }
