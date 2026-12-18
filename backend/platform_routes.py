"""Role-Based Access Control (RBAC), Wedding Management, Customer Support & Notification APIs."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR / "src") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "src"))

from shaadi_solver import (  # noqa: E402
    Guest,
    SeatingProblem,
    SolverWeights,
    Table,
    solve_cpsat,
    solve_greedy,
    validate_hard_constraints,
)
from shaadi_solver.generator import generate_wedding_scenario  # noqa: E402

from .auth import (
    ROLE_PERMISSIONS,
    VALID_ROLES,
    can_access_ticket,
    can_access_wedding,
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from .db import (
    create_notification,
    get_db_connection,
    log_activity,
    utc_now_iso,
)

router = APIRouter(prefix="/api/platform", tags=["Platform RBAC & Wedding Management"])


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=3, max_length=120)


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=6, max_length=120)
    full_name: str = Field(..., min_length=2, max_length=120)
    role: str = Field(default="guest")
    phone: str = Field(default="", max_length=40)
    invitation_code: Optional[str] = None


class AdminCreateUserRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=6, max_length=120)
    full_name: str = Field(..., min_length=2, max_length=120)
    role: str = Field(..., pattern="^(admin|organisation|employee|couple|guest)$")
    organisation_id: Optional[int] = None
    phone: str = Field(default="", max_length=40)


class AdminUpdateUserRequest(BaseModel):
    role: Optional[str] = Field(default=None, pattern="^(admin|organisation|employee|couple|guest)$")
    active: Optional[bool] = None
    organisation_id: Optional[int] = None
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)


class CreateOrganisationRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=140)
    city: str = Field(default="Jaipur", max_length=80)
    contact_email: str = Field(..., min_length=3, max_length=120)
    plan: str = Field(default="Pro", max_length=60)


class UpdateSettingsRequest(BaseModel):
    settings: dict[str, str]


class CreateWeddingRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    couple_names: str = Field(..., min_length=2, max_length=160)
    couple_user_id: Optional[int] = None
    city: str = Field(default="Jaipur", max_length=80)
    venue: str = Field(default="Jaipur Palace Lawns", max_length=160)
    start_date: str = Field(..., min_length=8, max_length=20)
    end_date: str = Field(..., min_length=8, max_length=20)
    status: str = Field(default="upcoming", pattern="^(upcoming|ongoing|completed)$")
    guest_count: int = Field(default=24, ge=4, le=400)
    table_count: int = Field(default=3, ge=1, le=50)
    table_capacity: int = Field(default=10, ge=4, le=20)


class UpdateWeddingRequest(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(upcoming|ongoing|completed)$")
    progress_pct: Optional[int] = Field(default=None, ge=0, le=100)
    venue: Optional[str] = None
    title: Optional[str] = None


class CreateFunctionRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    event_date: str = Field(..., min_length=8, max_length=20)
    start_time: str = Field(default="19:00", max_length=10)
    end_time: str = Field(default="23:00", max_length=10)
    venue: str = Field(..., min_length=2, max_length=160)
    notes: str = Field(default="", max_length=300)


class CreateEmployeeRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=120)
    password: str = Field(default="Emp@123", min_length=6, max_length=120)
    full_name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(default="", max_length=40)


class CreateAssignmentRequest(BaseModel):
    wedding_id: int
    function_id: Optional[int] = None
    employee_user_id: int
    assignment_role: str = Field(default="member", pattern="^(head|member)$")
    responsibility: str = Field(..., min_length=2, max_length=240)
    schedule_notes: str = Field(default="", max_length=300)


class UpdateAssignmentStatusRequest(BaseModel):
    status: str = Field(..., pattern="^(assigned|in_progress|completed)$")


class CoupleGuestPayload(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    family_id: Optional[str] = None
    grandparent: bool = False
    elderly: bool = False
    wheelchair: bool = False
    prefers_warm: bool = False
    vip: bool = False
    conflicts: list[int] = Field(default_factory=list)


class CoupleGuestUpdatePayload(BaseModel):
    name: Optional[str] = None
    family_id: Optional[str] = None
    grandparent: Optional[bool] = None
    elderly: Optional[bool] = None
    wheelchair: Optional[bool] = None
    prefers_warm: Optional[bool] = None
    vip: Optional[bool] = None
    conflicts: Optional[list[int]] = None


class SolveWeddingRequest(BaseModel):
    time_limit_seconds: float = Field(default=6.0, ge=0.5, le=30.0)
    mode: str = Field(default="weighted", pattern="^(weighted|lexicographic)$")


class CreateTicketRequest(BaseModel):
    wedding_id: int
    category: str = Field(default="seating_preference", max_length=60)
    subject: str = Field(..., min_length=3, max_length=180)
    description: str = Field(..., min_length=3, max_length=2000)
    priority: str = Field(default="medium", pattern="^(low|medium|high)$")


class TicketMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)


class TicketStatusRequest(BaseModel):
    status: str = Field(..., pattern="^(open|in_progress|resolved|closed)$")
    assigned_employee_id: Optional[int] = None


class RsvpUpdateRequest(BaseModel):
    rsvp_status: str = Field(..., pattern="^(confirmed|pending|declined)$")


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------


def _serialize_wedding_summary(row: Any) -> dict[str, Any]:
    prob = json.loads(row["problem_json"])
    assigns = json.loads(row["assignments_json"] or "{}")
    summary = json.loads(row["last_solver_summary_json"] or "{}")
    guests = [g for g in prob.get("guests", []) if not g.get("cancelled")]
    tables = prob.get("tables", [])
    return {
        "id": row["id"],
        "organisation_id": row["organisation_id"],
        "organisation_name": row["organisation_name"] if "organisation_name" in row.keys() else None,
        "title": row["title"],
        "couple_names": row["couple_names"],
        "couple_user_id": row["couple_user_id"],
        "city": row["city"],
        "venue": row["venue"],
        "start_date": row["start_date"],
        "end_date": row["end_date"],
        "status": row["status"],
        "progress_pct": row["progress_pct"],
        "guest_count": len(guests),
        "table_count": len(tables),
        "allocated_count": len(assigns),
        "solver_summary": summary,
        "created_at": row["created_at"],
    }


def _run_and_persist_wedding_solve(
    conn: Any,
    wedding_id: int,
    problem: SeatingProblem,
    mode: str = "weighted",
    time_limit_seconds: float = 6.0,
) -> dict[str, Any]:
    greedy_sol = solve_greedy(problem)
    cpsat_sol = solve_cpsat(problem, time_limit_seconds=time_limit_seconds, mode=mode)
    val_cpsat = validate_hard_constraints(problem, cpsat_sol.assignments, include_phase2=True)
    val_greedy = validate_hard_constraints(problem, greedy_sol.assignments, include_phase2=True)

    cpsat_payload = cpsat_sol.to_dict()
    cpsat_payload["validation"] = val_cpsat
    cpsat_payload["allocated_count"] = val_cpsat["allocated_count"]
    cpsat_payload["unallocated_guest_ids"] = val_cpsat["unallocated_guest_ids"]
    cpsat_payload["hard_violation_count"] = val_cpsat["total_violations"]

    greedy_payload = greedy_sol.to_dict()
    greedy_payload["validation"] = val_greedy
    greedy_payload["allocated_count"] = val_greedy["allocated_count"]
    greedy_payload["unallocated_guest_ids"] = val_greedy["unallocated_guest_ids"]
    greedy_payload["hard_violation_count"] = val_greedy["total_violations"]

    assignments_to_save = (
        {str(k): int(v) for k, v in cpsat_sol.assignments.items()}
        if cpsat_sol.feasible
        else {}
    )
    summary = {
        "solver": "CP-SAT",
        "status": cpsat_sol.status,
        "feasible": cpsat_sol.feasible,
        "solve_time_ms": round(cpsat_sol.solve_time_ms, 2),
        "allocated_count": val_cpsat["allocated_count"],
        "total_guests": len(problem.active_guests()),
        "family_splits": cpsat_sol.breakdown.family_splits if cpsat_sol.breakdown else 0,
        "total_penalty": cpsat_sol.breakdown.total_penalty if cpsat_sol.breakdown else 0,
        "greedy_penalty": greedy_sol.breakdown.total_penalty if greedy_sol.breakdown else None,
    }

    conn.execute(
        """
        UPDATE weddings
        SET problem_json = ?, assignments_json = ?, last_solver_summary_json = ?
        WHERE id = ?
        """,
        (
            json.dumps(problem.to_dict()),
            json.dumps(assignments_to_save),
            json.dumps(summary),
            wedding_id,
        ),
    )

    return {
        "problem": problem.to_dict(),
        "assignments": assignments_to_save,
        "greedy": greedy_payload,
        "cpsat": cpsat_payload,
        "summary": summary,
    }


def _hydrate_ticket(conn: Any, row: Any) -> dict[str, Any]:
    msgs = conn.execute(
        """
        SELECT id, ticket_id, sender_user_id, sender_role, sender_name, message, created_at
        FROM ticket_messages
        WHERE ticket_id = ?
        ORDER BY id ASC
        """,
        (row["id"],),
    ).fetchall()
    return {
        "id": row["id"],
        "wedding_id": row["wedding_id"],
        "wedding_title": row["wedding_title"],
        "guest_user_id": row["guest_user_id"],
        "guest_name": row["guest_name"],
        "guest_role": row["guest_role"],
        "guest_id": row["guest_id"],
        "assigned_employee_id": row["assigned_employee_id"],
        "assigned_employee_name": row["assigned_employee_name"],
        "category": row["category"],
        "subject": row["subject"],
        "description": row["description"],
        "priority": row["priority"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "messages": [dict(m) for m in msgs],
    }


# ---------------------------------------------------------------------------
# 1. Authentication Endpoints
# ---------------------------------------------------------------------------


@router.get("/auth/demo-accounts")
def get_demo_accounts() -> dict[str, Any]:
    """Return seeded demo accounts (for quick role testing in the UI)."""
    return {
        "accounts": [
            {
                "role": "admin",
                "label": "Admin / Developer",
                "email": "admin@shunya.in",
                "password": "Admin@123",
                "description": "Full platform telemetry, users, roles, organisations & settings",
            },
            {
                "role": "organisation",
                "label": "Organisation (Royal Bandhan)",
                "email": "org@royalbandhan.in",
                "password": "Org@123",
                "description": "Manage weddings, central function calendar & employee assignments",
            },
            {
                "role": "employee",
                "label": "Employee (Rohit Verma — Head)",
                "email": "rohit@royalbandhan.in",
                "password": "Emp@123",
                "description": "Assigned weddings, schedules, head/member roles & guest support",
            },
            {
                "role": "couple",
                "label": "Bride / Groom (Kavya & Vikram)",
                "email": "couple@sharmaverma.in",
                "password": "Couple@123",
                "description": "Manage relatives, seating preferences, live CP-SAT plan & requests",
            },
            {
                "role": "guest",
                "label": "Relative / Guest (Dadi Savitri)",
                "email": "dadi@sharmaverma.in",
                "password": "Guest@123",
                "description": "Personal invitation, assigned table/seat, family check & support",
            },
        ]
    }


@router.post("/auth/login")
def login(req: LoginRequest) -> dict[str, Any]:
    email = req.email.strip().lower()
    with get_db_connection() as conn:
        row = conn.execute(
            """
            SELECT u.*, o.name AS organisation_name
            FROM users u
            LEFT JOIN organisations o ON o.id = u.organisation_id
            WHERE u.email = ?
            """,
            (email,),
        ).fetchone()
        if not row or not verify_password(req.password, row["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
        if not row["active"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This account is deactivated. Contact your platform administrator.",
            )
        user_payload = {
            "id": row["id"],
            "email": row["email"],
            "full_name": row["full_name"],
            "role": row["role"],
            "organisation_id": row["organisation_id"],
            "organisation_name": row["organisation_name"],
            "phone": row["phone"],
            "permissions": ROLE_PERMISSIONS.get(row["role"], []),
        }
        token = create_access_token(row["id"], row["email"], row["role"])
        log_activity(conn, user_payload, "USER_LOGIN", "user", row["id"], f"Signed in as {row['role']}")

    return {"access_token": token, "token_type": "bearer", "user": user_payload}


@router.post("/auth/register")
def register(req: RegisterRequest) -> dict[str, Any]:
    """Self-registration for guests (and couples) with role restriction for security."""
    allowed_self_roles = ("guest", "couple")
    if req.role not in allowed_self_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-registration is only allowed for 'guest' or 'couple'. Admin/Organisation/Employee accounts must be created by an Administrator.",
        )
    email = req.email.strip().lower()
    now = utc_now_iso()
    with get_db_connection() as conn:
        exists = conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        cur = conn.execute(
            """
            INSERT INTO users (email, password_hash, full_name, role, organisation_id, active, phone, created_at)
            VALUES (?, ?, ?, ?, 1, 1, ?, ?)
            """,
            (email, hash_password(req.password), req.full_name.strip(), req.role, req.phone.strip(), now),
        )
        uid = int(cur.lastrowid)

        # If guest provided an invitation code matching an existing wedding guest (e.g., SHARMA-105)
        if req.role == "guest" and req.invitation_code:
            w = conn.execute("SELECT id, problem_json FROM weddings ORDER BY id ASC LIMIT 1").fetchone()
            if w:
                prob = json.loads(w["problem_json"])
                guests = prob.get("guests", [])
                if guests:
                    conn.execute(
                        "INSERT INTO guest_links (wedding_id, user_id, guest_id, invitation_code, rsvp_status) VALUES (?, ?, ?, ?, 'confirmed')",
                        (w["id"], uid, guests[0]["id"], req.invitation_code.strip()),
                    )

        user_payload = {
            "id": uid,
            "email": email,
            "full_name": req.full_name.strip(),
            "role": req.role,
            "organisation_id": 1,
            "organisation_name": "Royal Bandhan Events",
            "phone": req.phone.strip(),
            "permissions": ROLE_PERMISSIONS.get(req.role, []),
        }
        log_activity(conn, user_payload, "USER_REGISTERED", "user", uid, f"Self-registered as {req.role}")
        token = create_access_token(uid, email, req.role)

    return {"access_token": token, "token_type": "bearer", "user": user_payload}


@router.get("/auth/me")
def auth_me(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return {"user": user}


# ---------------------------------------------------------------------------
# 2. Admin / Developer Endpoints
# ---------------------------------------------------------------------------


@router.get("/admin/overview")
def admin_overview(user: dict[str, Any] = Depends(require_roles("admin"))) -> dict[str, Any]:
    with get_db_connection() as conn:
        weddings = conn.execute(
            """
            SELECT w.*, o.name AS organisation_name
            FROM weddings w
            JOIN organisations o ON o.id = w.organisation_id
            ORDER BY w.start_date ASC
            """
        ).fetchall()
        orgs = conn.execute(
            """
            SELECT o.*,
                   (SELECT COUNT(*) FROM weddings w WHERE w.organisation_id = o.id) AS wedding_count,
                   (SELECT COUNT(*) FROM users u WHERE u.organisation_id = o.id AND u.role = 'employee') AS employee_count
            FROM organisations o
            ORDER BY o.id ASC
            """
        ).fetchall()
        users = conn.execute(
            """
            SELECT u.id, u.email, u.full_name, u.role, u.organisation_id, u.active, u.phone, u.created_at,
                   o.name AS organisation_name
            FROM users u
            LEFT JOIN organisations o ON o.id = u.organisation_id
            ORDER BY u.id ASC
            """
        ).fetchall()
        activities = conn.execute(
            "SELECT * FROM activity_logs ORDER BY id DESC LIMIT 30"
        ).fetchall()
        settings = conn.execute("SELECT key, value, updated_at FROM platform_settings ORDER BY key").fetchall()
        ticket_stats = conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM support_tickets GROUP BY status"
        ).fetchall()

    wedding_list = [_serialize_wedding_summary(w) for w in weddings]
    role_counts: dict[str, int] = {r: 0 for r in VALID_ROLES}
    for u in users:
        role_counts[u["role"]] = role_counts.get(u["role"], 0) + 1

    avg_solve_ms = 0.0
    solve_times = [
        w["solver_summary"].get("solve_time_ms")
        for w in wedding_list
        if isinstance(w["solver_summary"].get("solve_time_ms"), (int, float))
    ]
    if solve_times:
        avg_solve_ms = round(sum(solve_times) / len(solve_times), 2)

    return {
        "metrics": {
            "total_weddings": len(wedding_list),
            "ongoing_weddings": sum(1 for w in wedding_list if w["status"] == "ongoing"),
            "upcoming_weddings": sum(1 for w in wedding_list if w["status"] == "upcoming"),
            "completed_weddings": sum(1 for w in wedding_list if w["status"] == "completed"),
            "total_users": len(users),
            "total_employees": role_counts["employee"],
            "total_organisations": len(orgs),
            "total_guests_managed": sum(w["guest_count"] for w in wedding_list),
            "avg_cpsat_solve_ms": avg_solve_ms,
            "role_counts": role_counts,
            "tickets_by_status": {r["status"]: r["cnt"] for r in ticket_stats},
        },
        "weddings": wedding_list,
        "organisations": [dict(o) for o in orgs],
        "users": [dict(u) for u in users],
        "role_permissions": ROLE_PERMISSIONS,
        "settings": {r["key"]: r["value"] for r in settings},
        "activities": [dict(a) for a in activities],
    }


@router.post("/admin/users")
def admin_create_user(
    req: AdminCreateUserRequest,
    user: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    email = req.email.strip().lower()
    now = utc_now_iso()
    with get_db_connection() as conn:
        if conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            raise HTTPException(status_code=409, detail="Email already registered.")
        cur = conn.execute(
            """
            INSERT INTO users (email, password_hash, full_name, role, organisation_id, active, phone, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (email, hash_password(req.password), req.full_name.strip(), req.role, req.organisation_id, req.phone.strip(), now),
        )
        uid = int(cur.lastrowid)
        log_activity(conn, user, "CREATED_USER", "user", uid, f"Created {req.role} user {email}")
        created = conn.execute(
            "SELECT id, email, full_name, role, organisation_id, active, phone, created_at FROM users WHERE id = ?",
            (uid,),
        ).fetchone()
    return {"user": dict(created)}


