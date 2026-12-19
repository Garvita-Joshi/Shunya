"""FastAPI router for Phase C2.2 Core Authentication (/api/v1/auth/*)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.database import get_db
from backend.core.rate_limit import (
    enforce_auth_login_rate_limit,
    enforce_auth_register_rate_limit,
    enforce_password_reset_rate_limit,
)
from backend.core.security import clear_refresh_cookie, set_refresh_cookie
from backend.schemas.auth import (
    CoupleRegisterRequest,
    EmployeeLoginRequest,
    InvitationOnboardRequest,
    InvitationValidateRequest,
    LogoutRequest,
    MemberLoginRequest,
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
    authenticate_employee,
    authenticate_member_login,
    authenticate_organisation,
    create_auth_session,
    get_user_from_access_token,
    logout_session,
    register_couple,
    register_organisation,
    rotate_refresh_session,
    serialize_user_profile,
)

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


@router.post("/organisation/register", status_code=201)
def organisation_register(
    payload: OrganisationRegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_auth_register_rate_limit(request, route_key="org_register")
    cfg = get_settings()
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
    access_token, expires_in, raw_refresh, _ = create_auth_session(
        db,
        user=user,
        user_agent=request.headers.get("user-agent"),
        ip_address=_client_ip(request),
        settings=cfg,
    )
    set_refresh_cookie(response, raw_refresh, cfg)
    return {
        "message": "Organisation account created.",
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "approval_status": org.approval_status,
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
    enforce_auth_login_rate_limit(request, route_key="org_login", identifier=payload.email)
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
    enforce_auth_login_rate_limit(request, route_key="emp_login", identifier=payload.employee_code)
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


@router.post("/couple/register", status_code=201)
def couple_register(
    payload: CoupleRegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_auth_register_rate_limit(request, route_key="couple_register")
    cfg = get_settings()
    if payload.access_code and payload.access_code.strip():
        user, membership, _ = complete_couple_onboarding(
            db,
            access_code=payload.access_code,
            destination=payload.email,
            channel="email",
            password=payload.password,
            full_name=payload.full_name,
            ip_address=_client_ip(request),
            settings=cfg,
        )
    else:
        user, membership = register_couple(
            db,
            role=payload.role,
            full_name=payload.full_name,
            email=payload.email,
            password=payload.password,
            wedding_title=payload.wedding_title,
            couple_names=payload.couple_names,
            ip_address=_client_ip(request),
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


@router.post("/couple/login")
def couple_login(
    payload: MemberLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_auth_login_rate_limit(request, route_key="couple_login", identifier=payload.identifier)
    cfg = get_settings()
    user = authenticate_member_login(
        db,
        identifier=payload.identifier,
        password=payload.password,
        allowed_roles={"bride", "groom"},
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


@router.post("/guest/login")
def guest_login(
    payload: MemberLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_auth_login_rate_limit(request, route_key="guest_login", identifier=payload.identifier)
    cfg = get_settings()
    user = authenticate_member_login(
        db,
        identifier=payload.identifier,
        password=payload.password,
        allowed_roles={"guest"},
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
    enforce_auth_login_rate_limit(request, route_key="refresh")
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
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_auth_login_rate_limit(request, route_key="invite_validate", identifier=payload.access_code)
    return validate_invitation_code(db, access_code=payload.access_code)


@router.post("/couple/onboard")
def couple_onboard(
    payload: InvitationOnboardRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enforce_auth_register_rate_limit(request, route_key="couple_onboard")
    cfg = get_settings()
    user, membership, _ = complete_couple_onboarding(
        db,
        access_code=payload.access_code,
        destination=payload.destination,
        channel=payload.channel,
        password=payload.password,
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
    enforce_auth_register_rate_limit(request, route_key="guest_onboard")
    cfg = get_settings()
    user, membership, _ = complete_guest_onboarding(
        db,
        access_code=payload.access_code,
        destination=payload.destination,
        channel=payload.channel,
        password=payload.password,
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
    enforce_password_reset_rate_limit(request, route_key="request")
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
    enforce_password_reset_rate_limit(request, route_key="confirm")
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
    enforce_auth_login_rate_limit(request, route_key="password_change")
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
