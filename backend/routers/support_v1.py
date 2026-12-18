"""Phase D7 Central Multi-Role Support Ticket System (/api/v1/support/*)."""

from __future__ import annotations

import uuid
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from backend.core.database import get_db
from backend.core.rbac import (
    AuthContext,
    assert_org_ownership,
    assert_wedding_access,
    get_current_auth_context,
)
from backend.models import (
    EmployeeAssignment,
    EmployeeProfile,
    SupportTicket,
    SupportTicketMessage,
    User,
    Wedding,
    WeddingMembership,
)
from backend.services.audit_service import record_audit
from backend.services.auth_service import ensure_utc, utc_now
from backend.services.notification_service import (
    get_org_owner_user_ids,
    notify_user,
    notify_users,
)

router = APIRouter(prefix="/api/v1/support", tags=["Support Tickets v1"])


class CreateTicketRequest(BaseModel):
    wedding_id: int
    category: Literal[
        "seating", "food_catering", "vendors", "schedule", "venue", "invitation", "general"
    ] = "general"
    subject: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=5, max_length=4000)
    priority: Literal["low", "medium", "high", "urgent"] = "medium"
    solver_guest_id: Optional[int] = None


class UpdateTicketRequest(BaseModel):
    status: Optional[Literal["open", "in_progress", "resolved"]] = None
    priority: Optional[Literal["low", "medium", "high", "urgent"]] = None
    assigned_employee_user_id: Optional[int] = None


class CreateTicketMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=3000)


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _next_ticket_code(db: Session) -> str:
    count = db.scalar(select(func.count(SupportTicket.id))) or 0
    candidate = f"SHN-{int(count) + 1:04d}"
    if db.scalar(select(SupportTicket.id).where(SupportTicket.ticket_code == candidate)) is None:
        return candidate
    return f"SHN-{uuid.uuid4().hex[:6].upper()}"


def _assert_ticket_view_access(db: Session, ctx: AuthContext, ticket: SupportTicket) -> None:
    """Enforce strict role- and tenant-scoped ticket visibility."""
    if ctx.role_code == "admin":
        return
    if ctx.role_code == "organisation":
        assert_org_ownership(ctx, ticket.organisation_id)
        return
    if ctx.role_code == "employee":
        assert_org_ownership(ctx, ticket.organisation_id)
        if ticket.assigned_employee_user_id != ctx.user.id and ticket.created_by_user_id != ctx.user.id:
            raise HTTPException(
                status_code=403,
                detail="Employees can only view support tickets assigned to them.",
            )
        return
    if ctx.role_code in {"bride", "groom"}:
        assert_wedding_access(
            db, ctx, ticket.wedding_id, allow_employee=False, allow_couple=True, allow_guest=False
        )
        return
    if ctx.role_code == "guest":
        if ticket.created_by_user_id != ctx.user.id:
            raise HTTPException(status_code=403, detail="Guests can only view their own support tickets.")
        return
    raise HTTPException(status_code=403, detail="Access denied.")


def _serialize_ticket(
    t: SupportTicket,
    *,
    user_map: dict[int, User],
    wedding_map: dict[int, Wedding],
    emp_code_map: dict[int, str],
    include_messages: bool = False,
) -> dict[str, Any]:
    creator = user_map.get(t.created_by_user_id)
    assignee = user_map.get(t.assigned_employee_user_id) if t.assigned_employee_user_id else None
    wedding = wedding_map.get(t.wedding_id)
    out: dict[str, Any] = {
        "id": t.id,
        "ticket_code": t.ticket_code,
        "organisation_id": t.organisation_id,
        "wedding_id": t.wedding_id,
        "wedding_title": wedding.title if wedding else "",
        "created_by_user_id": t.created_by_user_id,
        "creator_name": creator.full_name if creator else "",
        "creator_role": t.creator_role,
        "category": t.category,
        "subject": t.subject,
        "description": t.description,
        "priority": t.priority,
        "status": t.status,
        "assigned_employee_user_id": t.assigned_employee_user_id,
        "assigned_employee_name": assignee.full_name if assignee else None,
        "assigned_employee_code": emp_code_map.get(t.assigned_employee_user_id) if t.assigned_employee_user_id else None,
        "solver_guest_id": t.solver_guest_id,
        "created_at": ensure_utc(t.created_at).isoformat() if t.created_at else None,
        "updated_at": ensure_utc(t.updated_at).isoformat() if t.updated_at else None,
        "resolved_at": ensure_utc(t.resolved_at).isoformat() if t.resolved_at else None,
    }
    if include_messages:
        out["messages"] = [
            {
                "id": m.id,
                "sender_user_id": m.sender_user_id,
                "sender_role": m.sender_role,
                "sender_name": m.sender_name,
                "message": m.message,
                "created_at": ensure_utc(m.created_at).isoformat() if m.created_at else None,
            }
            for m in (t.messages or [])
        ]
    return out


