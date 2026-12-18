"""Phase D3/D4/D5/D6 extended workflow routes for Organisation, Employee, Couple, and Guest (/api/v1/*)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR / "src") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "src"))

from shaadi_solver import Guest, SOLVER_STRATEGIES, SeatingProblem, Table  # noqa: E402
from shaadi_solver.generator import generate_wedding_scenario  # noqa: E402

from backend.core.database import get_db
from backend.core.rbac import (
    AuthContext,
    assert_org_ownership,
    assert_wedding_access,
    require_approved_organisation,
    require_roles,
)
from backend.models import (
    AuditLog,
    BudgetItem,
    EmployeeAssignment,
    EmployeeProfile,
    FamilyGroup,
    FunctionGuestInvitation,
    GuestProfile,
    Invitation,
    Notification,
    SeatingPreference,
    SupportTicket,
    SupportTicketMessage,
    User,
    Wedding,
    WeddingAnnouncement,
    WeddingBudget,
    WeddingFunction,
    WeddingMembership,
    WeddingTask,
    WeddingVendor,
    WeddingVenue,
)
from backend.schemas.platform_v1 import (
    CoupleUpdateWeddingRequest,
    CreateAnnouncementRequest,
    CreateSeatingPreferenceRequest,
    CreateTaskRequest,
    SolveWeddingSeatingRequest,
    UpdateFunctionRequest,
    UpdateSeatingPreferenceRequest,
    UpdateTaskRequest,
    UpdateWeddingRequest,
)
from backend.services.audit_service import record_audit
from backend.services.auth_service import ensure_utc, utc_now
from backend.services.notification_service import (
    get_org_owner_user_ids,
    notify_user,
    notify_users,
    notify_wedding_audience,
)

router = APIRouter(prefix="/api/v1", tags=["Workflows v1"])


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _safe_json(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return fallback


def _serialize_task(t: WeddingTask, user_map: dict[int, User], wedding_map: dict[int, Wedding]) -> dict[str, Any]:
    assignee = user_map.get(t.assigned_to_user_id) if t.assigned_to_user_id else None
    wedding = wedding_map.get(t.wedding_id)
    return {
        "id": t.id,
        "organisation_id": t.organisation_id,
        "wedding_id": t.wedding_id,
        "wedding_title": wedding.title if wedding else "",
        "function_id": t.function_id,
        "assigned_to_user_id": t.assigned_to_user_id,
        "assigned_to_name": assignee.full_name if assignee else None,
        "title": t.title,
        "description": t.description,
        "priority": t.priority,
        "status": t.status,
        "due_date": t.due_date,
        "completed_at": ensure_utc(t.completed_at).isoformat() if t.completed_at else None,
        "created_at": ensure_utc(t.created_at).isoformat() if t.created_at else None,
    }


def _serialize_announcement(a: WeddingAnnouncement) -> dict[str, Any]:
    return {
        "id": a.id,
        "wedding_id": a.wedding_id,
        "author_name": a.author_name,
        "author_role": a.author_role,
        "title": a.title,
        "body": a.body,
        "audience": a.audience,
        "created_at": ensure_utc(a.created_at).isoformat() if a.created_at else None,
    }


def _build_or_load_wedding_problem(db: Session, wedding: Wedding) -> SeatingProblem:
    """Convert stored wedding problem_json or GuestProfiles into a SeatingProblem for existing CP-SAT/Greedy solver."""
    stored = _safe_json(wedding.problem_json, {})
    if isinstance(stored, dict) and stored.get("guests") and stored.get("tables"):
        return SeatingProblem.from_dict(stored)

    profiles = db.scalars(
        select(GuestProfile)
        .where(GuestProfile.wedding_id == wedding.id)
        .order_by(GuestProfile.solver_guest_id.asc())
    ).all()
    prefs = db.scalars(
        select(SeatingPreference).where(SeatingPreference.wedding_id == wedding.id)
    ).all()
    pref_by_gp = {p.guest_profile_id: p for p in prefs if p.guest_profile_id}

    if len(profiles) >= 4:
        guests = []
        for gp in profiles:
            pr = pref_by_gp.get(gp.id)
            guests.append(
                Guest(
                    id=gp.solver_guest_id,
                    name=gp.full_name,
                    family_id=gp.family_id,
                    elderly=bool(pr.elderly_comfort) if pr else False,
                    wheelchair=bool(pr.wheelchair_accessible) if pr else False,
                )
            )
        num_tables = max(2, (len(guests) + 7) // 8)
        tables = [
            Table(
                id=i + 1,
                name=f"Table {i + 1}",
                capacity=8,
                accessible=(i == 0),
                near_heater=(i < 2),
                draught_free=(i < 2),
                wheelchair_spots=2 if i == 0 else None,
            )
            for i in range(num_tables)
        ]
        return SeatingProblem(name=wedding.title, guests=guests, tables=tables)

    return generate_wedding_scenario(
        num_guests=24,
        num_tables=4,
        table_capacity=8,
        seed=2026 + wedding.id,
        name=wedding.title,
    )


# ---------------------------------------------------------------------------
# D3 — ORGANISATION WORKFLOWS (Edit Wedding, Calendar, Functions, Tasks, Workload, Seating, Announcements)
# ---------------------------------------------------------------------------


@router.get("/org/calendar")
def org_calendar(
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("organisation")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Central chronological wedding & function calendar for the organisation."""
    assert ctx.organisation is not None
    weddings = db.scalars(
        select(Wedding)
        .where(Wedding.organisation_id == ctx.organisation.id)
        .order_by(Wedding.start_date.asc())
    ).all()
    wedding_map = {w.id: w for w in weddings}
    wedding_ids = list(wedding_map.keys())

    functions = (
        db.scalars(
            select(WeddingFunction)
            .where(WeddingFunction.wedding_id.in_(wedding_ids))
            .order_by(WeddingFunction.event_date.asc(), WeddingFunction.start_time.asc())
        ).all()
        if wedding_ids
        else []
    )
    assignments = (
        db.scalars(
            select(EmployeeAssignment).where(
                EmployeeAssignment.organisation_id == ctx.organisation.id
            )
        ).all()
        if wedding_ids
        else []
    )
    emp_profiles = db.scalars(
        select(EmployeeProfile)
        .options(joinedload(EmployeeProfile.user))
        .where(EmployeeProfile.organisation_id == ctx.organisation.id)
    ).all()
    emp_by_uid = {e.user_id: e for e in emp_profiles}

    events = []
    for fn in functions:
        w = wedding_map.get(fn.wedding_id)
        fn_staff = [
            {
                "employee_user_id": a.employee_user_id,
                "employee_code": emp_by_uid[a.employee_user_id].employee_code if a.employee_user_id in emp_by_uid else "",
                "full_name": emp_by_uid[a.employee_user_id].user.full_name if a.employee_user_id in emp_by_uid else "",
                "assignment_role": a.assignment_role,
                "responsibility": a.responsibility,
            }
            for a in assignments
            if a.wedding_id == fn.wedding_id and (a.function_id is None or a.function_id == fn.id)
        ]
        events.append(
            {
                "function_id": fn.id,
                "wedding_id": fn.wedding_id,
                "wedding_title": w.title if w else "",
                "couple_names": w.couple_names if w else "",
                "wedding_status": w.status if w else "upcoming",
                "function_name": fn.name,
                "event_date": fn.event_date,
                "start_time": fn.start_time,
                "end_time": fn.end_time,
                "venue": fn.venue,
                "status": fn.status,
                "notes": fn.notes,
                "assigned_employees": fn_staff,
            }
        )

    return {"events": events, "wedding_count": len(weddings)}