@router.patch("/admin/users/{user_id}")
def admin_update_user(
    user_id: int,
    req: AdminUpdateUserRequest,
    user: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    with get_db_connection() as conn:
        existing = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="User not found.")
        if user_id == user["id"] and req.active is False:
            raise HTTPException(status_code=400, detail="Admin cannot deactivate their own account.")
        next_role = req.role if req.role is not None else existing["role"]
        next_active = int(req.active) if req.active is not None else existing["active"]
        next_org = req.organisation_id if req.organisation_id is not None else existing["organisation_id"]
        next_name = req.full_name.strip() if req.full_name is not None else existing["full_name"]

        conn.execute(
            "UPDATE users SET role = ?, active = ?, organisation_id = ?, full_name = ? WHERE id = ?",
            (next_role, next_active, next_org, next_name, user_id),
        )
        log_activity(
            conn,
            user,
            "UPDATED_USER",
            "user",
            user_id,
            f"role={next_role}, active={bool(next_active)}, org_id={next_org}",
        )
        updated = conn.execute(
            """
            SELECT u.id, u.email, u.full_name, u.role, u.organisation_id, u.active, u.phone, u.created_at,
                   o.name AS organisation_name
            FROM users u
            LEFT JOIN organisations o ON o.id = u.organisation_id
            WHERE u.id = ?
            """,
            (user_id,),
        ).fetchone()
    return {"user": dict(updated)}


