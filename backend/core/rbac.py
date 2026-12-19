"""Backend-enforced RBAC dependencies, org-approval checks, and multi-tenant resource guards (Phase C3)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.database import get_db
from backend.models import (
    EmployeeAssignment,
    EmployeeProfile,
    Organisation,
    User,
    Wedding,
    WeddingMembership,
)
from backend.services.auth_service import (
    get_user_from_access_token,
    get_user_organisation_context,
    get_user_permissions,
)


@dataclass(frozen=True)
class AuthContext:
    """Verified server-side authentication and tenancy context for the current request."""

    user: User
    role_code: str
    permissions: frozenset[str]
    organisation: Organisation | None
    org_role: str | None
    employee_profile: EmployeeProfile | None

    @property
    def organisation_id(self) -> int | None:
        return self.organisation.id if self.organisation else None

    def has_permission(self, permission_code: str) -> bool:
        return "platform:all" in self.permissions or permission_code in self.permissions


def _extract_bearer(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(status_code=401, detail="Authentication required.")
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(status_code=401, detail="Invalid Authorization header format.")
    return parts[1].strip()


def get_current_auth_context(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> AuthContext:
    """Resolve authenticated User + role + permissions + organisation context strictly on backend."""
    token = _extract_bearer(authorization)
    user = get_user_from_access_token(db, token, get_settings())
    role_code = user.role.code
    perms = frozenset(get_user_permissions(db, user))
    org, org_role = get_user_organisation_context(db, user)
    emp = db.scalar(select(EmployeeProfile).where(EmployeeProfile.user_id == user.id))

    if role_code == "employee" and (emp is None or not emp.is_active):
        raise HTTPException(status_code=403, detail="Employee profile is inactive.")

    return AuthContext(
        user=user,
        role_code=role_code,
        permissions=perms,
        organisation=org,
        org_role=org_role,
        employee_profile=emp,
    )


def resolve_token_auth_context(db: Session, token: str) -> AuthContext:
    """Resolve an AuthContext directly from a raw Bearer token (used by WebSocket handshakes)."""
    user = get_user_from_access_token(db, token, get_settings())
    role_code = user.role.code
    perms = frozenset(get_user_permissions(db, user))
    org, org_role = get_user_organisation_context(db, user)
    emp = db.scalar(select(EmployeeProfile).where(EmployeeProfile.user_id == user.id))

    if role_code == "employee" and (emp is None or not emp.is_active):
        raise HTTPException(status_code=403, detail="Employee profile is inactive.")
    if role_code in {"organisation", "employee"} and org is not None and org.approval_status in {"REJECTED", "SUSPENDED"}:
        raise HTTPException(status_code=403, detail="Organisation access is blocked.")

    return AuthContext(
        user=user,
        role_code=role_code,
        permissions=perms,
        organisation=org,
        org_role=org_role,
        employee_profile=emp,
    )


def require_planner_context(
    ctx: AuthContext = Depends(get_current_auth_context),
) -> AuthContext:
    """Require an authenticated user allowed to run private solver/reallocation/job workflows."""
    if ctx.role_code not in {"admin", "organisation", "employee", "bride", "groom"}:
        raise HTTPException(
            status_code=403,
            detail="Planner, organisation, staff, or couple authentication required.",
        )
    if ctx.role_code in {"organisation", "employee"}:
        if ctx.organisation is None:
            raise HTTPException(status_code=403, detail="No organisation associated with account.")
        if ctx.organisation.approval_status in {"REJECTED", "SUSPENDED"}:
            raise HTTPException(
                status_code=403,
                detail=f"Organisation '{ctx.organisation.org_code}' access is '{ctx.organisation.approval_status}'.",
            )
    return ctx


def require_runtime_operator(
    ctx: AuthContext = Depends(get_current_auth_context),
) -> AuthContext:
    """Require an authenticated operator (admin, organisation, or staff) for runtime/cache endpoints."""
    if ctx.role_code not in {"admin", "organisation", "employee"}:
        raise HTTPException(
            status_code=403,
            detail="Runtime telemetry and cache controls require admin, organisation, or staff access.",
        )
    if ctx.role_code in {"organisation", "employee"}:
        if ctx.organisation is None:
            raise HTTPException(status_code=403, detail="No organisation associated with account.")
        if ctx.organisation.approval_status in {"REJECTED", "SUSPENDED"}:
            raise HTTPException(
                status_code=403,
                detail=f"Organisation '{ctx.organisation.org_code}' access is '{ctx.organisation.approval_status}'.",
            )
    return ctx


def require_roles(*allowed_roles: str) -> Callable[..., AuthContext]:
    """FastAPI dependency enforcing that the authenticated user has one of the allowed roles."""

    def _dependency(ctx: AuthContext = Depends(get_current_auth_context)) -> AuthContext:
        if ctx.role_code not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail=f"Access denied. Required role: {', '.join(allowed_roles)}.",
            )
        return ctx

    return _dependency


def require_permissions(*required_permissions: str) -> Callable[..., AuthContext]:
    """FastAPI dependency enforcing granular backend permission checks."""

    def _dependency(ctx: AuthContext = Depends(get_current_auth_context)) -> AuthContext:
        missing = [perm for perm in required_permissions if not ctx.has_permission(perm)]
        if missing:
            raise HTTPException(
                status_code=403,
                detail=f"Missing required permission(s): {', '.join(missing)}.",
            )
        return ctx

    return _dependency


def require_approved_organisation(
    ctx: AuthContext = Depends(get_current_auth_context),
) -> AuthContext:
    """Ensure an organisation or employee belongs to an active non-suspended organisation."""
    if ctx.role_code not in {"organisation", "employee"}:
        raise HTTPException(status_code=403, detail="Organisation access required.")
    if ctx.organisation is None:
        raise HTTPException(status_code=403, detail="No organisation associated with account.")
    if ctx.organisation.approval_status in {"REJECTED", "SUSPENDED"}:
        raise HTTPException(
            status_code=403,
            detail=f"Organisation '{ctx.organisation.org_code}' access is '{ctx.organisation.approval_status}'.",
        )
    return ctx


def assert_org_ownership(ctx: AuthContext, organisation_id: int) -> None:
    """Enforce strict organisation-level data isolation (prevents cross-org IDOR)."""
    if ctx.organisation is None or ctx.organisation.id != organisation_id:
        raise HTTPException(status_code=403, detail="Cross-organisation access is forbidden.")
    if ctx.organisation.approval_status in {"REJECTED", "SUSPENDED"}:
        raise HTTPException(status_code=403, detail="Organisation access is blocked.")


def assert_wedding_access(
    db: Session,
    ctx: AuthContext,
    wedding_id: int,
    *,
    allow_employee: bool = True,
    allow_couple: bool = True,
    allow_guest: bool = False,
) -> Wedding:
    """Load a wedding and enforce strict role-, organisation-, assignment-, or membership-scoped access."""
    wedding = db.get(Wedding, wedding_id)
    if wedding is None:
        raise HTTPException(status_code=404, detail="Wedding not found.")

    if ctx.role_code == "admin":
        return wedding

    if ctx.role_code == "organisation":
        assert_org_ownership(ctx, wedding.organisation_id)
        return wedding

    if ctx.role_code == "employee":
        if not allow_employee:
            raise HTTPException(status_code=403, detail="Employees are not permitted to perform this action.")
        assert_org_ownership(ctx, wedding.organisation_id)
        assigned = db.scalar(
            select(EmployeeAssignment).where(
                EmployeeAssignment.employee_user_id == ctx.user.id,
                EmployeeAssignment.wedding_id == wedding.id,
                EmployeeAssignment.organisation_id == wedding.organisation_id,
            )
        )
        if assigned is None:
            raise HTTPException(
                status_code=403,
                detail="Access denied: you are not assigned to this wedding.",
            )
        return wedding

    if ctx.role_code in {"bride", "groom"}:
        if not allow_couple:
            raise HTTPException(status_code=403, detail="Couple access is not permitted for this action.")
        membership = db.scalar(
            select(WeddingMembership).where(
                WeddingMembership.wedding_id == wedding.id,
                WeddingMembership.user_id == ctx.user.id,
                WeddingMembership.member_role == ctx.role_code,
                WeddingMembership.is_active.is_(True),
            )
        )
        if membership is None:
            raise HTTPException(
                status_code=403,
                detail="Access denied: you do not have verified membership for this wedding.",
            )
        return wedding

    if ctx.role_code == "guest":
        if not allow_guest:
            raise HTTPException(status_code=403, detail="Guests are not permitted to access this resource.")
        membership = db.scalar(
            select(WeddingMembership).where(
                WeddingMembership.wedding_id == wedding.id,
                WeddingMembership.user_id == ctx.user.id,
                WeddingMembership.member_role == "guest",
                WeddingMembership.is_active.is_(True),
            )
        )
        if membership is None:
            raise HTTPException(
                status_code=403,
                detail="Access denied: you are not an invited guest of this wedding.",
            )
        return wedding

    raise HTTPException(status_code=403, detail="Access denied.")


SELF_MANAGED_ORG_CODE = "SELFCOUPLE"


def is_self_managed_wedding(db: Session, wedding: Wedding) -> bool:
    """Return True if this wedding belongs to a standalone couple without a wedding organisation."""
    org = db.get(Organisation, wedding.organisation_id)
    return org is not None and org.org_code == SELF_MANAGED_ORG_CODE


def assert_wedding_planner_access(
    db: Session,
    ctx: AuthContext,
    wedding_id: int,
    *,
    allow_employee: bool = True,
) -> Wedding:
    """Authorise wedding management & seating solver actions.

    Permits:
    - Admin
    - Approved Organisation owning the wedding
    - Assigned Employee of an approved Organisation (when allow_employee=True)
    - Standalone Bride / Groom with active membership on a self-managed (SELFCOUPLE) wedding
    """
    if ctx.role_code == "admin":
        return assert_wedding_access(db, ctx, wedding_id, allow_employee=True, allow_couple=True)

    if ctx.role_code in {"organisation", "employee"}:
        if ctx.organisation is None:
            raise HTTPException(status_code=403, detail="No organisation associated with account.")
        if ctx.organisation.approval_status in {"REJECTED", "SUSPENDED"}:
            raise HTTPException(
                status_code=403,
                detail=f"Organisation access blocked (status: {ctx.organisation.approval_status}).",
            )
        return assert_wedding_access(
            db, ctx, wedding_id, allow_employee=allow_employee, allow_couple=False
        )

    if ctx.role_code in {"bride", "groom"}:
        wedding = assert_wedding_access(
            db, ctx, wedding_id, allow_employee=False, allow_couple=True
        )
        if not is_self_managed_wedding(db, wedding):
            raise HTTPException(
                status_code=403,
                detail=(
                    "This wedding is managed by a wedding organisation. "
                    "Submit a request or contact your planning team."
                ),
            )
        return wedding

    raise HTTPException(status_code=403, detail="Wedding planner access required.")