@router.get("/org/weddings/{wedding_id}")
def org_wedding_detail(
    wedding_id: int,
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("organisation")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id)
    functions = db.scalars(
        select(WeddingFunction)
        .where(WeddingFunction.wedding_id == wedding.id)
        .order_by(WeddingFunction.event_date.asc())
    ).all()
    guests = db.scalars(
        select(GuestProfile)
        .where(GuestProfile.wedding_id == wedding.id)
        .order_by(GuestProfile.solver_guest_id.asc())
    ).all()
    memberships = db.scalars(
        select(WeddingMembership)
        .options(joinedload(WeddingMembership.user))
        .where(WeddingMembership.wedding_id == wedding.id, WeddingMembership.is_active.is_(True))
    ).all()
    tasks = db.scalars(
        select(WeddingTask)
        .where(WeddingTask.wedding_id == wedding.id)
        .order_by(WeddingTask.created_at.desc())
    ).all()
    preferences = db.scalars(
        select(SeatingPreference)
        .where(SeatingPreference.wedding_id == wedding.id)
        .order_by(SeatingPreference.created_at.desc())
    ).all()
    announcements = db.scalars(
        select(WeddingAnnouncement)
        .where(WeddingAnnouncement.wedding_id == wedding.id)
        .order_by(WeddingAnnouncement.created_at.desc())
    ).all()

    user_ids = {t.assigned_to_user_id for t in tasks if t.assigned_to_user_id}
    users = db.scalars(select(User).where(User.id.in_(user_ids))).all() if user_ids else []
    user_map = {u.id: u for u in users}
    rsvp_by_uid = {m.user_id: m.rsvp_status for m in memberships}

    assignments_map = _safe_json(wedding.assignments_json, {})
    solver_summary = _safe_json(wedding.last_solver_summary_json, {})

    return {
        "wedding": {
            "id": wedding.id,
            "organisation_id": wedding.organisation_id,
            "title": wedding.title,
            "couple_names": wedding.couple_names,
            "city": wedding.city,
            "venue": wedding.venue,
            "start_date": wedding.start_date,
            "end_date": wedding.end_date,
            "status": wedding.status,
            "progress_pct": wedding.progress_pct,
        },
        "functions": [
            {
                "id": f.id,
                "name": f.name,
                "event_date": f.event_date,
                "start_time": f.start_time,
                "end_time": f.end_time,
                "venue": f.venue,
                "status": f.status,
                "notes": f.notes,
            }
            for f in functions
        ],
        "guests": [
            {
                "id": g.id,
                "solver_guest_id": g.solver_guest_id,
                "full_name": g.full_name,
                "email": g.email,
                "phone": g.phone,
                "family_id": g.family_id,
                "linked_user_id": g.linked_user_id,
                "rsvp_status": rsvp_by_uid.get(g.linked_user_id, "invited") if g.linked_user_id else "unlinked",
                "assigned_table_id": assignments_map.get(str(g.solver_guest_id)),
            }
            for g in guests
        ],
        "rsvp_summary": {
            "confirmed": sum(1 for m in memberships if m.member_role == "guest" and m.rsvp_status == "confirmed"),
            "pending": sum(1 for m in memberships if m.member_role == "guest" and m.rsvp_status == "pending"),
            "declined": sum(1 for m in memberships if m.member_role == "guest" and m.rsvp_status == "declined"),
            "total_linked_guests": sum(1 for m in memberships if m.member_role == "guest"),
        },
        "tasks": [_serialize_task(t, user_map, {wedding.id: wedding}) for t in tasks],
        "seating_preferences": [
            {
                "id": p.id,
                "guest_name": p.guest_name,
                "family_grouping_note": p.family_grouping_note,
                "elderly_comfort": p.elderly_comfort,
                "wheelchair_accessible": p.wheelchair_accessible,
                "conflict_note": p.conflict_note,
                "status": p.status,
            }
            for p in preferences
        ],
        "seating": {
            "assigned_count": len(assignments_map),
            "assignments": assignments_map,
            "last_solver_summary": solver_summary,
        },
        "announcements": [_serialize_announcement(a) for a in announcements],
    }


