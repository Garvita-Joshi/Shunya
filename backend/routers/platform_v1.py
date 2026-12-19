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
    is_self_managed_wedding,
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
    CreateCoupleGuestInviteRequest,
    CreateEmployeeAssignmentRequest,
    CreateEmployeeRequest,
    CreateFunctionRequest,
    CreateGuestProfileRequest,
    CreateInvitationRequest,
    CreateWeddingRequest,
    GuestRSVPUpdateRequest,
    UpdateGuestProfileFlagsRequest,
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
# 1. ORGANISATION ROUTES (/api/v1/org/*)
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
                "wheelchair": bool(g.wheelchair),
                "elderly": bool(g.elderly),
                "grandparent": bool(g.grandparent),
                "prefers_warm": bool(g.prefers_warm),
                "vip": bool(g.vip),
                "linked_user_id": g.linked_user_id,
            }
            for g in guests
        ],
        "guest_invitations": [_serialize_invitation(i) for i in invitations],
    }


def _format_accessibility_summary(gp: GuestProfile) -> str:
    tags = []
    if gp.wheelchair:
        tags.append("wheelchair")
    if gp.grandparent:
        tags.append("grandparent")
    if gp.elderly:
        tags.append("elderly")
    if gp.prefers_warm:
        tags.append("warm")
    if gp.vip:
        tags.append("vip")
    return ", ".join(tags)


def _sync_guest_profile_into_problem_json(wedding: Wedding, gp: GuestProfile) -> None:
    """Keep stored wedding.problem_json in sync when a GuestProfile is added or updated."""
    if not wedding.problem_json:
        return
    try:
        data = json.loads(wedding.problem_json)
    except (TypeError, json.JSONDecodeError):
        return
    if not isinstance(data, dict) or not isinstance(data.get("guests"), list):
        return

    found = False
    for g in data["guests"]:
        if isinstance(g, dict) and int(g.get("id", -1)) == int(gp.solver_guest_id):
            g["name"] = gp.full_name
            g["family_id"] = gp.family_id
            g["wheelchair"] = bool(gp.wheelchair)
            g["elderly"] = bool(gp.elderly)
            g["grandparent"] = bool(gp.grandparent)
            g["prefers_warm"] = bool(gp.prefers_warm)
            g["vip"] = bool(gp.vip)
            if gp.vip and not g.get("vip_priority"):
                g["vip_priority"] = 1
            elif not gp.vip:
                g["vip_priority"] = 0
            found = True
            break

    if not found:
        data["guests"].append(
            {
                "id": gp.solver_guest_id,
                "name": gp.full_name,
                "family_id": gp.family_id,
                "wheelchair": bool(gp.wheelchair),
                "elderly": bool(gp.elderly),
                "grandparent": bool(gp.grandparent),
                "prefers_warm": bool(gp.prefers_warm),
                "vip": bool(gp.vip),
                "vip_priority": 1 if gp.vip else 0,
            }
        )

    wedding.problem_json = json.dumps(data)


def _serialize_guest_profile(gp: GuestProfile) -> dict[str, Any]:
    return {
        "id": gp.id,
        "wedding_id": gp.wedding_id,
        "solver_guest_id": gp.solver_guest_id,
        "full_name": gp.full_name,
        "email": gp.email,
        "phone": gp.phone,
        "family_id": gp.family_id,
        "wheelchair": bool(gp.wheelchair),
        "elderly": bool(gp.elderly),
        "grandparent": bool(gp.grandparent),
        "prefers_warm": bool(gp.prefers_warm),
        "vip": bool(gp.vip),
        "accessibility_needs": gp.accessibility_needs,
        "linked_user_id": gp.linked_user_id,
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
        wheelchair=bool(payload.wheelchair),
        elderly=bool(payload.elderly),
        grandparent=bool(payload.grandparent),
        prefers_warm=bool(payload.prefers_warm or payload.grandparent),
        vip=bool(payload.vip),
    )
    gp.accessibility_needs = _format_accessibility_summary(gp)
    db.add(gp)
    _sync_guest_profile_into_problem_json(wedding, gp)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A guest with this solver_guest_id already exists in this wedding.",
        ) from exc
    db.refresh(gp)
    return {"guest": _serialize_guest_profile(gp)}


@router.patch("/couple/weddings/{wedding_id}/guests/{guest_profile_id}")
def couple_update_guest_profile(
    wedding_id: int,
    guest_profile_id: int,
    payload: UpdateGuestProfileFlagsRequest,
    ctx: AuthContext = Depends(require_roles("bride", "groom", "organisation", "employee")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update a guest's comfort, accessibility, or VIP priority flags and sync into solver state."""
    wedding = assert_wedding_access(
        db, ctx, wedding_id, allow_employee=True, allow_couple=True, allow_guest=False
    )
    gp = db.get(GuestProfile, guest_profile_id)
    if gp is None or gp.wedding_id != wedding.id:
        raise HTTPException(status_code=404, detail="Guest not found in this wedding.")

    if payload.full_name is not None:
        gp.full_name = payload.full_name.strip()
    if payload.family_id is not None:
        gp.family_id = payload.family_id.strip() or None
    if payload.wheelchair is not None:
        gp.wheelchair = bool(payload.wheelchair)
    if payload.elderly is not None:
        gp.elderly = bool(payload.elderly)
    if payload.grandparent is not None:
        gp.grandparent = bool(payload.grandparent)
        if gp.grandparent:
            gp.prefers_warm = True
    if payload.prefers_warm is not None:
        gp.prefers_warm = bool(payload.prefers_warm)
    if payload.vip is not None:
        gp.vip = bool(payload.vip)

    gp.accessibility_needs = _format_accessibility_summary(gp)
    _sync_guest_profile_into_problem_json(wedding, gp)
    db.commit()
    db.refresh(gp)
    return {"guest": _serialize_guest_profile(gp)}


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


@router.post("/couple/weddings/{wedding_id}/invitations/partner", status_code=201)
def standalone_couple_issue_partner_invitation(
    wedding_id: int,
    payload: CreateCoupleGuestInviteRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Allow a standalone Bride to invite the Groom (or standalone Groom to invite the Bride)."""
    wedding = assert_wedding_access(
        db, ctx, wedding_id, allow_employee=False, allow_couple=True, allow_guest=False
    )
    if not is_self_managed_wedding(db, wedding):
        raise HTTPException(
            status_code=403,
            detail="Partner invitations for organisation-managed weddings are issued by your wedding organisation.",
        )
    partner_role = "groom" if ctx.role_code == "bride" else "bride"
    inv, raw_code = create_invitation(
        db,
        wedding_id=wedding.id,
        invite_type=partner_role,
        intended_name=payload.intended_name,
        intended_email=payload.intended_email,
        intended_phone=payload.intended_phone,
        expiry_hours=payload.expiry_hours,
        actor_user=ctx.user,
        ip_address=_ip(request),
        settings=get_settings(),
    )
    return {
        "partner_role": partner_role,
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