@router.post("/admin/organisations")
def admin_create_org(
    req: CreateOrganisationRequest,
    user: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_db_connection() as conn:
        cur = conn.execute(
            "INSERT INTO organisations (name, city, contact_email, plan, created_at) VALUES (?, ?, ?, ?, ?)",
            (req.name.strip(), req.city.strip(), req.contact_email.strip().lower(), req.plan.strip(), now),
        )
        oid = int(cur.lastrowid)
        log_activity(conn, user, "CREATED_ORGANISATION", "organisation", oid, req.name.strip())
        org = conn.execute("SELECT * FROM organisations WHERE id = ?", (oid,)).fetchone()
    return {"organisation": dict(org)}


@router.patch("/admin/settings")
def admin_update_settings(
    req: UpdateSettingsRequest,
    user: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_db_connection() as conn:
        for k, v in req.settings.items():
            conn.execute(
                """
                INSERT INTO platform_settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (k.strip(), str(v), now),
            )
        log_activity(conn, user, "UPDATED_SETTINGS", "settings", "platform", ", ".join(req.settings.keys()))
        rows = conn.execute("SELECT key, value FROM platform_settings ORDER BY key").fetchall()
    return {"settings": {r["key"]: r["value"] for r in rows}}


# ---------------------------------------------------------------------------
# 3. Organisation Endpoints
# ---------------------------------------------------------------------------


def _resolve_org_id(user: dict[str, Any], requested_org_id: Optional[int] = None) -> int:
    if user["role"] == "admin":
        return requested_org_id or user.get("organisation_id") or 1
    org_id = user.get("organisation_id")
    if not org_id:
        raise HTTPException(status_code=403, detail="No organisation linked to this account.")
    return int(org_id)


@router.get("/org/overview")
def org_overview(
    org_id: Optional[int] = None,
    user: dict[str, Any] = Depends(require_roles("organisation", "admin")),
) -> dict[str, Any]:
    target_org_id = _resolve_org_id(user, org_id)
    with get_db_connection() as conn:
        org = conn.execute("SELECT * FROM organisations WHERE id = ?", (target_org_id,)).fetchone()
        if not org:
            raise HTTPException(status_code=404, detail="Organisation not found.")

        weddings = conn.execute(
            """
            SELECT w.*, o.name AS organisation_name
            FROM weddings w
            JOIN organisations o ON o.id = w.organisation_id
            WHERE w.organisation_id = ?
            ORDER BY w.start_date ASC
            """,
            (target_org_id,),
        ).fetchall()

        employees = conn.execute(
            """
            SELECT u.id, u.email, u.full_name, u.phone, u.active,
                   (SELECT COUNT(DISTINCT ea.wedding_id) FROM employee_assignments ea WHERE ea.employee_user_id = u.id) AS weddings_handled,
                   (SELECT COUNT(*) FROM employee_assignments ea WHERE ea.employee_user_id = u.id AND ea.assignment_role = 'head') AS head_roles,
                   (SELECT COUNT(*) FROM employee_assignments ea WHERE ea.employee_user_id = u.id AND ea.assignment_role = 'member') AS member_roles
            FROM users u
            WHERE u.organisation_id = ? AND u.role = 'employee'
            ORDER BY u.full_name ASC
            """,
            (target_org_id,),
        ).fetchall()

        assignments = conn.execute(
            """
            SELECT ea.*, w.title AS wedding_title, w.status AS wedding_status,
                   wf.name AS function_name, wf.event_date, wf.start_time, wf.end_time, wf.venue AS function_venue,
                   u.full_name AS employee_name, u.email AS employee_email
            FROM employee_assignments ea
            JOIN weddings w ON w.id = ea.wedding_id
            LEFT JOIN wedding_functions wf ON wf.id = ea.function_id
            JOIN users u ON u.id = ea.employee_user_id
            WHERE w.organisation_id = ?
            ORDER BY COALESCE(wf.event_date, w.start_date) ASC, ea.id DESC
            """,
            (target_org_id,),
        ).fetchall()

        couples = conn.execute(
            "SELECT id, full_name, email FROM users WHERE organisation_id = ? AND role = 'couple'",
            (target_org_id,),
        ).fetchall()

    wedding_list = [_serialize_wedding_summary(w) for w in weddings]
    return {
        "organisation": dict(org),
        "summary": {
            "total_weddings": len(wedding_list),
            "ongoing": sum(1 for w in wedding_list if w["status"] == "ongoing"),
            "upcoming": sum(1 for w in wedding_list if w["status"] == "upcoming"),
            "completed": sum(1 for w in wedding_list if w["status"] == "completed"),
            "employee_count": len(employees),
        },
        "weddings": wedding_list,
        "employees": [dict(e) for e in employees],
        "assignments": [dict(a) for a in assignments],
        "couples": [dict(c) for c in couples],
    }


@router.get("/org/calendar")
def org_calendar(
    org_id: Optional[int] = None,
    user: dict[str, Any] = Depends(require_roles("organisation", "admin")),
) -> dict[str, Any]:
    """Central calendar showing every wedding, function, date, time, venue, assigned employees & responsibilities."""
    target_org_id = _resolve_org_id(user, org_id)
    with get_db_connection() as conn:
        funcs = conn.execute(
            """
            SELECT wf.*, w.title AS wedding_title, w.couple_names, w.status AS wedding_status, w.city
            FROM wedding_functions wf
            JOIN weddings w ON w.id = wf.wedding_id
            WHERE w.organisation_id = ?
            ORDER BY wf.event_date ASC, wf.start_time ASC
            """,
            (target_org_id,),
        ).fetchall()

        events = []
        for fn in funcs:
            staff = conn.execute(
                """
                SELECT ea.id, ea.employee_user_id, u.full_name AS employee_name, u.email,
                       ea.assignment_role, ea.responsibility, ea.schedule_notes, ea.status
                FROM employee_assignments ea
                JOIN users u ON u.id = ea.employee_user_id
                WHERE ea.function_id = ? OR (ea.wedding_id = ? AND ea.function_id IS NULL)
                ORDER BY CASE ea.assignment_role WHEN 'head' THEN 0 ELSE 1 END, u.full_name ASC
                """,
                (fn["id"], fn["wedding_id"]),
            ).fetchall()
            events.append(
                {
                    **dict(fn),
                    "assigned_employees": [dict(s) for s in staff],
                }
            )
    return {"calendar_events": events}


@router.post("/org/weddings")
def org_create_wedding(
    req: CreateWeddingRequest,
    user: dict[str, Any] = Depends(require_roles("organisation", "admin")),
) -> dict[str, Any]:
    target_org_id = _resolve_org_id(user)
    prob = generate_wedding_scenario(
        num_guests=req.guest_count,
        num_tables=req.table_count,
        table_capacity=req.table_capacity,
        seed=int(req.start_date.replace("-", "")[-4:]) if req.start_date[-4:].isdigit() else 2026,
        name=req.title.strip(),
    )
    sol = solve_cpsat(prob, time_limit_seconds=5.0)
    assigns = {str(k): int(v) for k, v in sol.assignments.items()} if sol.feasible else {}
    summary = {
        "solver": "CP-SAT",
        "status": sol.status,
        "feasible": sol.feasible,
        "solve_time_ms": round(sol.solve_time_ms, 2),
        "allocated_count": len(assigns),
        "total_guests": len(prob.active_guests()),
        "family_splits": sol.breakdown.family_splits if sol.breakdown else 0,
        "total_penalty": sol.breakdown.total_penalty if sol.breakdown else 0,
    }
    now = utc_now_iso()
    with get_db_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO weddings (
                organisation_id, title, couple_names, couple_user_id, city, venue,
                start_date, end_date, status, progress_pct,
                problem_json, assignments_json, last_solver_summary_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                target_org_id,
                req.title.strip(),
                req.couple_names.strip(),
                req.couple_user_id,
                req.city.strip(),
                req.venue.strip(),
                req.start_date,
                req.end_date,
                req.status,
                100 if req.status == "completed" else (60 if req.status == "ongoing" else 20),
                json.dumps(prob.to_dict()),
                json.dumps(assigns),
                json.dumps(summary),
                now,
            ),
        )
        wid = int(cur.lastrowid)
        # Seed a default main ceremony function on start_date so it appears on the calendar immediately
        conn.execute(
            """
            INSERT INTO wedding_functions (wedding_id, name, event_date, start_time, end_time, venue, status, notes)
            VALUES (?, 'Main Wedding Ceremony & Banquet', ?, '19:00', '23:30', ?, 'scheduled', 'Initial CP-SAT seating plan generated')
            """,
            (wid, req.start_date, req.venue.strip()),
        )
        log_activity(conn, user, "CREATED_WEDDING", "wedding", wid, req.title.strip())
        row = conn.execute(
            "SELECT w.*, o.name AS organisation_name FROM weddings w JOIN organisations o ON o.id = w.organisation_id WHERE w.id = ?",
            (wid,),
        ).fetchone()
    return {"wedding": _serialize_wedding_summary(row)}


@router.patch("/org/weddings/{wedding_id}")
def org_update_wedding(
    wedding_id: int,
    req: UpdateWeddingRequest,
    user: dict[str, Any] = Depends(require_roles("organisation", "admin")),
) -> dict[str, Any]:
    with get_db_connection() as conn:
        if not can_access_wedding(conn, user, wedding_id):
            raise HTTPException(status_code=403, detail="Not authorised for this wedding.")
        existing = conn.execute("SELECT * FROM weddings WHERE id = ?", (wedding_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Wedding not found.")
        next_status = req.status or existing["status"]
        next_prog = req.progress_pct if req.progress_pct is not None else existing["progress_pct"]
        next_venue = req.venue.strip() if req.venue else existing["venue"]
        next_title = req.title.strip() if req.title else existing["title"]
        conn.execute(
            "UPDATE weddings SET status = ?, progress_pct = ?, venue = ?, title = ? WHERE id = ?",
            (next_status, next_prog, next_venue, next_title, wedding_id),
        )
        log_activity(conn, user, "UPDATED_WEDDING", "wedding", wedding_id, f"status={next_status}, progress={next_prog}%")
        row = conn.execute(
            "SELECT w.*, o.name AS organisation_name FROM weddings w JOIN organisations o ON o.id = w.organisation_id WHERE w.id = ?",
            (wedding_id,),
        ).fetchone()
    return {"wedding": _serialize_wedding_summary(row)}


@router.post("/org/weddings/{wedding_id}/functions")
def org_add_function(
    wedding_id: int,
    req: CreateFunctionRequest,
    user: dict[str, Any] = Depends(require_roles("organisation", "admin")),
) -> dict[str, Any]:
    with get_db_connection() as conn:
        if not can_access_wedding(conn, user, wedding_id):
            raise HTTPException(status_code=403, detail="Not authorised for this wedding.")
        cur = conn.execute(
            """
            INSERT INTO wedding_functions (wedding_id, name, event_date, start_time, end_time, venue, status, notes)
            VALUES (?, ?, ?, ?, ?, ?, 'scheduled', ?)
            """,
            (wedding_id, req.name.strip(), req.event_date, req.start_time, req.end_time, req.venue.strip(), req.notes.strip()),
        )
        fid = int(cur.lastrowid)
        log_activity(conn, user, "ADDED_FUNCTION", "wedding_function", fid, f"{req.name.strip()} on {req.event_date}")
        fn = conn.execute("SELECT * FROM wedding_functions WHERE id = ?", (fid,)).fetchone()
    return {"function": dict(fn)}


@router.post("/org/employees")
def org_create_employee(
    req: CreateEmployeeRequest,
    user: dict[str, Any] = Depends(require_roles("organisation", "admin")),
) -> dict[str, Any]:
    target_org_id = _resolve_org_id(user)
    email = req.email.strip().lower()
    now = utc_now_iso()
    with get_db_connection() as conn:
        if conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        cur = conn.execute(
            """
            INSERT INTO users (email, password_hash, full_name, role, organisation_id, active, phone, created_at)
            VALUES (?, ?, ?, 'employee', ?, 1, ?, ?)
            """,
            (email, hash_password(req.password), req.full_name.strip(), target_org_id, req.phone.strip(), now),
        )
        eid = int(cur.lastrowid)
        log_activity(conn, user, "ADDED_EMPLOYEE", "user", eid, f"Added employee {req.full_name.strip()}")
        emp = conn.execute(
            "SELECT id, email, full_name, phone, active, organisation_id FROM users WHERE id = ?",
            (eid,),
        ).fetchone()
    return {"employee": dict(emp)}


@router.post("/org/assignments")
def org_create_assignment(
    req: CreateAssignmentRequest,
    user: dict[str, Any] = Depends(require_roles("organisation", "admin")),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_db_connection() as conn:
        if not can_access_wedding(conn, user, req.wedding_id):
            raise HTTPException(status_code=403, detail="Not authorised for this wedding.")
        emp = conn.execute(
            "SELECT id, full_name, role, organisation_id FROM users WHERE id = ? AND role = 'employee'",
            (req.employee_user_id,),
        ).fetchone()
        if not emp:
            raise HTTPException(status_code=404, detail="Employee not found.")
        wedding = conn.execute("SELECT title, organisation_id FROM weddings WHERE id = ?", (req.wedding_id,)).fetchone()
        if user["role"] == "organisation" and emp["organisation_id"] != user.get("organisation_id"):
            raise HTTPException(status_code=403, detail="Employee belongs to a different organisation.")

        cur = conn.execute(
            """
            INSERT INTO employee_assignments (
                wedding_id, function_id, employee_user_id, assignment_role,
                responsibility, schedule_notes, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'assigned', ?)
            """,
            (
                req.wedding_id,
                req.function_id,
                req.employee_user_id,
                req.assignment_role,
                req.responsibility.strip(),
                req.schedule_notes.strip(),
                now,
            ),
        )
        aid = int(cur.lastrowid)
        create_notification(
            conn,
            req.employee_user_id,
            f"New Assignment ({req.assignment_role.upper()})",
            f"You were assigned to {wedding['title']} — {req.responsibility.strip()}",
            "employee",
        )
        log_activity(conn, user, "ASSIGNED_EMPLOYEE", "employee_assignment", aid, f"{emp['full_name']} as {req.assignment_role}")
        created = conn.execute("SELECT * FROM employee_assignments WHERE id = ?", (aid,)).fetchone()
    return {"assignment": dict(created)}


@router.delete("/org/assignments/{assignment_id}")
def org_delete_assignment(
    assignment_id: int,
    user: dict[str, Any] = Depends(require_roles("organisation", "admin")),
) -> dict[str, Any]:
    with get_db_connection() as conn:
        row = conn.execute("SELECT * FROM employee_assignments WHERE id = ?", (assignment_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Assignment not found.")
        if not can_access_wedding(conn, user, row["wedding_id"]):
            raise HTTPException(status_code=403, detail="Not authorised for this assignment.")
        conn.execute("DELETE FROM employee_assignments WHERE id = ?", (assignment_id,))
        log_activity(conn, user, "REMOVED_ASSIGNMENT", "employee_assignment", assignment_id, "")
    return {"deleted": True}


# ---------------------------------------------------------------------------
# 4. Employee Endpoints
# ---------------------------------------------------------------------------


@router.get("/employee/dashboard")
def employee_dashboard(
    user: dict[str, Any] = Depends(require_roles("employee", "organisation", "admin")),
) -> dict[str, Any]:
    with get_db_connection() as conn:
        assignments = conn.execute(
            """
            SELECT ea.*, w.title AS wedding_title, w.couple_names, w.city, w.venue AS wedding_venue,
                   w.start_date, w.end_date, w.status AS wedding_status, w.progress_pct,
                   wf.name AS function_name, wf.event_date, wf.start_time, wf.end_time, wf.venue AS function_venue
            FROM employee_assignments ea
            JOIN weddings w ON w.id = ea.wedding_id
            LEFT JOIN wedding_functions wf ON wf.id = ea.function_id
            WHERE ea.employee_user_id = ?
            ORDER BY COALESCE(wf.event_date, w.start_date) ASC
            """,
            (user["id"],),
        ).fetchall()

        wedding_ids = sorted({a["wedding_id"] for a in assignments})
        weddings_list = []
        if wedding_ids:
            placeholders = ",".join("?" for _ in wedding_ids)
            w_rows = conn.execute(
                f"""
                SELECT w.*, o.name AS organisation_name
                FROM weddings w
                JOIN organisations o ON o.id = w.organisation_id
                WHERE w.id IN ({placeholders})
                ORDER BY w.start_date ASC
                """,
                wedding_ids,
            ).fetchall()
            for wr in w_rows:
                w_summary = _serialize_wedding_summary(wr)
                roles_here = [a["assignment_role"] for a in assignments if a["wedding_id"] == wr["id"]]
                w_summary["my_role"] = "head" if "head" in roles_here else "member"
                weddings_list.append(w_summary)

        open_tickets = conn.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM support_tickets
            WHERE assigned_employee_id = ? AND status IN ('open', 'in_progress')
            """,
            (user["id"],),
        ).fetchone()["cnt"]

    head_weddings = {a["wedding_id"] for a in assignments if a["assignment_role"] == "head"}
    member_weddings = {a["wedding_id"] for a in assignments if a["assignment_role"] == "member"} - head_weddings
    completed_weddings = sum(1 for w in weddings_list if w["status"] == "completed")

    return {
        "stats": {
            "total_weddings_handled": len(weddings_list),
            "completed_weddings": completed_weddings,
            "active_weddings": sum(1 for w in weddings_list if w["status"] in ("ongoing", "upcoming")),
            "as_head_count": len(head_weddings),
            "as_member_count": len(member_weddings),
            "open_assigned_tickets": open_tickets,
        },
        "weddings": weddings_list,
        "schedule": [dict(a) for a in assignments],
    }


@router.patch("/employee/assignments/{assignment_id}")
def employee_update_assignment(
    assignment_id: int,
    req: UpdateAssignmentStatusRequest,
    user: dict[str, Any] = Depends(require_roles("employee", "organisation", "admin")),
) -> dict[str, Any]:
    with get_db_connection() as conn:
        row = conn.execute("SELECT * FROM employee_assignments WHERE id = ?", (assignment_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Assignment not found.")
        if user["role"] == "employee" and row["employee_user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="You can only update your own assignments.")
        conn.execute(
            "UPDATE employee_assignments SET status = ? WHERE id = ?",
            (req.status, assignment_id),
        )
        log_activity(conn, user, "UPDATED_ASSIGNMENT_STATUS", "employee_assignment", assignment_id, f"status={req.status}")
        updated = conn.execute("SELECT * FROM employee_assignments WHERE id = ?", (assignment_id,)).fetchone()
    return {"assignment": dict(updated)}


# ---------------------------------------------------------------------------
# 5. Bride / Groom (Couple) Endpoints
# ---------------------------------------------------------------------------


@router.get("/couple/wedding")
def couple_get_wedding(
    wedding_id: Optional[int] = None,
    user: dict[str, Any] = Depends(require_roles("couple", "admin", "organisation")),
) -> dict[str, Any]:
    with get_db_connection() as conn:
        if wedding_id is not None:
            if not can_access_wedding(conn, user, wedding_id):
                raise HTTPException(status_code=403, detail="Not authorised to access this wedding.")
            row = conn.execute(
                "SELECT w.*, o.name AS organisation_name FROM weddings w JOIN organisations o ON o.id = w.organisation_id WHERE w.id = ?",
                (wedding_id,),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT w.*, o.name AS organisation_name FROM weddings w JOIN organisations o ON o.id = w.organisation_id WHERE w.couple_user_id = ? ORDER BY w.id ASC LIMIT 1",
                (user["id"],),
            ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="No wedding linked to this Bride/Groom account.")

        wid = row["id"]
        problem_dict = json.loads(row["problem_json"])
        assignments = json.loads(row["assignments_json"] or "{}")
        functions = conn.execute(
            "SELECT * FROM wedding_functions WHERE wedding_id = ? ORDER BY event_date ASC, start_time ASC",
            (wid,),
        ).fetchall()
        team = conn.execute(
            """
            SELECT ea.id, ea.assignment_role, ea.responsibility, ea.schedule_notes, ea.status,
                   u.id AS employee_id, u.full_name, u.email, u.phone
            FROM employee_assignments ea
            JOIN users u ON u.id = ea.employee_user_id
            WHERE ea.wedding_id = ?
            ORDER BY CASE ea.assignment_role WHEN 'head' THEN 0 ELSE 1 END
            """,
            (wid,),
        ).fetchall()

    prob = SeatingProblem.from_dict(problem_dict)
    int_assigns = {int(k): int(v) for k, v in assignments.items()}
    validation = validate_hard_constraints(prob, int_assigns, include_phase2=True) if int_assigns else None

    return {
        "wedding": _serialize_wedding_summary(row),
        "problem": problem_dict,
        "assignments": assignments,
        "validation": validation,
        "functions": [dict(f) for f in functions],
        "assigned_team": [dict(t) for t in team],
    }


@router.post("/couple/wedding/{wedding_id}/guests")
def couple_add_guest(
    wedding_id: int,
    req: CoupleGuestPayload,
    user: dict[str, Any] = Depends(require_roles("couple", "admin", "organisation")),
) -> dict[str, Any]:
    with get_db_connection() as conn:
        if not can_access_wedding(conn, user, wedding_id):
            raise HTTPException(status_code=403, detail="Not authorised for this wedding.")
        row = conn.execute("SELECT problem_json FROM weddings WHERE id = ?", (wedding_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Wedding not found.")
        prob = SeatingProblem.from_dict(json.loads(row["problem_json"]))
        next_id = max((g.id for g in prob.guests), default=100) + 1
        new_guest = Guest(
            id=next_id,
            name=req.name.strip(),
            family_id=(req.family_id.strip() or None) if req.family_id else None,
            grandparent=req.grandparent,
            elderly=req.elderly or req.grandparent,
            wheelchair=req.wheelchair,
            space_required=2 if req.wheelchair else 1,
            prefers_warm=req.prefers_warm or req.grandparent or req.elderly,
            vip=req.vip,
            conflicts=[int(c) for c in req.conflicts if int(c) != next_id],
        )
        prob.guests.append(new_guest)
        # Keep conflicts symmetric
        for g in prob.guests:
            if g.id in new_guest.conflicts and next_id not in g.conflicts:
                g.conflicts.append(next_id)

        conn.execute(
            "UPDATE weddings SET problem_json = ? WHERE id = ?",
            (json.dumps(prob.to_dict()), wedding_id),
        )
        log_activity(conn, user, "COUPLE_ADDED_GUEST", "wedding", wedding_id, f"Added #{next_id} {new_guest.name}")

    return {"guest_id": next_id, "problem": prob.to_dict()}


@router.patch("/couple/wedding/{wedding_id}/guests/{guest_id}")
def couple_update_guest(
    wedding_id: int,
    guest_id: int,
    req: CoupleGuestUpdatePayload,
    user: dict[str, Any] = Depends(require_roles("couple", "admin", "organisation")),
) -> dict[str, Any]:
    with get_db_connection() as conn:
        if not can_access_wedding(conn, user, wedding_id):
            raise HTTPException(status_code=403, detail="Not authorised for this wedding.")
        row = conn.execute("SELECT problem_json FROM weddings WHERE id = ?", (wedding_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Wedding not found.")
        prob = SeatingProblem.from_dict(json.loads(row["problem_json"]))
        target = next((g for g in prob.guests if g.id == guest_id), None)
        if not target:
            raise HTTPException(status_code=404, detail=f"Guest #{guest_id} not found.")

        if req.name is not None:
            target.name = req.name.strip() or target.name
        if req.family_id is not None:
            target.family_id = req.family_id.strip() or None
        if req.grandparent is not None:
            target.grandparent = req.grandparent
            if req.grandparent:
                target.elderly = True
        if req.elderly is not None:
            target.elderly = req.elderly
        if req.wheelchair is not None:
            target.wheelchair = req.wheelchair
            target.space_required = 2 if req.wheelchair else 1
        if req.prefers_warm is not None:
            target.prefers_warm = req.prefers_warm
        if req.vip is not None:
            target.vip = req.vip
        if req.conflicts is not None:
            new_confs = [int(c) for c in req.conflicts if int(c) != guest_id]
            target.conflicts = new_confs
            for other in prob.guests:
                if other.id == guest_id:
                    continue
                if other.id in new_confs and guest_id not in other.conflicts:
                    other.conflicts.append(guest_id)
                elif other.id not in new_confs and guest_id in other.conflicts:
                    other.conflicts = [c for c in other.conflicts if c != guest_id]

        conn.execute(
            "UPDATE weddings SET problem_json = ? WHERE id = ?",
            (json.dumps(prob.to_dict()), wedding_id),
        )
        log_activity(conn, user, "COUPLE_UPDATED_PREFERENCES", "wedding", wedding_id, f"Updated preferences for #{guest_id} {target.name}")

    return {"problem": prob.to_dict()}


@router.delete("/couple/wedding/{wedding_id}/guests/{guest_id}")
def couple_delete_guest(
    wedding_id: int,
    guest_id: int,
    user: dict[str, Any] = Depends(require_roles("couple", "admin", "organisation")),
) -> dict[str, Any]:
    with get_db_connection() as conn:
        if not can_access_wedding(conn, user, wedding_id):
            raise HTTPException(status_code=403, detail="Not authorised for this wedding.")
        row = conn.execute("SELECT problem_json, assignments_json FROM weddings WHERE id = ?", (wedding_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Wedding not found.")
        prob = SeatingProblem.from_dict(json.loads(row["problem_json"]))
        prob.guests = [g for g in prob.guests if g.id != guest_id]
        for g in prob.guests:
            g.conflicts = [c for c in g.conflicts if c != guest_id]
        assigns = json.loads(row["assignments_json"] or "{}")
        assigns.pop(str(guest_id), None)
        conn.execute(
            "UPDATE weddings SET problem_json = ?, assignments_json = ? WHERE id = ?",
            (json.dumps(prob.to_dict()), json.dumps(assigns), wedding_id),
        )
        log_activity(conn, user, "COUPLE_REMOVED_GUEST", "wedding", wedding_id, f"Removed guest #{guest_id}")
    return {"problem": prob.to_dict()}


# ---------------------------------------------------------------------------
# 6. Shared Authorised Wedding Seating & Solver Integration
# ---------------------------------------------------------------------------


@router.get("/weddings/{wedding_id}/seating")
def get_wedding_seating(
    wedding_id: int,
    user: dict[str, Any] = Depends(require_roles("admin", "organisation", "employee", "couple")),
) -> dict[str, Any]:
    with get_db_connection() as conn:
        if not can_access_wedding(conn, user, wedding_id):
            raise HTTPException(status_code=403, detail="Not authorised to view this wedding's seating.")
        row = conn.execute(
            "SELECT w.*, o.name AS organisation_name FROM weddings w JOIN organisations o ON o.id = w.organisation_id WHERE w.id = ?",
            (wedding_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Wedding not found.")
    return {
        "wedding": _serialize_wedding_summary(row),
        "problem": json.loads(row["problem_json"]),
        "assignments": json.loads(row["assignments_json"] or "{}"),
    }


@router.post("/weddings/{wedding_id}/solve")
def solve_wedding_seating(
    wedding_id: int,
    req: SolveWeddingRequest,
    user: dict[str, Any] = Depends(require_roles("admin", "organisation", "employee", "couple")),
) -> dict[str, Any]:
    """Run Greedy + OR-Tools CP-SAT on a wedding, persist the optimal seating plan, and log activity."""
    with get_db_connection() as conn:
        if not can_access_wedding(conn, user, wedding_id):
            raise HTTPException(status_code=403, detail="Not authorised to optimise this wedding.")
        row = conn.execute("SELECT title, couple_user_id, problem_json FROM weddings WHERE id = ?", (wedding_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Wedding not found.")
        prob = SeatingProblem.from_dict(json.loads(row["problem_json"]))
        result = _run_and_persist_wedding_solve(
            conn,
            wedding_id=wedding_id,
            problem=prob,
            mode=req.mode,
            time_limit_seconds=req.time_limit_seconds,
        )
        log_activity(
            conn,
            user,
            "SOLVED_WEDDING_SEATING",
            "wedding",
            wedding_id,
            f"CP-SAT {result['summary']['status']} ({result['summary']['allocated_count']}/{result['summary']['total_guests']} seated, {result['summary']['family_splits']} splits)",
        )
        if row["couple_user_id"] and row["couple_user_id"] != user["id"]:
            create_notification(
                conn,
                row["couple_user_id"],
                "Seating Plan Updated",
                f"{user['full_name']} re-optimised {row['title']} ({result['summary']['status']}, {result['summary']['family_splits']} family splits).",
                "couple",
            )
    return result


# ---------------------------------------------------------------------------
# 7. Relatives / Guests Personal Invitation & Seat Dashboard
# ---------------------------------------------------------------------------


@router.get("/guest/dashboard")
def guest_dashboard(
    user: dict[str, Any] = Depends(require_roles("guest", "admin")),
) -> dict[str, Any]:
    with get_db_connection() as conn:
        links = conn.execute(
            """
            SELECT gl.*, w.title, w.couple_names, w.city, w.venue, w.start_date, w.end_date,
                   w.status AS wedding_status, w.problem_json, w.assignments_json,
                   o.name AS organisation_name
            FROM guest_links gl
            JOIN weddings w ON w.id = gl.wedding_id
            JOIN organisations o ON o.id = w.organisation_id
            WHERE gl.user_id = ?
            ORDER BY w.start_date ASC
            """,
            (user["id"],),
        ).fetchall()

        invitations = []
        for link in links:
            prob = json.loads(link["problem_json"])
            assigns = json.loads(link["assignments_json"] or "{}")
            guests = prob.get("guests", [])
            tables = prob.get("tables", [])
            guest_obj = next((g for g in guests if g["id"] == link["guest_id"]), None)
            assigned_table_id = assigns.get(str(link["guest_id"]))
            table_obj = next((t for t in tables if t["id"] == assigned_table_id), None)

            # Determine deterministic seat number at that table
            table_mates = sorted(
                [g for g in guests if assigns.get(str(g["id"])) == assigned_table_id and not g.get("cancelled")],
                key=lambda x: x["id"],
            )
            seat_number = None
            for idx, tm in enumerate(table_mates, start=1):
                if tm["id"] == link["guest_id"]:
                    seat_number = idx
                    break

            # Family grouping check
            fam_id = guest_obj.get("family_id") if guest_obj else None
            family_members = []
            all_family_together = True
            if fam_id:
                for g in guests:
                    if g.get("family_id") == fam_id and not g.get("cancelled"):
                        g_tid = assigns.get(str(g["id"]))
                        same_table = g_tid is not None and g_tid == assigned_table_id
                        if not same_table:
                            all_family_together = False
                        family_members.append(
                            {
                                "id": g["id"],
                                "name": g["name"],
                                "table_id": g_tid,
                                "same_table": same_table,
                                "is_me": g["id"] == link["guest_id"],
                                "elderly": bool(g.get("elderly")),
                                "wheelchair": bool(g.get("wheelchair")),
                            }
                        )

            funcs = conn.execute(
                "SELECT * FROM wedding_functions WHERE wedding_id = ? ORDER BY event_date ASC, start_time ASC",
                (link["wedding_id"],),
            ).fetchall()

            support_contact = conn.execute(
                """
                SELECT u.id, u.full_name, u.email, u.phone, ea.assignment_role, ea.responsibility
                FROM employee_assignments ea
                JOIN users u ON u.id = ea.employee_user_id
                WHERE ea.wedding_id = ?
                ORDER BY CASE ea.assignment_role WHEN 'head' THEN 0 ELSE 1 END
                LIMIT 1
                """,
                (link["wedding_id"],),
            ).fetchone()

            invitations.append(
                {
                    "wedding_id": link["wedding_id"],
                    "invitation_code": link["invitation_code"],
                    "rsvp_status": link["rsvp_status"],
                    "title": link["title"],
                    "couple_names": link["couple_names"],
                    "organisation_name": link["organisation_name"],
                    "city": link["city"],
                    "venue": link["venue"],
                    "start_date": link["start_date"],
                    "end_date": link["end_date"],
                    "wedding_status": link["wedding_status"],
                    "guest": guest_obj,
                    "assigned_table": table_obj,
                    "seat_number": seat_number,
                    "table_companions": [
                        {"id": tm["id"], "name": tm["name"], "family_id": tm.get("family_id")}
                        for tm in table_mates
                    ],
                    "family_id": fam_id,
                    "family_members": family_members,
                    "all_family_together": all_family_together if fam_id else None,
                    "functions": [dict(f) for f in funcs],
                    "support_contact": dict(support_contact) if support_contact else None,
                }
            )
    return {"invitations": invitations}


@router.patch("/guest/rsvp/{wedding_id}")
def guest_update_rsvp(
    wedding_id: int,
    req: RsvpUpdateRequest,
    user: dict[str, Any] = Depends(require_roles("guest")),
) -> dict[str, Any]:
    with get_db_connection() as conn:
        res = conn.execute(
            "UPDATE guest_links SET rsvp_status = ? WHERE wedding_id = ? AND user_id = ?",
            (req.rsvp_status, wedding_id, user["id"]),
        )
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Invitation not found for this guest.")
        log_activity(conn, user, "GUEST_RSVP_UPDATED", "wedding", wedding_id, f"rsvp={req.rsvp_status}")
    return {"wedding_id": wedding_id, "rsvp_status": req.rsvp_status}


# ---------------------------------------------------------------------------
# 8. Customer Support & Complaint Management System
# ---------------------------------------------------------------------------


@router.get("/support/tickets")
def list_support_tickets(
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Return ONLY support tickets authorised for the current user's role."""
    base_sql = """
        SELECT st.*, w.title AS wedding_title,
               gu.full_name AS guest_name, gu.role AS guest_role,
               eu.full_name AS assigned_employee_name
        FROM support_tickets st
        JOIN weddings w ON w.id = st.wedding_id
        JOIN users gu ON gu.id = st.guest_user_id
        LEFT JOIN users eu ON eu.id = st.assigned_employee_id
    """
    with get_db_connection() as conn:
        role = user["role"]
        if role == "admin":
            rows = conn.execute(base_sql + " ORDER BY st.updated_at DESC").fetchall()
        elif role == "organisation":
            rows = conn.execute(
                base_sql + " WHERE w.organisation_id = ? ORDER BY st.updated_at DESC",
                (user.get("organisation_id"),),
            ).fetchall()
        elif role == "employee":
            rows = conn.execute(
                base_sql
                + """
                WHERE st.assigned_employee_id = ?
                   OR st.wedding_id IN (SELECT wedding_id FROM employee_assignments WHERE employee_user_id = ?)
                ORDER BY st.updated_at DESC
                """,
                (user["id"], user["id"]),
            ).fetchall()
        elif role == "couple":
            rows = conn.execute(
                base_sql + " WHERE w.couple_user_id = ? ORDER BY st.updated_at DESC",
                (user["id"],),
            ).fetchall()
        else:  # guest — strictly only own tickets
            rows = conn.execute(
                base_sql + " WHERE st.guest_user_id = ? ORDER BY st.updated_at DESC",
                (user["id"],),
            ).fetchall()

        tickets = [_hydrate_ticket(conn, r) for r in rows]
    return {"tickets": tickets}


@router.post("/support/tickets")
def create_support_ticket(
    req: CreateTicketRequest,
    user: dict[str, Any] = Depends(require_roles("guest", "couple", "employee", "organisation", "admin")),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_db_connection() as conn:
        if not can_access_wedding(conn, user, req.wedding_id):
            raise HTTPException(
                status_code=403,
                detail="You can only raise support tickets for weddings you are authorised to access.",
            )

        wedding = conn.execute("SELECT id, title, couple_user_id FROM weddings WHERE id = ?", (req.wedding_id,)).fetchone()
        if not wedding:
            raise HTTPException(status_code=404, detail="Wedding not found.")

        # Auto-assign to the wedding's Head Employee (or any assigned employee)
        assigned_emp = conn.execute(
            """
            SELECT employee_user_id
            FROM employee_assignments
            WHERE wedding_id = ?
            ORDER BY CASE assignment_role WHEN 'head' THEN 0 ELSE 1 END, id ASC
            LIMIT 1
            """,
            (req.wedding_id,),
        ).fetchone()
        assigned_emp_id = assigned_emp["employee_user_id"] if assigned_emp else None

        guest_link = conn.execute(
            "SELECT guest_id FROM guest_links WHERE wedding_id = ? AND user_id = ?",
            (req.wedding_id, user["id"]),
        ).fetchone()
        guest_id = guest_link["guest_id"] if guest_link else None

        cur = conn.execute(
            """
            INSERT INTO support_tickets (
                wedding_id, guest_user_id, guest_id, assigned_employee_id,
                category, subject, description, priority, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)
            """,
            (
                req.wedding_id,
                user["id"],
                guest_id,
                assigned_emp_id,
                req.category.strip(),
                req.subject.strip(),
                req.description.strip(),
                req.priority,
                now,
                now,
            ),
        )
        tid = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO ticket_messages (ticket_id, sender_user_id, sender_role, sender_name, message, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (tid, user["id"], user["role"], user["full_name"], req.description.strip(), now),
        )

        # Notify assigned employee
        if assigned_emp_id and assigned_emp_id != user["id"]:
            create_notification(
                conn,
                assigned_emp_id,
                f"New Support Concern #{tid}",
                f"{user['full_name']} raised '{req.subject.strip()}' for {wedding['title']}.",
                "support",
            )

        log_activity(conn, user, "CREATED_SUPPORT_TICKET", "support_ticket", tid, req.subject.strip())
        row = conn.execute(
            """
            SELECT st.*, w.title AS wedding_title,
                   gu.full_name AS guest_name, gu.role AS guest_role,
                   eu.full_name AS assigned_employee_name
            FROM support_tickets st
            JOIN weddings w ON w.id = st.wedding_id
            JOIN users gu ON gu.id = st.guest_user_id
            LEFT JOIN users eu ON eu.id = st.assigned_employee_id
            WHERE st.id = ?
            """,
            (tid,),
        ).fetchone()
        ticket = _hydrate_ticket(conn, row)
    return {"ticket": ticket}


@router.post("/support/tickets/{ticket_id}/messages")
def reply_support_ticket(
    ticket_id: int,
    req: TicketMessageRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_db_connection() as conn:
        trow = conn.execute("SELECT * FROM support_tickets WHERE id = ?", (ticket_id,)).fetchone()
        if not trow:
            raise HTTPException(status_code=404, detail="Support ticket not found.")
        if not can_access_ticket(conn, user, dict(trow)):
            raise HTTPException(status_code=403, detail="Not authorised to reply on this ticket.")

        conn.execute(
            """
            INSERT INTO ticket_messages (ticket_id, sender_user_id, sender_role, sender_name, message, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (ticket_id, user["id"], user["role"], user["full_name"], req.message.strip(), now),
        )
        # If employee/org/admin replies on an 'open' ticket, automatically move it to 'in_progress'
        next_status = (
            "in_progress"
            if trow["status"] == "open" and user["role"] in ("employee", "organisation", "admin")
            else trow["status"]
        )
        conn.execute(
            "UPDATE support_tickets SET status = ?, updated_at = ? WHERE id = ?",
            (next_status, now, ticket_id),
        )

        # Notify the opposite party
        if user["id"] != trow["guest_user_id"]:
            create_notification(
                conn,
                trow["guest_user_id"],
                f"Reply on Concern #{ticket_id}",
                f"{user['full_name']}: {req.message.strip()[:120]}",
                "support",
            )
        elif trow["assigned_employee_id"] and user["id"] != trow["assigned_employee_id"]:
            create_notification(
                conn,
                trow["assigned_employee_id"],
                f"Guest Message on Ticket #{ticket_id}",
                f"{user['full_name']}: {req.message.strip()[:120]}",
                "support",
            )

        log_activity(conn, user, "REPLIED_TICKET", "support_ticket", ticket_id, req.message.strip()[:80])
        hydrated_row = conn.execute(
            """
            SELECT st.*, w.title AS wedding_title,
                   gu.full_name AS guest_name, gu.role AS guest_role,
                   eu.full_name AS assigned_employee_name
            FROM support_tickets st
            JOIN weddings w ON w.id = st.wedding_id
            JOIN users gu ON gu.id = st.guest_user_id
            LEFT JOIN users eu ON eu.id = st.assigned_employee_id
            WHERE st.id = ?
            """,
            (ticket_id,),
        ).fetchone()
        ticket = _hydrate_ticket(conn, hydrated_row)
    return {"ticket": ticket}


@router.patch("/support/tickets/{ticket_id}/status")
def update_ticket_status(
    ticket_id: int,
    req: TicketStatusRequest,
    user: dict[str, Any] = Depends(require_roles("employee", "organisation", "admin")),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_db_connection() as conn:
        trow = conn.execute("SELECT * FROM support_tickets WHERE id = ?", (ticket_id,)).fetchone()
        if not trow:
            raise HTTPException(status_code=404, detail="Support ticket not found.")
        if not can_access_ticket(conn, user, dict(trow)):
            raise HTTPException(status_code=403, detail="Not authorised to update this ticket.")

        next_emp = req.assigned_employee_id if req.assigned_employee_id is not None else trow["assigned_employee_id"]
        conn.execute(
            "UPDATE support_tickets SET status = ?, assigned_employee_id = ?, updated_at = ? WHERE id = ?",
            (req.status, next_emp, now, ticket_id),
        )
        create_notification(
            conn,
            trow["guest_user_id"],
            f"Ticket #{ticket_id} Marked {req.status.replace('_', ' ').title()}",
            f"{user['full_name']} updated '{trow['subject']}' to {req.status.replace('_', ' ')}.",
            "support",
        )
        log_activity(conn, user, "UPDATED_TICKET_STATUS", "support_ticket", ticket_id, f"status={req.status}")
        hydrated_row = conn.execute(
            """
            SELECT st.*, w.title AS wedding_title,
                   gu.full_name AS guest_name, gu.role AS guest_role,
                   eu.full_name AS assigned_employee_name
            FROM support_tickets st
            JOIN weddings w ON w.id = st.wedding_id
            JOIN users gu ON gu.id = st.guest_user_id
            LEFT JOIN users eu ON eu.id = st.assigned_employee_id
            WHERE st.id = ?
            """,
            (ticket_id,),
        ).fetchone()
        ticket = _hydrate_ticket(conn, hydrated_row)
    return {"ticket": ticket}


# ---------------------------------------------------------------------------
# 9. Notifications Endpoints
# ---------------------------------------------------------------------------


@router.get("/notifications")
def list_notifications(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with get_db_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM notifications WHERE user_id = ? ORDER BY id DESC LIMIT 30",
            (user["id"],),
        ).fetchall()
    items = [dict(r) for r in rows]
    unread_count = sum(1 for item in items if not item["is_read"])
    return {"notifications": items, "unread_count": unread_count}


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    with get_db_connection() as conn:
        conn.execute(
            "UPDATE notifications SET is_read = 1 WHERE id = ? AND user_id = ?",
            (notification_id, user["id"]),
        )
    return {"ok": True}


@router.post("/notifications/read-all")
def mark_all_notifications_read(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    with get_db_connection() as conn:
        conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user["id"],))
    return {"ok": True}