@router.patch("/org/weddings/{wedding_id}")
def org_update_wedding(
    wedding_id: int,
    payload: UpdateWeddingRequest,
    request: Request,
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("organisation")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id)
    schedule_changed = False
    for field in ("title", "couple_names", "city", "venue", "start_date", "end_date", "status", "progress_pct"):
        val = getattr(payload, field)
        if val is not None:
            if field in ("venue", "start_date", "end_date") and getattr(wedding, field) != val:
                schedule_changed = True
            setattr(wedding, field, val.strip() if isinstance(val, str) else val)

    if schedule_changed:
        notify_wedding_audience(
            db,
            wedding=wedding,
            audience="all",
            title=f"Schedule updated: {wedding.title}",
            message=f"Dates/venue updated to {wedding.start_date} – {wedding.end_date} at {wedding.venue}, {wedding.city}.",
            category="schedule",
            exclude_user_id=ctx.user.id,
        )
    record_audit(
        db,
        event_type="wedding.updated",
        actor_user=ctx.user,
        organisation_id=wedding.organisation_id,
        wedding_id=wedding.id,
        target_type="wedding",
        target_id=wedding.id,
        ip_address=_ip(request),
    )
    db.commit()
    db.refresh(wedding)
    return {
        "wedding": {
            "id": wedding.id,
            "organisation_id": wedding.organisation_id,
            "title": wedding.title,
            "couple_names": wedding.couple_names,
            "city": wedding.city,
            "venue": wedding.venue,
            "start_date": wedding.start_date,
            "end_date": wedding.end_date,
            "status": wedding.status,
            "progress_pct": wedding.progress_pct,
        }
    }