@router.get("/meta")
def support_meta(
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return weddings & assignable employees permitted for the current user's support UI."""
    weddings: list[Wedding] = []
    assignable_employees: list[dict[str, Any]] = []

    if ctx.role_code == "admin":
        weddings = list(db.scalars(select(Wedding).order_by(Wedding.created_at.desc())).all())
        emps = db.scalars(
            select(EmployeeProfile)
            .options(joinedload(EmployeeProfile.user))
            .where(EmployeeProfile.is_active.is_(True))
        ).all()
        assignable_employees = [
            {
                "user_id": e.user_id,
                "organisation_id": e.organisation_id,
                "employee_code": e.employee_code,
                "full_name": e.user.full_name,
            }
            for e in emps
        ]
    elif ctx.role_code == "organisation":
        if ctx.organisation and ctx.organisation.approval_status == "APPROVED":
            weddings = list(
                db.scalars(select(Wedding).where(Wedding.organisation_id == ctx.organisation.id)).all()
            )
            emps = db.scalars(
                select(EmployeeProfile)
                .options(joinedload(EmployeeProfile.user))
                .where(
                    EmployeeProfile.organisation_id == ctx.organisation.id,
                    EmployeeProfile.is_active.is_(True),
                )
            ).all()
            assignable_employees = [
                {
                    "user_id": e.user_id,
                    "organisation_id": e.organisation_id,
                    "employee_code": e.employee_code,
                    "full_name": e.user.full_name,
                }
                for e in emps
            ]
    elif ctx.role_code == "employee":
        if ctx.organisation and ctx.organisation.approval_status == "APPROVED":
            wids = list(
                db.scalars(
                    select(EmployeeAssignment.wedding_id).where(
                        EmployeeAssignment.employee_user_id == ctx.user.id,
                        EmployeeAssignment.organisation_id == ctx.organisation.id,
                    )
                ).all()
            )
            if wids:
                weddings = list(db.scalars(select(Wedding).where(Wedding.id.in_(set(wids)))).all())
    elif ctx.role_code in {"bride", "groom", "guest"}:
        wids = list(
            db.scalars(
                select(WeddingMembership.wedding_id).where(
                    WeddingMembership.user_id == ctx.user.id,
                    WeddingMembership.is_active.is_(True),
                )
            ).all()
        )
        if wids:
            weddings = list(db.scalars(select(Wedding).where(Wedding.id.in_(set(wids)))).all())

    return {
        "weddings": [{"id": w.id, "title": w.title, "organisation_id": w.organisation_id} for w in weddings],
        "assignable_employees": assignable_employees,
        "can_assign": ctx.role_code in {"admin", "organisation"},
        "can_update_status": ctx.role_code in {"admin", "organisation", "employee"},
    }


@router.post("/tickets", status_code=201)
def create_support_ticket(
    payload: CreateTicketRequest,
    request: Request,
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(
        db, ctx, payload.wedding_id, allow_employee=True, allow_couple=True, allow_guest=True
    )

    # Auto-assign to wedding head employee if one exists
    head_assignment = db.scalar(
        select(EmployeeAssignment).where(
            EmployeeAssignment.wedding_id == wedding.id,
            EmployeeAssignment.assignment_role == "head",
        )
    )
    auto_assignee = head_assignment.employee_user_id if head_assignment else None

    ticket = SupportTicket(
        ticket_code=_next_ticket_code(db),
        organisation_id=wedding.organisation_id,
        wedding_id=wedding.id,
        created_by_user_id=ctx.user.id,
        creator_role=ctx.role_code,
        category=payload.category,
        subject=payload.subject.strip(),
        description=payload.description.strip(),
        priority=payload.priority,
        status="open",
        assigned_employee_user_id=auto_assignee,
        solver_guest_id=payload.solver_guest_id,
    )
    db.add(ticket)
    db.flush()

    db.add(
        SupportTicketMessage(
            ticket_id=ticket.id,
            sender_user_id=ctx.user.id,
            sender_role=ctx.role_code,
            sender_name=ctx.user.full_name,
            message=payload.description.strip(),
        )
    )

    notify_targets = set(get_org_owner_user_ids(db, wedding.organisation_id))
    if auto_assignee:
        notify_targets.add(auto_assignee)
    notify_users(
        db,
        user_ids=notify_targets,
        title=f"New support ticket {ticket.ticket_code}: {ticket.subject}",
        message=f"{ctx.user.full_name} ({ctx.role_code}) raised a {ticket.category} ticket for {wedding.title}.",
        category="support",
        organisation_id=wedding.organisation_id,
        wedding_id=wedding.id,
        exclude_user_id=ctx.user.id,
    )
    record_audit(
        db,
        event_type="support.ticket_created",
        actor_user=ctx.user,
        organisation_id=wedding.organisation_id,
        wedding_id=wedding.id,
        target_type="support_ticket",
        target_id=ticket.ticket_code,
        ip_address=_ip(request),
    )
    db.commit()
    db.refresh(ticket)

    user_ids = {ticket.created_by_user_id} | ({auto_assignee} if auto_assignee else set())
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
    emp_codes = {
        e.user_id: e.employee_code
        for e in db.scalars(select(EmployeeProfile).where(EmployeeProfile.user_id.in_(user_ids))).all()
    }
    return {
        "ticket": _serialize_ticket(
            ticket,
            user_map=users,
            wedding_map={wedding.id: wedding},
            emp_code_map=emp_codes,
            include_messages=True,
        )
    }


@router.get("/tickets")
def list_support_tickets(
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    wedding_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(SupportTicket).order_by(SupportTicket.updated_at.desc())

    if ctx.role_code == "admin":
        pass
    elif ctx.role_code == "organisation":
        if ctx.organisation is None or ctx.organisation.approval_status != "APPROVED":
            raise HTTPException(status_code=403, detail="Approved organisation required.")
        stmt = stmt.where(SupportTicket.organisation_id == ctx.organisation.id)
    elif ctx.role_code == "employee":
        if ctx.organisation is None or ctx.organisation.approval_status != "APPROVED":
            raise HTTPException(status_code=403, detail="Approved organisation required.")
        stmt = stmt.where(
            SupportTicket.organisation_id == ctx.organisation.id,
            SupportTicket.assigned_employee_user_id == ctx.user.id,
        )
    elif ctx.role_code in {"bride", "groom"}:
        my_wids = list(
            db.scalars(
                select(WeddingMembership.wedding_id).where(
                    WeddingMembership.user_id == ctx.user.id,
                    WeddingMembership.member_role == ctx.role_code,
                    WeddingMembership.is_active.is_(True),
                )
            ).all()
        )
        if not my_wids:
            return {"total": 0, "page": page, "page_size": page_size, "tickets": []}
        stmt = stmt.where(SupportTicket.wedding_id.in_(my_wids))
    elif ctx.role_code == "guest":
        stmt = stmt.where(SupportTicket.created_by_user_id == ctx.user.id)
    else:
        raise HTTPException(status_code=403, detail="Access denied.")

    if status:
        stmt = stmt.where(SupportTicket.status == status.lower())
    if category:
        stmt = stmt.where(SupportTicket.category == category.lower())
    if priority:
        stmt = stmt.where(SupportTicket.priority == priority.lower())
    if wedding_id:
        stmt = stmt.where(SupportTicket.wedding_id == wedding_id)

    all_rows = list(db.scalars(stmt).all())
    total = len(all_rows)
    start = (page - 1) * page_size
    rows = all_rows[start : start + page_size]

    user_ids = {t.created_by_user_id for t in rows} | {
        t.assigned_employee_user_id for t in rows if t.assigned_employee_user_id
    }
    wids = {t.wedding_id for t in rows}
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()} if user_ids else {}
    weddings = {w.id: w for w in db.scalars(select(Wedding).where(Wedding.id.in_(wids))).all()} if wids else {}
    emp_codes = (
        {
            e.user_id: e.employee_code
            for e in db.scalars(select(EmployeeProfile).where(EmployeeProfile.user_id.in_(user_ids))).all()
        }
        if user_ids
        else {}
    )

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "tickets": [
            _serialize_ticket(t, user_map=users, wedding_map=weddings, emp_code_map=emp_codes)
            for t in rows
        ],
    }


@router.get("/tickets/{ticket_id}")
def get_support_ticket_detail(
    ticket_id: int,
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = db.scalar(
        select(SupportTicket)
        .options(joinedload(SupportTicket.messages))
        .where(SupportTicket.id == ticket_id)
    )
    if ticket is None:
        raise HTTPException(status_code=404, detail="Support ticket not found.")
    _assert_ticket_view_access(db, ctx, ticket)

    user_ids = {ticket.created_by_user_id} | (
        {ticket.assigned_employee_user_id} if ticket.assigned_employee_user_id else set()
    )
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
    wedding = db.get(Wedding, ticket.wedding_id)
    emp_codes = {
        e.user_id: e.employee_code
        for e in db.scalars(select(EmployeeProfile).where(EmployeeProfile.user_id.in_(user_ids))).all()
    }
    return {
        "ticket": _serialize_ticket(
            ticket,
            user_map=users,
            wedding_map={wedding.id: wedding} if wedding else {},
            emp_code_map=emp_codes,
            include_messages=True,
        )
    }


@router.post("/tickets/{ticket_id}/messages", status_code=201)
def add_ticket_message(
    ticket_id: int,
    payload: CreateTicketMessageRequest,
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = db.get(SupportTicket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Support ticket not found.")
    _assert_ticket_view_access(db, ctx, ticket)

    msg = SupportTicketMessage(
        ticket_id=ticket.id,
        sender_user_id=ctx.user.id,
        sender_role=ctx.role_code,
        sender_name=ctx.user.full_name,
        message=payload.message.strip(),
    )
    db.add(msg)
    ticket.updated_at = utc_now()

    targets = {ticket.created_by_user_id}
    if ticket.assigned_employee_user_id:
        targets.add(ticket.assigned_employee_user_id)
    targets.update(get_org_owner_user_ids(db, ticket.organisation_id))
    notify_users(
        db,
        user_ids=targets,
        title=f"New reply on {ticket.ticket_code}",
        message=f"{ctx.user.full_name} ({ctx.role_code}) replied on '{ticket.subject}'.",
        category="support",
        organisation_id=ticket.organisation_id,
        wedding_id=ticket.wedding_id,
        exclude_user_id=ctx.user.id,
    )
    db.commit()
    db.refresh(msg)
    return {
        "message": {
            "id": msg.id,
            "sender_user_id": msg.sender_user_id,
            "sender_role": msg.sender_role,
            "sender_name": msg.sender_name,
            "message": msg.message,
            "created_at": ensure_utc(msg.created_at).isoformat() if msg.created_at else None,
        }
    }


@router.patch("/tickets/{ticket_id}")
def update_support_ticket(
    ticket_id: int,
    payload: UpdateTicketRequest,
    request: Request,
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = db.get(SupportTicket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Support ticket not found.")
    _assert_ticket_view_access(db, ctx, ticket)

    if ctx.role_code not in {"admin", "organisation", "employee"}:
        raise HTTPException(status_code=403, detail="You are not authorised to update ticket status or assignment.")

    if payload.assigned_employee_user_id is not None:
        if ctx.role_code not in {"admin", "organisation"}:
            raise HTTPException(status_code=403, detail="Only Organisation or Admin can assign tickets.")
        emp = db.scalar(
            select(EmployeeProfile).where(
                EmployeeProfile.user_id == payload.assigned_employee_user_id,
                EmployeeProfile.organisation_id == ticket.organisation_id,
                EmployeeProfile.is_active.is_(True),
            )
        )
        if emp is None:
            raise HTTPException(
                status_code=404,
                detail="Active employee not found in this ticket's organisation.",
            )
        ticket.assigned_employee_user_id = emp.user_id
        notify_user(
            db,
            user_id=emp.user_id,
            title=f"Support ticket assigned: {ticket.ticket_code}",
            message=f"You were assigned ticket '{ticket.subject}' ({ticket.category}).",
            category="support",
            organisation_id=ticket.organisation_id,
            wedding_id=ticket.wedding_id,
        )

    if payload.priority is not None:
        ticket.priority = payload.priority

    if payload.status is not None:
        if ctx.role_code == "employee" and ticket.assigned_employee_user_id != ctx.user.id:
            raise HTTPException(status_code=403, detail="Employees can only update tickets assigned to them.")
        ticket.status = payload.status
        ticket.resolved_at = utc_now() if payload.status == "resolved" else None
        notify_user(
            db,
            user_id=ticket.created_by_user_id,
            title=f"Ticket {ticket.ticket_code} is now {ticket.status.replace('_', ' ')}",
            message=f"Your support ticket '{ticket.subject}' status was updated to '{ticket.status}'.",
            category="support",
            organisation_id=ticket.organisation_id,
            wedding_id=ticket.wedding_id,
        )

    ticket.updated_at = utc_now()
    record_audit(
        db,
        event_type="support.ticket_updated",
        actor_user=ctx.user,
        organisation_id=ticket.organisation_id,
        wedding_id=ticket.wedding_id,
        target_type="support_ticket",
        target_id=ticket.ticket_code,
        ip_address=_ip(request),
        metadata={"status": ticket.status, "assigned_to": ticket.assigned_employee_user_id},
    )
    db.commit()
    return get_support_ticket_detail(ticket_id=ticket.id, ctx=ctx, db=db)
