"""Protected RBAC API routes for Admin, Organisation, Employee, Bride/Groom, and Guest (/api/v1/*)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from backend.core.config import get_settings
from backend.core.database import get_db
from backend.core.rbac import (
    AuthContext,
    assert_org_ownership,
    assert_wedding_access,
    require_approved_organisation,
    require_permissions,
    require_roles,
)
from backend.models import (
    AuditLog,
    EmployeeAssignment,
    EmployeeProfile,
    GuestProfile,
    Invitation,
    Notification,
    Organisation,
    PlatformSetting,
    SeatingPreference,
    SupportTicket,
    User,
    Wedding,
    WeddingAnnouncement,
    WeddingFunction,
    WeddingMembership,
    WeddingTask,
)
from backend.schemas.platform_v1 import (
    AdminOrganisationUpdateRequest,
    CreateCoupleGuestInviteRequest,
    CreateEmployeeAssignmentRequest,
    CreateEmployeeRequest,
    CreateFunctionRequest,
    CreateGuestProfileRequest,
    CreateInvitationRequest,
    CreateWeddingRequest,
    GuestRSVPUpdateRequest,
    OrganisationDecisionRequest,
    PlatformSettingsUpdateRequest,
    UserStatusRequest,
)
from backend.services.audit_service import record_audit
from backend.services.notification_service import (
    get_org_owner_user_ids,
    notify_user,
    notify_users,
    notify_wedding_audience,
)
from backend.services.auth_service import (
    create_employee_account,
    ensure_utc,
    normalize_email,
    normalize_phone,
)
from backend.services.invitation_service import (
    create_invitation,
    regenerate_invitation,
    revoke_invitation,
)
from backend.services.recovery_service import (
    initiate_employee_password_reset,
    set_user_active_status,
    update_organisation_approval,
)

router = APIRouter(prefix="/api/v1", tags=["Platform RBAC v1"])


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _serialize_wedding(w: Wedding) -> dict[str, Any]:
    return {
        "id": w.id,
        "organisation_id": w.organisation_id,
        "title": w.title,
        "couple_names": w.couple_names,
        "city": w.city,
        "venue": w.venue,
        "start_date": w.start_date,
        "end_date": w.end_date,
        "status": w.status,
        "progress_pct": w.progress_pct,
    }


def _serialize_invitation(inv: Invitation) -> dict[str, Any]:
    return {
        "id": inv.id,
        "wedding_id": inv.wedding_id,
        "invite_type": inv.invite_type,
        "intended_name": inv.intended_name,
        "intended_email": inv.intended_email,
        "intended_phone": inv.intended_phone,
        "code_prefix": inv.code_prefix,
        "status": inv.status,
        "expires_at": ensure_utc(inv.expires_at).isoformat() if inv.expires_at else None,
        "used_at": ensure_utc(inv.used_at).isoformat() if inv.used_at else None,
        "revoked_at": ensure_utc(inv.revoked_at).isoformat() if inv.revoked_at else None,
    }


# ---------------------------------------------------------------------------
# 1. ADMIN / DEVELOPER ROUTES (/api/v1/admin/*)
# ---------------------------------------------------------------------------


DEFAULT_PLATFORM_SETTINGS: list[tuple[str, str, str]] = [
    ("platform_name", "Shunya Wedding Platform", "Display title across Shunya portals"),
    ("support_email", "support@shunya.in", "Platform escalation contact email"),
    ("default_invitation_expiry_hours", "72", "Default expiry window for new wedding invitations"),
    ("allow_organisation_self_registration", "true", "Allow new organisations to apply for Admin approval"),
]


def _ensure_default_settings(db: Session) -> list[PlatformSetting]:
    existing = {s.key: s for s in db.scalars(select(PlatformSetting)).all()}
    changed = False
    for key, val, desc in DEFAULT_PLATFORM_SETTINGS:
        if key not in existing:
            row = PlatformSetting(key=key, value=val, description=desc)
            db.add(row)
            existing[key] = row
            changed = True
    if changed:
        db.commit()
    return sorted(existing.values(), key=lambda x: x.key)


@router.get("/admin/overview")
def admin_overview(
    ctx: AuthContext = Depends(require_permissions("orgs:read_all", "weddings:read_all")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    orgs = db.scalars(select(Organisation).order_by(Organisation.created_at.desc())).all()
    org_map = {o.id: o for o in orgs}
    weddings = db.scalars(select(Wedding).order_by(Wedding.created_at.desc())).all()
    users = db.scalars(select(User).options(joinedload(User.role)).order_by(User.created_at.desc())).all()
    employees = db.scalars(select(EmployeeProfile)).all()
    tickets = db.scalars(select(SupportTicket)).all()
    tasks = db.scalars(select(WeddingTask)).all()
    audits = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(40)).all()
    settings_rows = _ensure_default_settings(db)

    role_counts: dict[str, int] = {}
    for u in users:
        rc = u.role.code if u.role else "unknown"
        role_counts[rc] = role_counts.get(rc, 0) + 1

    return {
        "metrics": {
            "total_organisations": len(orgs),
            "pending_organisations": sum(1 for o in orgs if o.approval_status == "PENDING_APPROVAL"),
            "approved_organisations": sum(1 for o in orgs if o.approval_status == "APPROVED"),
            "rejected_organisations": sum(1 for o in orgs if o.approval_status == "REJECTED"),
            "suspended_organisations": sum(1 for o in orgs if o.approval_status == "SUSPENDED"),
            "total_weddings": len(weddings),
            "upcoming_weddings": sum(1 for w in weddings if w.status == "upcoming"),
            "ongoing_weddings": sum(1 for w in weddings if w.status == "ongoing"),
            "completed_weddings": sum(1 for w in weddings if w.status == "completed"),
            "total_users": len(users),
            "active_users": sum(1 for u in users if u.is_active),
            "total_employees": len(employees),
            "active_employees": sum(1 for e in employees if e.is_active),
            "total_tickets": len(tickets),
            "open_tickets": sum(1 for t in tickets if t.status != "resolved"),
            "resolved_tickets": sum(1 for t in tickets if t.status == "resolved"),
            "total_tasks": len(tasks),
            "pending_tasks": sum(1 for tk in tasks if tk.status != "completed"),
        },
        "analytics": {
            "users_by_role": role_counts,
            "weddings_by_status": {
                "upcoming": sum(1 for w in weddings if w.status == "upcoming"),
                "ongoing": sum(1 for w in weddings if w.status == "ongoing"),
                "completed": sum(1 for w in weddings if w.status == "completed"),
            },
            "tickets_by_status": {
                "open": sum(1 for t in tickets if t.status == "open"),
                "in_progress": sum(1 for t in tickets if t.status == "in_progress"),
                "resolved": sum(1 for t in tickets if t.status == "resolved"),
            },
        },
        "organisations": [
            {
                "id": o.id,
                "name": o.name,
                "org_code": o.org_code,
                "city": o.city,
                "plan": o.plan,
                "contact_email": o.contact_email,
                "contact_phone": o.contact_phone,
                "approval_status": o.approval_status,
                "employee_seq": o.employee_seq,
                "rejection_reason": o.rejection_reason,
                "created_at": ensure_utc(o.created_at).isoformat() if o.created_at else None,
            }
            for o in orgs
        ],
        "weddings": [
            {
                **_serialize_wedding(w),
                "organisation_name": org_map[w.organisation_id].name if w.organisation_id in org_map else "",
                "org_code": org_map[w.organisation_id].org_code if w.organisation_id in org_map else "",
            }
            for w in weddings
        ],
        "users": [
            {
                "id": u.id,
                "full_name": u.full_name,
                "email": u.email,
                "phone": u.phone,
                "role": u.role.code,
                "is_active": u.is_active,
                "last_login_at": ensure_utc(u.last_login_at).isoformat() if u.last_login_at else None,
            }
            for u in users
        ],
        "settings": [
            {
                "key": s.key,
                "value": s.value,
                "description": s.description,
                "updated_at": ensure_utc(s.updated_at).isoformat() if s.updated_at else None,
            }
            for s in settings_rows
        ],
        "recent_audit_logs": [
            {
                "id": a.id,
                "event_type": a.event_type,
                "actor_role": a.actor_role,
                "actor_user_id": a.actor_user_id,
                "organisation_id": a.organisation_id,
                "wedding_id": a.wedding_id,
                "target_type": a.target_type,
                "target_id": a.target_id,
                "created_at": ensure_utc(a.created_at).isoformat() if a.created_at else None,
            }
            for a in audits
        ],
    }


@router.get("/admin/weddings")
def admin_list_weddings(
    status: str | None = Query(default=None),
    organisation_id: int | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx: AuthContext = Depends(require_permissions("weddings:read_all")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(Wedding).options(joinedload(Wedding.organisation)).order_by(Wedding.start_date.desc())
    if status:
        stmt = stmt.where(Wedding.status == status.lower())
    if organisation_id:
        stmt = stmt.where(Wedding.organisation_id == organisation_id)
    rows = db.scalars(stmt).all()
    if search:
        q = search.strip().lower()
        rows = [
            w
            for w in rows
            if q in w.title.lower() or q in w.couple_names.lower() or q in w.city.lower()
        ]
    total = len(rows)
    start = (page - 1) * page_size
    sliced = rows[start : start + page_size]
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "weddings": [
            {
                **_serialize_wedding(w),
                "organisation_name": w.organisation.name if w.organisation else "",
                "org_code": w.organisation.org_code if w.organisation else "",
            }
            for w in sliced
        ],
    }


@router.get("/admin/users")
def admin_list_users(
    role: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx: AuthContext = Depends(require_permissions("users:manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    users = db.scalars(select(User).options(joinedload(User.role)).order_by(User.created_at.desc())).all()
    if role:
        users = [u for u in users if u.role.code == role.lower()]
    if is_active is not None:
        users = [u for u in users if u.is_active == is_active]
    if search:
        q = search.strip().lower()
        users = [
            u
            for u in users
            if q in u.full_name.lower()
            or (u.email and q in u.email.lower())
            or (u.phone and q in u.phone.lower())
        ]
    total = len(users)
    start = (page - 1) * page_size
    sliced = users[start : start + page_size]
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "users": [
            {
                "id": u.id,
                "full_name": u.full_name,
                "email": u.email,
                "phone": u.phone,
                "role": u.role.code,
                "is_active": u.is_active,
                "last_login_at": ensure_utc(u.last_login_at).isoformat() if u.last_login_at else None,
            }
            for u in sliced
        ],
    }


@router.patch("/admin/organisations/{org_id}")
def admin_update_organisation(
    org_id: int,
    payload: AdminOrganisationUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permissions("orgs:approve")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    org = db.get(Organisation, org_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organisation not found.")
    if payload.name is not None:
        org.name = payload.name.strip()
    if payload.city is not None:
        org.city = payload.city.strip()
    if payload.plan is not None:
        org.plan = payload.plan.strip()
    record_audit(
        db,
        event_type="organisation.updated_by_admin",
        actor_user=ctx.user,
        organisation_id=org.id,
        target_type="organisation",
        target_id=org.id,
        ip_address=_ip(request),
    )
    db.commit()
    db.refresh(org)
    return {
        "organisation": {
            "id": org.id,
            "name": org.name,
            "org_code": org.org_code,
            "city": org.city,
            "plan": org.plan,
            "approval_status": org.approval_status,
        }
    }


@router.get("/admin/settings")
def admin_get_settings(
    ctx: AuthContext = Depends(require_permissions("platform:all")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = _ensure_default_settings(db)
    return {
        "settings": [
            {
                "key": s.key,
                "value": s.value,
                "description": s.description,
                "updated_at": ensure_utc(s.updated_at).isoformat() if s.updated_at else None,
            }
            for s in rows
        ]
    }


@router.put("/admin/settings")
def admin_update_settings(
    payload: PlatformSettingsUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permissions("platform:all")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ensure_default_settings(db)
    for item in payload.settings:
        key = item.key.strip().lower()
        row = db.scalar(select(PlatformSetting).where(PlatformSetting.key == key))
        if row is None:
            row = PlatformSetting(
                key=key,
                value=item.value.strip(),
                description=(item.description or "").strip(),
                updated_by_user_id=ctx.user.id,
            )
            db.add(row)
        else:
            row.value = item.value.strip()
            if item.description is not None:
                row.description = item.description.strip()
            row.updated_by_user_id = ctx.user.id
    record_audit(
        db,
        event_type="platform.settings_updated",
        actor_user=ctx.user,
        target_type="platform_settings",
        target_id="global",
        ip_address=_ip(request),
        metadata={"keys": [i.key for i in payload.settings]},
    )
    db.commit()
    return admin_get_settings(ctx=ctx, db=db)


@router.get("/admin/organisations")
def admin_list_organisations(
    approval_status: str | None = Query(default=None),
    ctx: AuthContext = Depends(require_permissions("orgs:read_all")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(Organisation).order_by(Organisation.created_at.desc())
    if approval_status:
        stmt = stmt.where(Organisation.approval_status == approval_status.upper())
    orgs = db.scalars(stmt).all()
    return {
        "organisations": [
            {
                "id": o.id,
                "name": o.name,
                "org_code": o.org_code,
                "city": o.city,
                "contact_email": o.contact_email,
                "approval_status": o.approval_status,
                "rejection_reason": o.rejection_reason,
            }
            for o in orgs
        ]
    }


@router.post("/admin/organisations/{org_id}/decision")
def admin_decide_organisation(
    org_id: int,
    payload: OrganisationDecisionRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permissions("orgs:approve")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    org = update_organisation_approval(
        db,
        organisation_id=org_id,
        decision=payload.decision,
        actor_user=ctx.user,
        reason=payload.reason,
        ip_address=_ip(request),
    )
    owner_ids = get_org_owner_user_ids(db, org.id)
    notify_users(
        db,
        user_ids=owner_ids,
        title=f"Organisation {org.org_code} status: {org.approval_status}",
        message=(
            f"Your organisation '{org.name}' has been marked {org.approval_status} by Shunya Admin."
            + (f" Note: {org.rejection_reason}" if org.rejection_reason else "")
        ),
        category="organisation",
        organisation_id=org.id,
    )
    db.commit()
    return {
        "message": f"Organisation '{org.org_code}' status updated to {org.approval_status}.",
        "organisation": {
            "id": org.id,
            "name": org.name,
            "org_code": org.org_code,
            "approval_status": org.approval_status,
            "rejection_reason": org.rejection_reason,
        },
    }


@router.post("/admin/users/{user_id}/status")
def admin_set_user_status(
    user_id: int,
    payload: UserStatusRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permissions("users:manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    updated = set_user_active_status(
        db,
        target_user_id=user_id,
        is_active=payload.is_active,
        actor_user=ctx.user,
        ip_address=_ip(request),
    )
    return {
        "user": {
            "id": updated.id,
            "full_name": updated.full_name,
            "role": updated.role.code,
            "is_active": updated.is_active,
        }
    }


# ---------------------------------------------------------------------------
# 2. ORGANISATION ROUTES (/api/v1/org/*)
# ---------------------------------------------------------------------------


@router.get("/org/status")
def org_status(
    ctx: AuthContext = Depends(require_roles("organisation")),
) -> dict[str, Any]:
    """Allowed for PENDING_APPROVAL organisations so owners can see their approval status."""
    assert ctx.organisation is not None
    return {
        "organisation": {
            "id": ctx.organisation.id,
            "name": ctx.organisation.name,
            "org_code": ctx.organisation.org_code,
            "city": ctx.organisation.city,
            "approval_status": ctx.organisation.approval_status,
            "rejection_reason": ctx.organisation.rejection_reason,
        }
    }


@router.get("/org/dashboard")
def org_dashboard(
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("organisation")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    assert ctx.organisation is not None
    org_id = ctx.organisation.id
    weddings = db.scalars(
        select(Wedding).where(Wedding.organisation_id == org_id).order_by(Wedding.start_date.asc())
    ).all()
    employees = db.scalars(
        select(EmployeeProfile)
        .options(joinedload(EmployeeProfile.user))
        .where(EmployeeProfile.organisation_id == org_id)
        .order_by(EmployeeProfile.employee_code.asc())
    ).all()
    assignments = db.scalars(
        select(EmployeeAssignment).where(EmployeeAssignment.organisation_id == org_id)
    ).all()

    return {
        "organisation": {
            "id": ctx.organisation.id,
            "name": ctx.organisation.name,
            "org_code": ctx.organisation.org_code,
            "city": ctx.organisation.city,
            "approval_status": ctx.organisation.approval_status,
        },
        "weddings": [_serialize_wedding(w) for w in weddings],
        "employees": [
            {
                "user_id": e.user_id,
                "employee_code": e.employee_code,
                "full_name": e.user.full_name,
                "email": e.user.email,
                "phone": e.user.phone,
                "designation": e.designation,
                "is_active": e.is_active,
                "must_change_password": e.must_change_password,
            }
            for e in employees
        ],
        "assignments": [
            {
                "id": a.id,
                "wedding_id": a.wedding_id,
                "function_id": a.function_id,
                "employee_user_id": a.employee_user_id,
                "assignment_role": a.assignment_role,
                "responsibility": a.responsibility,
                "status": a.status,
            }
            for a in assignments
        ],
    }


@router.post("/org/weddings", status_code=201)
def org_create_wedding(
    payload: CreateWeddingRequest,
    request: Request,
    ctx: AuthContext = Depends(require_approved_organisation),
    _perm: AuthContext = Depends(require_permissions("weddings:create")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if ctx.role_code != "organisation" or ctx.organisation is None:
        raise HTTPException(status_code=403, detail="Only approved organisations can create weddings.")
    wedding = Wedding(
        organisation_id=ctx.organisation.id,
        title=payload.title.strip(),
        couple_names=payload.couple_names.strip(),
        city=payload.city.strip() or "Jaipur",
        venue=payload.venue.strip() or "Rambagh Palace Lawns",
        start_date=payload.start_date.strip(),
        end_date=payload.end_date.strip(),
        status=payload.status,
        created_by_user_id=ctx.user.id,
    )
    db.add(wedding)
    db.flush()
    record_audit(
        db,
        event_type="wedding.created",
        actor_user=ctx.user,
        organisation_id=ctx.organisation.id,
        wedding_id=wedding.id,
        target_type="wedding",
        target_id=wedding.id,
        ip_address=_ip(request),
    )
    db.commit()
    db.refresh(wedding)
    return {"wedding": _serialize_wedding(wedding)}


@router.post("/org/weddings/{wedding_id}/functions", status_code=201)
def org_add_wedding_function(
    wedding_id: int,
    payload: CreateFunctionRequest,
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("organisation")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id)
    fn = WeddingFunction(
        wedding_id=wedding.id,
        name=payload.name.strip(),
        event_date=payload.event_date.strip(),
        start_time=payload.start_time.strip(),
        end_time=payload.end_time.strip(),
        venue=payload.venue.strip(),
        notes=payload.notes.strip(),
    )
    db.add(fn)
    db.commit()
    db.refresh(fn)
    return {
        "function": {
            "id": fn.id,
            "wedding_id": fn.wedding_id,
            "name": fn.name,
            "event_date": fn.event_date,
            "start_time": fn.start_time,
            "end_time": fn.end_time,
            "venue": fn.venue,
            "status": fn.status,
            "notes": fn.notes,
        }
    }


@router.post("/org/employees", status_code=201)
def org_create_employee(
    payload: CreateEmployeeRequest,
    request: Request,
    ctx: AuthContext = Depends(require_approved_organisation),
    _perm: AuthContext = Depends(require_permissions("employees:create")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    assert ctx.organisation is not None
    emp_user, profile = create_employee_account(
        db,
        organisation_id=ctx.organisation.id,
        creator_user=ctx.user,
        full_name=payload.full_name,
        email=payload.email,
        phone=payload.phone,
        designation=payload.designation,
        password=payload.password,
        ip_address=_ip(request),
    )
    return {
        "employee": {
            "user_id": emp_user.id,
            "employee_code": profile.employee_code,
            "full_name": emp_user.full_name,
            "email": emp_user.email,
            "phone": emp_user.phone,
            "designation": profile.designation,
            "must_change_password": profile.must_change_password,
            "is_active": profile.is_active,
        }
    }


@router.get("/org/employees")
def org_list_employees(
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("organisation")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    assert ctx.organisation is not None
    employees = db.scalars(
        select(EmployeeProfile)
        .options(joinedload(EmployeeProfile.user))
        .where(EmployeeProfile.organisation_id == ctx.organisation.id)
        .order_by(EmployeeProfile.employee_code.asc())
    ).all()
    return {
        "employees": [
            {
                "user_id": e.user_id,
                "employee_code": e.employee_code,
                "full_name": e.user.full_name,
                "email": e.user.email,
                "phone": e.user.phone,
                "designation": e.designation,
                "is_active": e.is_active,
                "must_change_password": e.must_change_password,
            }
            for e in employees
        ]
    }


@router.post("/org/employees/{employee_user_id}/reset-password")
def org_reset_employee_password(
    employee_user_id: int,
    request: Request,
    ctx: AuthContext = Depends(require_approved_organisation),
    _perm: AuthContext = Depends(require_permissions("employees:reset_password")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    assert ctx.organisation is not None
    token_row, raw_token = initiate_employee_password_reset(
        db,
        organisation_id=ctx.organisation.id,
        employee_user_id=employee_user_id,
        actor_user=ctx.user,
        requester_ip=_ip(request),
        settings=get_settings(),
    )
    return {
        "message": "Employee password reset initiated. Share the one-time reset token securely with the employee.",
        "reset_token": raw_token,
        "expires_at": ensure_utc(token_row.expires_at).isoformat() if token_row.expires_at else None,
    }


@router.post("/org/employees/{employee_user_id}/status")
def org_set_employee_status(
    employee_user_id: int,
    payload: UserStatusRequest,
    request: Request,
    ctx: AuthContext = Depends(require_approved_organisation),
    _perm: AuthContext = Depends(require_permissions("employees:manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    assert ctx.organisation is not None
    profile = db.scalar(
        select(EmployeeProfile).where(
            EmployeeProfile.user_id == employee_user_id,
            EmployeeProfile.organisation_id == ctx.organisation.id,
        )
    )
    if profile is None:
        raise HTTPException(status_code=404, detail="Employee not found in your organisation.")
    updated = set_user_active_status(
        db,
        target_user_id=employee_user_id,
        is_active=payload.is_active,
        actor_user=ctx.user,
        ip_address=_ip(request),
    )
    return {
        "employee": {
            "user_id": updated.id,
            "employee_code": profile.employee_code,
            "is_active": updated.is_active,
        }
    }


@router.post("/org/weddings/{wedding_id}/assignments", status_code=201)
def org_assign_employee(
    wedding_id: int,
    payload: CreateEmployeeAssignmentRequest,
    request: Request,
    ctx: AuthContext = Depends(require_approved_organisation),
    _perm: AuthContext = Depends(require_permissions("assignments:manage_org")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id)
    assert ctx.organisation is not None

    emp = db.scalar(
        select(EmployeeProfile).where(
            EmployeeProfile.user_id == payload.employee_user_id,
            EmployeeProfile.organisation_id == ctx.organisation.id,
            EmployeeProfile.is_active.is_(True),
        )
    )
    if emp is None:
        raise HTTPException(
            status_code=404,
            detail="Active employee not found in your organisation.",
        )

    if payload.function_id is not None:
        fn = db.get(WeddingFunction, payload.function_id)
        if fn is None or fn.wedding_id != wedding.id:
            raise HTTPException(status_code=404, detail="Function does not belong to this wedding.")

    assignment = EmployeeAssignment(
        organisation_id=ctx.organisation.id,
        wedding_id=wedding.id,
        function_id=payload.function_id,
        employee_user_id=emp.user_id,
        assignment_role=payload.assignment_role,
        responsibility=payload.responsibility.strip(),
        schedule_notes=payload.schedule_notes.strip(),
        assigned_by_user_id=ctx.user.id,
    )
    db.add(assignment)
    db.flush()
    notify_user(
        db,
        user_id=emp.user_id,
        title=f"Assigned to {wedding.title}",
        message=f"You were assigned as '{assignment.assignment_role}' for {wedding.title}: {assignment.responsibility}.",
        category="assignment",
        organisation_id=ctx.organisation.id,
        wedding_id=wedding.id,
    )
    record_audit(
        db,
        event_type="employee.assigned",
        actor_user=ctx.user,
        organisation_id=ctx.organisation.id,
        wedding_id=wedding.id,
        target_type="employee_assignment",
        target_id=assignment.id,
        ip_address=_ip(request),
    )
    db.commit()
    db.refresh(assignment)
    return {
        "assignment": {
            "id": assignment.id,
            "wedding_id": assignment.wedding_id,
            "employee_user_id": assignment.employee_user_id,
            "employee_code": emp.employee_code,
            "assignment_role": assignment.assignment_role,
            "responsibility": assignment.responsibility,
            "status": assignment.status,
        }
    }


@router.post("/org/weddings/{wedding_id}/invitations", status_code=201)
def org_issue_invitation(
    wedding_id: int,
    payload: CreateInvitationRequest,
    request: Request,
    ctx: AuthContext = Depends(require_approved_organisation),
    _perm: AuthContext = Depends(require_permissions("invitations:manage_org")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id)
    inv, raw_code = create_invitation(
        db,
        wedding_id=wedding.id,
        invite_type=payload.invite_type,
        intended_name=payload.intended_name,
        intended_email=payload.intended_email,
        intended_phone=payload.intended_phone,
        guest_profile_id=payload.guest_profile_id,
        expiry_hours=payload.expiry_hours,
        actor_user=ctx.user,
        ip_address=_ip(request),
        settings=get_settings(),
    )
    return {
        "invitation": _serialize_invitation(inv),
        "access_code": raw_code,
    }


@router.get("/org/weddings/{wedding_id}/invitations")
def org_list_invitations(
    wedding_id: int,
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("organisation")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id)
    invs = db.scalars(
        select(Invitation)
        .where(Invitation.wedding_id == wedding.id)
        .order_by(Invitation.created_at.desc())
    ).all()
    return {"invitations": [_serialize_invitation(i) for i in invs]}


@router.post("/org/invitations/{invitation_id}/revoke")
def org_revoke_invitation(
    invitation_id: int,
    request: Request,
    ctx: AuthContext = Depends(require_approved_organisation),
    _perm: AuthContext = Depends(require_permissions("invitations:manage_org")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    inv = db.get(Invitation, invitation_id)
    if inv is None:
        raise HTTPException(status_code=404, detail="Invitation not found.")
    assert_org_ownership(ctx, inv.organisation_id)
    updated = revoke_invitation(db, invitation_id=inv.id, actor_user=ctx.user, ip_address=_ip(request))
    return {"invitation": _serialize_invitation(updated)}


@router.post("/org/invitations/{invitation_id}/regenerate")
def org_regenerate_invitation(
    invitation_id: int,
    request: Request,
    ctx: AuthContext = Depends(require_approved_organisation),
    _perm: AuthContext = Depends(require_permissions("invitations:manage_org")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    inv = db.get(Invitation, invitation_id)
    if inv is None:
        raise HTTPException(status_code=404, detail="Invitation not found.")
    assert_org_ownership(ctx, inv.organisation_id)
    new_inv, raw_code = regenerate_invitation(
        db,
        invitation_id=inv.id,
        actor_user=ctx.user,
        ip_address=_ip(request),
        settings=get_settings(),
    )
    return {"invitation": _serialize_invitation(new_inv), "access_code": raw_code}


# ---------------------------------------------------------------------------
# 3. EMPLOYEE ROUTES (/api/v1/employee/*)
# ---------------------------------------------------------------------------


@router.get("/employee/dashboard")
def employee_dashboard(
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("employee")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    assert ctx.organisation is not None and ctx.employee_profile is not None
    assignments = db.scalars(
        select(EmployeeAssignment)
        .options(joinedload(EmployeeAssignment.wedding))
        .where(
            EmployeeAssignment.employee_user_id == ctx.user.id,
            EmployeeAssignment.organisation_id == ctx.organisation.id,
        )
        .order_by(EmployeeAssignment.created_at.desc())
    ).all()

    weddings_map: dict[int, Wedding] = {}
    for a in assignments:
        if a.wedding is not None:
            weddings_map[a.wedding.id] = a.wedding

    # Also surface announcements for weddings where the employee has an assigned task
    task_wedding_ids = set(
        db.scalars(
            select(WeddingTask.wedding_id).where(
                WeddingTask.assigned_to_user_id == ctx.user.id,
                WeddingTask.organisation_id == ctx.organisation.id,
            )
        ).all()
    )
    ann_weddings_map = dict(weddings_map)
    missing_wids = task_wedding_ids - set(ann_weddings_map.keys())
    if missing_wids:
        for extra_w in db.scalars(select(Wedding).where(Wedding.id.in_(missing_wids))).all():
            ann_weddings_map[extra_w.id] = extra_w

    announcements = (
        db.scalars(
            select(WeddingAnnouncement)
            .where(
                WeddingAnnouncement.wedding_id.in_(ann_weddings_map.keys()),
                WeddingAnnouncement.audience.in_(("all", "staff")),
            )
            .order_by(WeddingAnnouncement.created_at.desc())
        ).all()
        if ann_weddings_map
        else []
    )

    return {
        "employee": {
            "employee_code": ctx.employee_profile.employee_code,
            "full_name": ctx.user.full_name,
            "designation": ctx.employee_profile.designation,
            "organisation_name": ctx.organisation.name,
            "must_change_password": ctx.employee_profile.must_change_password,
        },
        "weddings_handled_count": len(weddings_map),
        "assigned_weddings": [_serialize_wedding(w) for w in weddings_map.values()],
        "announcements": [
            {
                "id": ann.id,
                "wedding_id": ann.wedding_id,
                "wedding_title": ann_weddings_map[ann.wedding_id].title if ann.wedding_id in ann_weddings_map else "",
                "title": ann.title,
                "body": ann.body,
                "audience": ann.audience,
                "author_name": ann.author_name,
                "author_role": ann.author_role,
                "created_at": ann.created_at.isoformat() if ann.created_at else None,
            }
            for ann in announcements
        ],
        "assignments": [
            {
                "id": a.id,
                "wedding_id": a.wedding_id,
                "wedding_title": a.wedding.title if a.wedding else "",
                "assignment_role": a.assignment_role,
                "responsibility": a.responsibility,
                "schedule_notes": a.schedule_notes,
                "status": a.status,
            }
            for a in assignments
        ],
    }


@router.get("/employee/weddings/{wedding_id}")
def employee_get_assigned_wedding(
    wedding_id: int,
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("employee")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=True, allow_couple=False)
    functions = db.scalars(
        select(WeddingFunction).where(WeddingFunction.wedding_id == wedding.id)
    ).all()
    announcements = db.scalars(
        select(WeddingAnnouncement)
        .where(
            WeddingAnnouncement.wedding_id == wedding.id,
            WeddingAnnouncement.audience.in_(("all", "staff")),
        )
        .order_by(WeddingAnnouncement.created_at.desc())
    ).all()
    return {
        "wedding": _serialize_wedding(wedding),
        "functions": [
            {
                "id": f.id,
                "name": f.name,
                "event_date": f.event_date,
                "start_time": f.start_time,
                "end_time": f.end_time,
                "venue": f.venue,
                "status": f.status,
            }
            for f in functions
        ],
        "announcements": [
            {
                "id": ann.id,
                "wedding_id": ann.wedding_id,
                "wedding_title": wedding.title,
                "title": ann.title,
                "body": ann.body,
                "audience": ann.audience,
                "author_name": ann.author_name,
                "author_role": ann.author_role,
                "created_at": ann.created_at.isoformat() if ann.created_at else None,
            }
            for ann in announcements
        ],
    }


# ---------------------------------------------------------------------------
# 4. BRIDE / GROOM ROUTES (/api/v1/couple/*)
# ---------------------------------------------------------------------------


@router.get("/couple/dashboard")
def couple_dashboard(
    ctx: AuthContext = Depends(require_roles("bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    memberships = db.scalars(
        select(WeddingMembership)
        .options(joinedload(WeddingMembership.wedding))
        .where(
            WeddingMembership.user_id == ctx.user.id,
            WeddingMembership.member_role == ctx.role_code,
            WeddingMembership.is_active.is_(True),
        )
    ).all()

    weddings_out = []
    for m in memberships:
        w = m.wedding
        if w is None:
            continue
        guest_count = len(db.scalars(select(GuestProfile).where(GuestProfile.wedding_id == w.id)).all())
        functions = db.scalars(select(WeddingFunction).where(WeddingFunction.wedding_id == w.id)).all()
        weddings_out.append(
            {
                **_serialize_wedding(w),
                "member_role": m.member_role,
                "guest_profile_count": guest_count,
                "functions": [
                    {
                        "id": f.id,
                        "name": f.name,
                        "event_date": f.event_date,
                        "venue": f.venue,
                        "status": f.status,
                    }
                    for f in functions
                ],
            }
        )
    return {"role": ctx.role_code, "weddings": weddings_out}


@router.get("/couple/weddings/{wedding_id}")
def couple_get_wedding(
    wedding_id: int,
    ctx: AuthContext = Depends(require_roles("bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(
        db, ctx, wedding_id, allow_employee=False, allow_couple=True, allow_guest=False
    )
    guests = db.scalars(
        select(GuestProfile)
        .where(GuestProfile.wedding_id == wedding.id)
        .order_by(GuestProfile.solver_guest_id.asc())
    ).all()
    invitations = db.scalars(
        select(Invitation)
        .where(Invitation.wedding_id == wedding.id, Invitation.invite_type == "guest")
        .order_by(Invitation.created_at.desc())
    ).all()
    return {
        "wedding": _serialize_wedding(wedding),
        "guests": [
            {
                "id": g.id,
                "solver_guest_id": g.solver_guest_id,
                "full_name": g.full_name,
                "email": g.email,
                "phone": g.phone,
                "family_id": g.family_id,
                "linked_user_id": g.linked_user_id,
            }
            for g in guests
        ],
        "guest_invitations": [_serialize_invitation(i) for i in invitations],
    }


@router.post("/couple/weddings/{wedding_id}/guests", status_code=201)
def couple_add_guest_profile(
    wedding_id: int,
    payload: CreateGuestProfileRequest,
    ctx: AuthContext = Depends(require_roles("bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(
        db, ctx, wedding_id, allow_employee=False, allow_couple=True, allow_guest=False
    )
    gp = GuestProfile(
        wedding_id=wedding.id,
        solver_guest_id=payload.solver_guest_id,
        full_name=payload.full_name.strip(),
        email=normalize_email(payload.email),
        phone=normalize_phone(payload.phone),
        family_id=payload.family_id.strip() if payload.family_id else None,
    )
    db.add(gp)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A guest with this solver_guest_id already exists in this wedding.",
        ) from exc
    db.refresh(gp)
    return {
        "guest": {
            "id": gp.id,
            "wedding_id": gp.wedding_id,
            "solver_guest_id": gp.solver_guest_id,
            "full_name": gp.full_name,
            "email": gp.email,
            "phone": gp.phone,
            "family_id": gp.family_id,
        }
    }


@router.post("/couple/weddings/{wedding_id}/invitations/guest", status_code=201)
def couple_issue_guest_invitation(
    wedding_id: int,
    payload: CreateCoupleGuestInviteRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(
        db, ctx, wedding_id, allow_employee=False, allow_couple=True, allow_guest=False
    )
    inv, raw_code = create_invitation(
        db,
        wedding_id=wedding.id,
        invite_type="guest",
        intended_name=payload.intended_name,
        intended_email=payload.intended_email,
        intended_phone=payload.intended_phone,
        guest_profile_id=payload.guest_profile_id,
        expiry_hours=payload.expiry_hours,
        actor_user=ctx.user,
        ip_address=_ip(request),
        settings=get_settings(),
    )
    return {
        "invitation": _serialize_invitation(inv),
        "access_code": raw_code,
    }


# ---------------------------------------------------------------------------
# 5. RELATIVE / GUEST ROUTES (/api/v1/guest/*)
# ---------------------------------------------------------------------------


@router.get("/guest/dashboard")
def guest_dashboard(
    ctx: AuthContext = Depends(require_roles("guest")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    memberships = db.scalars(
        select(WeddingMembership)
        .options(joinedload(WeddingMembership.wedding))
        .where(
            WeddingMembership.user_id == ctx.user.id,
            WeddingMembership.member_role == "guest",
            WeddingMembership.is_active.is_(True),
        )
    ).all()

    items = []
    for m in memberships:
        w = m.wedding
        if w is None:
            continue
        assigned_table = None
        if m.solver_guest_id is not None and w.assignments_json:
            try:
                amap = json.loads(w.assignments_json)
                assigned_table = amap.get(str(m.solver_guest_id))
            except json.JSONDecodeError:
                assigned_table = None
        items.append(
            {
                "wedding": _serialize_wedding(w),
                "rsvp_status": m.rsvp_status,
                "solver_guest_id": m.solver_guest_id,
                "assigned_table_id": assigned_table,
            }
        )
    return {"weddings": items}


@router.get("/guest/weddings/{wedding_id}")
def guest_get_wedding(
    wedding_id: int,
    ctx: AuthContext = Depends(require_roles("guest")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(
        db, ctx, wedding_id, allow_employee=False, allow_couple=False, allow_guest=True
    )
    membership = db.scalar(
        select(WeddingMembership).where(
            WeddingMembership.wedding_id == wedding.id,
            WeddingMembership.user_id == ctx.user.id,
            WeddingMembership.member_role == "guest",
        )
    )
    functions = db.scalars(select(WeddingFunction).where(WeddingFunction.wedding_id == wedding.id)).all()
    return {
        "wedding": _serialize_wedding(wedding),
        "rsvp_status": membership.rsvp_status if membership else "pending",
        "solver_guest_id": membership.solver_guest_id if membership else None,
        "functions": [
            {
                "id": f.id,
                "name": f.name,
                "event_date": f.event_date,
                "start_time": f.start_time,
                "end_time": f.end_time,
                "venue": f.venue,
            }
            for f in functions
        ],
    }


@router.patch("/guest/weddings/{wedding_id}/rsvp")
def guest_update_rsvp(
    wedding_id: int,
    payload: GuestRSVPUpdateRequest,
    ctx: AuthContext = Depends(require_roles("guest")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(
        db, ctx, wedding_id, allow_employee=False, allow_couple=False, allow_guest=True
    )
    membership = db.scalar(
        select(WeddingMembership).where(
            WeddingMembership.wedding_id == wedding.id,
            WeddingMembership.user_id == ctx.user.id,
            WeddingMembership.member_role == "guest",
        )
    )
    assert membership is not None
    membership.rsvp_status = payload.rsvp_status
    notify_wedding_audience(
        db,
        wedding=wedding,
        audience="couple",
        title=f"RSVP Update: {ctx.user.full_name}",
        message=f"{ctx.user.full_name} updated their RSVP for {wedding.title} to '{membership.rsvp_status}'.",
        category="rsvp",
        exclude_user_id=ctx.user.id,
    )
    db.commit()
    return {"wedding_id": wedding.id, "rsvp_status": membership.rsvp_status}