@router.delete("/org/weddings/{wedding_id}")
def org_delete_wedding(
    wedding_id: int,
    request: Request,
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("organisation")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Delete a wedding owned by the organisation along with its dependent wedding records."""
    wedding = assert_wedding_access(db, ctx, wedding_id)
    org_id = wedding.organisation_id
    deleted_title = wedding.title

    # Clean dependent rows in safe FK order (SQLite-safe even when PRAGMA foreign_keys=OFF)
    ticket_ids = list(
        db.scalars(select(SupportTicket.id).where(SupportTicket.wedding_id == wedding_id)).all()
    )
    if ticket_ids:
        db.execute(delete(SupportTicketMessage).where(SupportTicketMessage.ticket_id.in_(ticket_ids)))
    db.execute(delete(SupportTicket).where(SupportTicket.wedding_id == wedding_id))
    db.execute(delete(Notification).where(Notification.wedding_id == wedding_id))
    db.execute(delete(WeddingAnnouncement).where(WeddingAnnouncement.wedding_id == wedding_id))
    db.execute(delete(SeatingPreference).where(SeatingPreference.wedding_id == wedding_id))
    db.execute(delete(WeddingTask).where(WeddingTask.wedding_id == wedding_id))
    db.execute(delete(BudgetItem).where(BudgetItem.wedding_id == wedding_id))
    db.execute(delete(WeddingBudget).where(WeddingBudget.wedding_id == wedding_id))
    db.execute(delete(WeddingVendor).where(WeddingVendor.wedding_id == wedding_id))
    db.execute(delete(WeddingVenue).where(WeddingVenue.wedding_id == wedding_id))
    db.execute(delete(FunctionGuestInvitation).where(FunctionGuestInvitation.wedding_id == wedding_id))
    db.execute(delete(FamilyGroup).where(FamilyGroup.wedding_id == wedding_id))
    db.execute(delete(Invitation).where(Invitation.wedding_id == wedding_id))
    db.execute(delete(EmployeeAssignment).where(EmployeeAssignment.wedding_id == wedding_id))
    db.execute(delete(WeddingFunction).where(WeddingFunction.wedding_id == wedding_id))
    db.execute(delete(GuestProfile).where(GuestProfile.wedding_id == wedding_id))
    db.execute(delete(WeddingMembership).where(WeddingMembership.wedding_id == wedding_id))
    for log_row in db.scalars(select(AuditLog).where(AuditLog.wedding_id == wedding_id)).all():
        log_row.wedding_id = None

    db.delete(wedding)
    record_audit(
        db,
        event_type="wedding.deleted",
        actor_user=ctx.user,
        organisation_id=org_id,
        wedding_id=None,
        target_type="wedding",
        target_id=wedding_id,
        metadata={"title": deleted_title},
        ip_address=_ip(request),
    )
    db.commit()
    return {"deleted_wedding_id": wedding_id, "title": deleted_title}


@router.patch("/org/weddings/{wedding_id}/functions/{function_id}")
def org_update_function(
    wedding_id: int,
    function_id: int,
    payload: UpdateFunctionRequest,
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("organisation")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id)
    fn = db.get(WeddingFunction, function_id)
    if fn is None or fn.wedding_id != wedding.id:
        raise HTTPException(status_code=404, detail="Function not found in this wedding.")
    for field in ("name", "event_date", "start_time", "end_time", "venue", "status", "notes"):
        val = getattr(payload, field)
        if val is not None:
            setattr(fn, field, val.strip())
    notify_wedding_audience(
        db,
        wedding=wedding,
        audience="all",
        title=f"Function updated: {fn.name}",
        message=f"{fn.name} is scheduled on {fn.event_date} ({fn.start_time}–{fn.end_time}) at {fn.venue}.",
        category="schedule",
        exclude_user_id=ctx.user.id,
    )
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


@router.delete("/org/weddings/{wedding_id}/functions/{function_id}")
def org_delete_function(
    wedding_id: int,
    function_id: int,
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("organisation")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id)
    fn = db.get(WeddingFunction, function_id)
    if fn is None or fn.wedding_id != wedding.id:
        raise HTTPException(status_code=404, detail="Function not found in this wedding.")
    db.delete(fn)
    db.commit()
    return {"deleted": True, "function_id": function_id}


@router.post("/org/weddings/{wedding_id}/tasks", status_code=201)
def org_create_task(
    wedding_id: int,
    payload: CreateTaskRequest,
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("organisation")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id)
    assert ctx.organisation is not None

    assignee_user: User | None = None
    if payload.assigned_to_user_id is not None:
        emp = db.scalar(
            select(EmployeeProfile)
            .options(joinedload(EmployeeProfile.user))
            .where(
                EmployeeProfile.user_id == payload.assigned_to_user_id,
                EmployeeProfile.organisation_id == ctx.organisation.id,
                EmployeeProfile.is_active.is_(True),
            )
        )
        if emp is None:
            raise HTTPException(status_code=404, detail="Active employee not found in your organisation.")
        assignee_user = emp.user

    if payload.function_id is not None:
        fn = db.get(WeddingFunction, payload.function_id)
        if fn is None or fn.wedding_id != wedding.id:
            raise HTTPException(status_code=404, detail="Function does not belong to this wedding.")

    task = WeddingTask(
        organisation_id=ctx.organisation.id,
        wedding_id=wedding.id,
        function_id=payload.function_id,
        assigned_to_user_id=payload.assigned_to_user_id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        priority=payload.priority,
        status="pending",
        due_date=payload.due_date.strip() if payload.due_date else None,
        created_by_user_id=ctx.user.id,
    )
    db.add(task)
    db.flush()

    if assignee_user is not None:
        notify_user(
            db,
            user_id=assignee_user.id,
            title=f"New task assigned: {task.title}",
            message=f"You have been assigned '{task.title}' ({task.priority} priority) for {wedding.title}.",
            category="task",
            organisation_id=ctx.organisation.id,
            wedding_id=wedding.id,
        )

    db.commit()
    db.refresh(task)
    user_map = {assignee_user.id: assignee_user} if assignee_user else {}
    return {"task": _serialize_task(task, user_map, {wedding.id: wedding})}


@router.patch("/org/tasks/{task_id}")
def org_update_task(
    task_id: int,
    payload: UpdateTaskRequest,
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("organisation")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    task = db.get(WeddingTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    assert_org_ownership(ctx, task.organisation_id)

    if payload.assigned_to_user_id is not None:
        emp = db.scalar(
            select(EmployeeProfile).where(
                EmployeeProfile.user_id == payload.assigned_to_user_id,
                EmployeeProfile.organisation_id == task.organisation_id,
            )
        )
        if emp is None:
            raise HTTPException(status_code=404, detail="Employee not found in your organisation.")
        task.assigned_to_user_id = payload.assigned_to_user_id

    for field in ("title", "description", "priority", "due_date"):
        val = getattr(payload, field)
        if val is not None:
            setattr(task, field, val.strip())

    if payload.status is not None:
        task.status = payload.status
        task.completed_at = utc_now() if payload.status == "completed" else None

    if task.assigned_to_user_id:
        notify_user(
            db,
            user_id=task.assigned_to_user_id,
            title=f"Task updated: {task.title}",
            message=f"Task status is now '{task.status}' (priority: {task.priority}).",
            category="task",
            organisation_id=task.organisation_id,
            wedding_id=task.wedding_id,
        )
    db.commit()
    db.refresh(task)
    user_map = {}
    if task.assigned_to_user_id:
        u = db.get(User, task.assigned_to_user_id)
        if u:
            user_map[u.id] = u
    w = db.get(Wedding, task.wedding_id)
    return {"task": _serialize_task(task, user_map, {w.id: w} if w else {})}


@router.get("/org/employees/workload")
def org_employees_workload(
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("organisation")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    assert ctx.organisation is not None
    org_id = ctx.organisation.id
    profiles = db.scalars(
        select(EmployeeProfile)
        .options(joinedload(EmployeeProfile.user))
        .where(EmployeeProfile.organisation_id == org_id)
        .order_by(EmployeeProfile.employee_code.asc())
    ).all()
    assignments = db.scalars(
        select(EmployeeAssignment).where(EmployeeAssignment.organisation_id == org_id)
    ).all()
    tasks = db.scalars(select(WeddingTask).where(WeddingTask.organisation_id == org_id)).all()
    tickets = db.scalars(select(SupportTicket).where(SupportTicket.organisation_id == org_id)).all()

    rows = []
    for p in profiles:
        uid = p.user_id
        emp_weddings = {a.wedding_id for a in assignments if a.employee_user_id == uid}
        emp_tasks = [t for t in tasks if t.assigned_to_user_id == uid]
        emp_tickets = [tk for tk in tickets if tk.assigned_employee_user_id == uid]
        rows.append(
            {
                "user_id": uid,
                "employee_code": p.employee_code,
                "full_name": p.user.full_name,
                "designation": p.designation,
                "is_active": p.is_active,
                "weddings_assigned": len(emp_weddings),
                "open_tasks": sum(1 for t in emp_tasks if t.status != "completed"),
                "completed_tasks": sum(1 for t in emp_tasks if t.status == "completed"),
                "open_tickets": sum(1 for tk in emp_tickets if tk.status != "resolved"),
                "resolved_tickets": sum(1 for tk in emp_tickets if tk.status == "resolved"),
            }
        )
    return {"workload": rows}


@router.get("/org/weddings/{wedding_id}/seating")
def org_or_employee_get_wedding_seating(
    wedding_id: int,
    ctx: AuthContext = Depends(require_approved_organisation),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Load a wedding's SeatingProblem & saved assignments for Phase 1 / Phase 2 Seating Studio."""
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=True, allow_couple=False)
    problem = _build_or_load_wedding_problem(db, wedding)
    return {
        "wedding": {
            "id": wedding.id,
            "title": wedding.title,
            "couple_names": wedding.couple_names,
        },
        "problem": problem.to_dict(),
        "assignments": _safe_json(wedding.assignments_json, {}),
        "last_solver_summary": _safe_json(wedding.last_solver_summary_json, {}),
    }


@router.post("/org/weddings/{wedding_id}/seating/solve")
def org_or_employee_solve_wedding_seating(
    wedding_id: int,
    payload: SolveWeddingSeatingRequest,
    request: Request,
    ctx: AuthContext = Depends(require_approved_organisation),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Invoke existing CP-SAT/Greedy solver via SOLVER_STRATEGIES (without altering solver files) and persist results."""
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=True, allow_couple=False)
    problem = _build_or_load_wedding_problem(db, wedding)
    strategy = SOLVER_STRATEGIES.get(payload.solver)
    if strategy is None:
        raise HTTPException(status_code=400, detail=f"Unsupported solver '{payload.solver}'.")
    result = strategy.solve(
        problem,
        time_limit_seconds=payload.time_limit_seconds,
    )
    assignments = {str(gid): tid for gid, tid in result.assignments.items()}
    summary = {
        "solver": result.solver_name,
        "feasible": result.feasible,
        "status": result.status,
        "total_penalty": result.breakdown.total_penalty if result.breakdown else 0,
        "solve_time_ms": round(result.solve_time_ms, 3),
        "guest_count": len(problem.guests),
        "table_count": len(problem.tables),
        "solved_at": utc_now().isoformat(),
    }
    wedding.problem_json = json.dumps(problem.to_dict())
    wedding.assignments_json = json.dumps(assignments)
    wedding.last_solver_summary_json = json.dumps(summary)

    notify_wedding_audience(
        db,
        wedding=wedding,
        audience="all",
        title=f"Seating updated for {wedding.title}",
        message=f"Seating arrangement was optimised using {result.solver_name} ({len(assignments)} guests seated).",
        category="seating",
        exclude_user_id=ctx.user.id,
    )
    record_audit(
        db,
        event_type="seating.solved",
        actor_user=ctx.user,
        organisation_id=wedding.organisation_id,
        wedding_id=wedding.id,
        target_type="wedding",
        target_id=wedding.id,
        ip_address=_ip(request),
        metadata={"solver": result.solver_name, "feasible": result.feasible},
    )
    db.commit()
    return {"summary": summary, "assignments": assignments}


@router.patch("/org/seating-preferences/{pref_id}")
def org_update_seating_preference_status(
    pref_id: int,
    payload: UpdateSeatingPreferenceRequest,
    ctx: AuthContext = Depends(require_approved_organisation),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    pref = db.get(SeatingPreference, pref_id)
    if pref is None:
        raise HTTPException(status_code=404, detail="Seating preference not found.")
    wedding = assert_wedding_access(db, ctx, pref.wedding_id, allow_employee=True, allow_couple=False)
    pref.status = payload.status
    if pref.submitted_by_user_id:
        notify_user(
            db,
            user_id=pref.submitted_by_user_id,
            title=f"Seating preference {payload.status}",
            message=f"Your seating preference for {pref.guest_name} ({wedding.title}) was marked '{payload.status}'.",
            category="seating",
            organisation_id=wedding.organisation_id,
            wedding_id=wedding.id,
        )
    db.commit()
    return {"id": pref.id, "status": pref.status}


@router.post("/org/weddings/{wedding_id}/announcements", status_code=201)
def org_or_staff_post_announcement(
    wedding_id: int,
    payload: CreateAnnouncementRequest,
    ctx: AuthContext = Depends(require_approved_organisation),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=True, allow_couple=False)
    ann = WeddingAnnouncement(
        organisation_id=wedding.organisation_id,
        wedding_id=wedding.id,
        author_user_id=ctx.user.id,
        author_role=ctx.role_code,
        author_name=ctx.user.full_name,
        title=payload.title.strip(),
        body=payload.body.strip(),
        audience=payload.audience,
    )
    db.add(ann)
    db.flush()
    notify_wedding_audience(
        db,
        wedding=wedding,
        audience=payload.audience,
        title=f"Announcement: {ann.title}",
        message=ann.body[:240],
        category="announcement",
        exclude_user_id=ctx.user.id,
    )
    db.commit()
    db.refresh(ann)
    return {"announcement": _serialize_announcement(ann)}


# ---------------------------------------------------------------------------
# D4 — EMPLOYEE TASKS & WORK HISTORY
# ---------------------------------------------------------------------------


@router.get("/employee/tasks")
def employee_list_tasks(
    status: str | None = Query(default=None),
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("employee")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    assert ctx.organisation is not None
    stmt = (
        select(WeddingTask)
        .where(
            WeddingTask.assigned_to_user_id == ctx.user.id,
            WeddingTask.organisation_id == ctx.organisation.id,
        )
        .order_by(WeddingTask.due_date.asc(), WeddingTask.created_at.desc())
    )
    if status:
        stmt = stmt.where(WeddingTask.status == status.lower())
    tasks = db.scalars(stmt).all()
    wids = {t.wedding_id for t in tasks}
    weddings = db.scalars(select(Wedding).where(Wedding.id.in_(wids))).all() if wids else []
    wmap = {w.id: w for w in weddings}
    return {
        "tasks": [_serialize_task(t, {ctx.user.id: ctx.user}, wmap) for t in tasks],
        "summary": {
            "pending": sum(1 for t in tasks if t.status == "pending"),
            "in_progress": sum(1 for t in tasks if t.status == "in_progress"),
            "completed": sum(1 for t in tasks if t.status == "completed"),
        },
    }


@router.patch("/employee/tasks/{task_id}")
def employee_update_own_task(
    task_id: int,
    payload: UpdateTaskRequest,
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("employee")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    task = db.get(WeddingTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    assert_org_ownership(ctx, task.organisation_id)
    if task.assigned_to_user_id != ctx.user.id:
        raise HTTPException(status_code=403, detail="You can only update tasks assigned to you.")
    if payload.status is None:
        raise HTTPException(status_code=400, detail="Status is required.")

    task.status = payload.status
    task.completed_at = utc_now() if payload.status == "completed" else None

    owner_ids = get_org_owner_user_ids(db, task.organisation_id)
    notify_users(
        db,
        user_ids=owner_ids,
        title=f"Task '{task.title}' marked {task.status}",
        message=f"{ctx.user.full_name} updated task '{task.title}' to '{task.status}'.",
        category="task",
        organisation_id=task.organisation_id,
        wedding_id=task.wedding_id,
        exclude_user_id=ctx.user.id,
    )
    db.commit()
    db.refresh(task)
    w = db.get(Wedding, task.wedding_id)
    return {"task": _serialize_task(task, {ctx.user.id: ctx.user}, {w.id: w} if w else {})}


# ---------------------------------------------------------------------------
# D5 — BRIDE / GROOM SHARED WEDDING WORKSPACE (Profile, Preferences, Seating, Announcements)
# ---------------------------------------------------------------------------


@router.patch("/couple/weddings/{wedding_id}")
def couple_update_wedding_profile(
    wedding_id: int,
    payload: CoupleUpdateWeddingRequest,
    ctx: AuthContext = Depends(require_roles("bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(
        db, ctx, wedding_id, allow_employee=False, allow_couple=True, allow_guest=False
    )
    if payload.title is not None:
        wedding.title = payload.title.strip()
    if payload.couple_names is not None:
        wedding.couple_names = payload.couple_names.strip()
    if payload.venue is not None:
        wedding.venue = payload.venue.strip()
    db.commit()
    db.refresh(wedding)
    return {
        "wedding": {
            "id": wedding.id,
            "title": wedding.title,
            "couple_names": wedding.couple_names,
            "city": wedding.city,
            "venue": wedding.venue,
            "start_date": wedding.start_date,
            "end_date": wedding.end_date,
            "status": wedding.status,
            "progress_pct": wedding.progress_pct,
        }
    }


@router.get("/couple/weddings/{wedding_id}/workspace")
def couple_full_workspace(
    wedding_id: int,
    ctx: AuthContext = Depends(require_roles("bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Consistent shared wedding workspace for both independent Bride and Groom accounts."""
    wedding = assert_wedding_access(
        db, ctx, wedding_id, allow_employee=False, allow_couple=True, allow_guest=False
    )
    functions = db.scalars(
        select(WeddingFunction)
        .where(WeddingFunction.wedding_id == wedding.id)
        .order_by(WeddingFunction.event_date.asc(), WeddingFunction.start_time.asc())
    ).all()
    guests = db.scalars(
        select(GuestProfile)
        .where(GuestProfile.wedding_id == wedding.id)
        .order_by(GuestProfile.solver_guest_id.asc())
    ).all()
    memberships = db.scalars(
        select(WeddingMembership).where(
            WeddingMembership.wedding_id == wedding.id,
            WeddingMembership.is_active.is_(True),
        )
    ).all()
    invitations = db.scalars(
        select(Invitation)
        .where(Invitation.wedding_id == wedding.id, Invitation.invite_type == "guest")
        .order_by(Invitation.created_at.desc())
    ).all()
    preferences = db.scalars(
        select(SeatingPreference)
        .where(SeatingPreference.wedding_id == wedding.id)
        .order_by(SeatingPreference.created_at.desc())
    ).all()
    announcements = db.scalars(
        select(WeddingAnnouncement)
        .where(
            WeddingAnnouncement.wedding_id == wedding.id,
            WeddingAnnouncement.audience.in_(("all", "couple")),
        )
        .order_by(WeddingAnnouncement.created_at.desc())
    ).all()

    rsvp_by_uid = {m.user_id: m.rsvp_status for m in memberships}
    assignments_map = _safe_json(wedding.assignments_json, {})
    problem_data = _safe_json(wedding.problem_json, {})
    table_names = {
        str(t.get("id")): t.get("name", f"Table {t.get('id')}")
        for t in (problem_data.get("tables") or [])
        if isinstance(t, dict)
    }

    return {
        "wedding": {
            "id": wedding.id,
            "title": wedding.title,
            "couple_names": wedding.couple_names,
            "city": wedding.city,
            "venue": wedding.venue,
            "start_date": wedding.start_date,
            "end_date": wedding.end_date,
            "status": wedding.status,
            "progress_pct": wedding.progress_pct,
        },
        "functions": [
            {
                "id": f.id,
                "name": f.name,
                "event_date": f.event_date,
                "start_time": f.start_time,
                "end_time": f.end_time,
                "venue": f.venue,
                "status": f.status,
                "notes": f.notes,
            }
            for f in functions
        ],
        "guests": [
            {
                "id": g.id,
                "solver_guest_id": g.solver_guest_id,
                "full_name": g.full_name,
                "email": g.email,
                "phone": g.phone,
                "family_id": g.family_id,
                "rsvp_status": rsvp_by_uid.get(g.linked_user_id, "invited") if g.linked_user_id else "unlinked",
                "assigned_table_id": assignments_map.get(str(g.solver_guest_id)),
                "assigned_table_name": table_names.get(
                    str(assignments_map.get(str(g.solver_guest_id))),
                    f"Table {assignments_map.get(str(g.solver_guest_id))}"
                    if assignments_map.get(str(g.solver_guest_id))
                    else None,
                ),
            }
            for g in guests
        ],
        "rsvp_summary": {
            "confirmed": sum(1 for m in memberships if m.member_role == "guest" and m.rsvp_status == "confirmed"),
            "pending": sum(1 for m in memberships if m.member_role == "guest" and m.rsvp_status == "pending"),
            "declined": sum(1 for m in memberships if m.member_role == "guest" and m.rsvp_status == "declined"),
            "total_guests": len(guests),
        },
        "guest_invitations": [
            {
                "id": i.id,
                "intended_name": i.intended_name,
                "intended_phone": i.intended_phone,
                "intended_email": i.intended_email,
                "code_prefix": i.code_prefix,
                "status": i.status,
                "expires_at": ensure_utc(i.expires_at).isoformat() if i.expires_at else None,
            }
            for i in invitations
        ],
        "seating_preferences": [
            {
                "id": p.id,
                "guest_profile_id": p.guest_profile_id,
                "guest_name": p.guest_name,
                "family_grouping_note": p.family_grouping_note,
                "elderly_comfort": p.elderly_comfort,
                "wheelchair_accessible": p.wheelchair_accessible,
                "conflict_note": p.conflict_note,
                "status": p.status,
            }
            for p in preferences
        ],
        "seating_summary": _safe_json(wedding.last_solver_summary_json, {}),
        "seating_assignments_count": len(assignments_map),
        "announcements": [_serialize_announcement(a) for a in announcements],
    }


@router.delete("/couple/weddings/{wedding_id}/guests/{guest_profile_id}")
def couple_remove_guest(
    wedding_id: int,
    guest_profile_id: int,
    ctx: AuthContext = Depends(require_roles("bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(
        db, ctx, wedding_id, allow_employee=False, allow_couple=True, allow_guest=False
    )
    gp = db.get(GuestProfile, guest_profile_id)
    if gp is None or gp.wedding_id != wedding.id:
        raise HTTPException(status_code=404, detail="Guest not found in your wedding.")
    db.delete(gp)
    db.commit()
    return {"deleted": True, "guest_profile_id": guest_profile_id}


@router.post("/couple/weddings/{wedding_id}/seating-preferences", status_code=201)
def couple_submit_seating_preference(
    wedding_id: int,
    payload: CreateSeatingPreferenceRequest,
    ctx: AuthContext = Depends(require_roles("bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(
        db, ctx, wedding_id, allow_employee=False, allow_couple=True, allow_guest=False
    )
    if payload.guest_profile_id is not None:
        gp = db.get(GuestProfile, payload.guest_profile_id)
        if gp is None or gp.wedding_id != wedding.id:
            raise HTTPException(status_code=404, detail="Guest profile not found in this wedding.")

    pref = SeatingPreference(
        wedding_id=wedding.id,
        guest_profile_id=payload.guest_profile_id,
        guest_name=payload.guest_name.strip(),
        submitted_by_user_id=ctx.user.id,
        family_grouping_note=payload.family_grouping_note.strip(),
        elderly_comfort=payload.elderly_comfort,
        wheelchair_accessible=payload.wheelchair_accessible,
        conflict_note=payload.conflict_note.strip(),
        status="pending",
    )
    db.add(pref)
    db.flush()

    notify_wedding_audience(
        db,
        wedding=wedding,
        audience="staff",
        title=f"New seating preference: {pref.guest_name}",
        message=f"{ctx.user.full_name} ({ctx.role_code}) submitted seating preferences for {pref.guest_name} in {wedding.title}.",
        category="seating",
        exclude_user_id=ctx.user.id,
    )
    db.commit()
    db.refresh(pref)
    return {
        "preference": {
            "id": pref.id,
            "wedding_id": pref.wedding_id,
            "guest_name": pref.guest_name,
            "family_grouping_note": pref.family_grouping_note,
            "elderly_comfort": pref.elderly_comfort,
            "wheelchair_accessible": pref.wheelchair_accessible,
            "conflict_note": pref.conflict_note,
            "status": pref.status,
        }
    }


# ---------------------------------------------------------------------------
# D6 — GUEST PRIVACY-SAFE DETAIL (Own Table, Permitted Family Seating Only, Announcements, Schedule)
# ---------------------------------------------------------------------------


@router.get("/guest/weddings/{wedding_id}/experience")
def guest_wedding_experience(
    wedding_id: int,
    ctx: AuthContext = Depends(require_roles("guest")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Privacy-safe guest view: own table, same-family seating ONLY (never exposing other guests' private info)."""
    wedding = assert_wedding_access(
        db, ctx, wedding_id, allow_employee=False, allow_couple=False, allow_guest=True
    )
    membership = db.scalar(
        select(WeddingMembership).where(
            WeddingMembership.wedding_id == wedding.id,
            WeddingMembership.user_id == ctx.user.id,
            WeddingMembership.member_role == "guest",
            WeddingMembership.is_active.is_(True),
        )
    )
    assert membership is not None

    functions = db.scalars(
        select(WeddingFunction)
        .where(WeddingFunction.wedding_id == wedding.id)
        .order_by(WeddingFunction.event_date.asc(), WeddingFunction.start_time.asc())
    ).all()
    announcements = db.scalars(
        select(WeddingAnnouncement)
        .where(
            WeddingAnnouncement.wedding_id == wedding.id,
            WeddingAnnouncement.audience.in_(("all", "guests")),
        )
        .order_by(WeddingAnnouncement.created_at.desc())
    ).all()

    assignments_map = _safe_json(wedding.assignments_json, {})
    problem_data = _safe_json(wedding.problem_json, {})
    table_names = {
        str(t.get("id")): t.get("name", f"Table {t.get('id')}")
        for t in (problem_data.get("tables") or [])
        if isinstance(t, dict)
    }

    my_table_id = (
        assignments_map.get(str(membership.solver_guest_id))
        if membership.solver_guest_id is not None
        else None
    )
    my_table_name = table_names.get(str(my_table_id), f"Table {my_table_id}") if my_table_id else None

    # Privacy-safe family seating: ONLY share first/full name & table for guests in the EXACT same family_id
    my_profile = (
        db.scalar(
            select(GuestProfile).where(
                GuestProfile.wedding_id == wedding.id,
                GuestProfile.solver_guest_id == membership.solver_guest_id,
            )
        )
        if membership.solver_guest_id is not None
        else None
    )
    family_members = []
    if my_profile and my_profile.family_id:
        same_family = db.scalars(
            select(GuestProfile).where(
                GuestProfile.wedding_id == wedding.id,
                GuestProfile.family_id == my_profile.family_id,
            )
        ).all()
        for fm in same_family:
            ft_id = assignments_map.get(str(fm.solver_guest_id))
            family_members.append(
                {
                    "full_name": fm.full_name,
                    "is_self": fm.solver_guest_id == membership.solver_guest_id,
                    "assigned_table_id": ft_id,
                    "assigned_table_name": table_names.get(str(ft_id), f"Table {ft_id}") if ft_id else None,
                    "seated_together": (ft_id is not None and ft_id == my_table_id),
                }
            )

    return {
        "wedding": {
            "id": wedding.id,
            "title": wedding.title,
            "couple_names": wedding.couple_names,
            "city": wedding.city,
            "venue": wedding.venue,
            "start_date": wedding.start_date,
            "end_date": wedding.end_date,
            "status": wedding.status,
        },
        "rsvp_status": membership.rsvp_status,
        "seating": {
            "solver_guest_id": membership.solver_guest_id,
            "assigned_table_id": my_table_id,
            "assigned_table_name": my_table_name,
            "family_id": my_profile.family_id if my_profile else None,
            "family_members": family_members,
            "all_family_together": bool(family_members)
            and all(m["seated_together"] for m in family_members if m["assigned_table_id"] is not None),
        },
        "functions": [
            {
                "id": f.id,
                "name": f.name,
                "event_date": f.event_date,
                "start_time": f.start_time,
                "end_time": f.end_time,
                "venue": f.venue,
                "status": f.status,
                "notes": f.notes,
            }
            for f in functions
        ],
        "announcements": [_serialize_announcement(a) for a in announcements],
    }
