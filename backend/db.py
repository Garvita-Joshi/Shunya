"""SQLite database layer, schema migration, and realistic demo seed data for the Shunya RBAC platform."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
_IS_AWS_LAMBDA = bool(os.environ.get("AWS_LAMBDA_FUNCTION_NAME") or os.environ.get("AWS_EXECUTION_ENV"))
_CUSTOM_DATA_DIR = os.environ.get("SHUNYA_DATA_DIR", "").strip()
DATA_DIR = (
    Path(_CUSTOM_DATA_DIR)
    if _CUSTOM_DATA_DIR
    else (Path("/tmp/shunya_data") if _IS_AWS_LAMBDA else ROOT_DIR / "data")
)
DEFAULT_DB_PATH = DATA_DIR / "shunya_platform.db"

if str(ROOT_DIR / "src") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "src"))

from shaadi_solver import SeatingProblem, solve_cpsat  # noqa: E402
from .auth import hash_password, verify_password  # noqa: E402

LEGACY_DEMO_ACCOUNT_PASSWORDS: dict[str, str] = {
    "admin@shunya.in": "Admin@123",
    "org@royalbandhan.in": "Org@123",
    "org@utsavheritage.in": "Org@123",
    "rohit@royalbandhan.in": "Emp@123",
    "ananya@royalbandhan.in": "Emp@123",
    "kabir@utsavheritage.in": "Emp@123",
    "couple@sharmaverma.in": "Couple@123",
    "couple@patelmehta.in": "Couple@123",
    "dadi@sharmaverma.in": "Guest@123",
    "uncle.ramesh@sharmaverma.in": "Guest@123",
}


def disable_seeded_legacy_demo_accounts(conn: sqlite3.Connection) -> int:
    """Non-destructively disable seeded demo accounts that still use predictable passwords outside dev."""
    disabled = 0
    for email, demo_pw in LEGACY_DEMO_ACCOUNT_PASSWORDS.items():
        row = conn.execute(
            "SELECT id, password_hash, active FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if row and int(row["active"] or 0) == 1 and verify_password(demo_pw, row["password_hash"] or ""):
            conn.execute(
                "UPDATE users SET active = 0, password_hash = '!DISABLED_DEMO_IN_PRODUCTION!' WHERE id = ?",
                (row["id"],),
            )
            disabled += 1
    return disabled

_ACTIVE_DB_PATH: Path = Path(os.environ.get("SHUNYA_DB_PATH", str(DEFAULT_DB_PATH)))


def set_db_path(path: str | Path) -> None:
    """Override the SQLite database path (used by automated tests for isolated DBs)."""
    global _ACTIVE_DB_PATH
    _ACTIVE_DB_PATH = Path(path)


def get_db_path() -> Path:
    return _ACTIVE_DB_PATH


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def get_db_connection() -> Iterator[sqlite3.Connection]:
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS organisations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    city TEXT NOT NULL DEFAULT 'Jaipur',
    contact_email TEXT NOT NULL,
    plan TEXT NOT NULL DEFAULT 'Enterprise',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin', 'organisation', 'employee', 'couple', 'guest')),
    organisation_id INTEGER REFERENCES organisations(id) ON DELETE SET NULL,
    active INTEGER NOT NULL DEFAULT 1,
    phone TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS weddings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    organisation_id INTEGER NOT NULL REFERENCES organisations(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    couple_names TEXT NOT NULL,
    couple_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    city TEXT NOT NULL DEFAULT 'Jaipur',
    venue TEXT NOT NULL DEFAULT 'Rambagh Palace Lawns',
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('upcoming', 'ongoing', 'completed')) DEFAULT 'upcoming',
    progress_pct INTEGER NOT NULL DEFAULT 25,
    problem_json TEXT NOT NULL,
    assignments_json TEXT NOT NULL DEFAULT '{}',
    last_solver_summary_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS wedding_functions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    wedding_id INTEGER NOT NULL REFERENCES weddings(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    event_date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    venue TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'scheduled',
    notes TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS employee_assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    wedding_id INTEGER NOT NULL REFERENCES weddings(id) ON DELETE CASCADE,
    function_id INTEGER REFERENCES wedding_functions(id) ON DELETE SET NULL,
    employee_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    assignment_role TEXT NOT NULL CHECK(assignment_role IN ('head', 'member')) DEFAULT 'member',
    responsibility TEXT NOT NULL,
    schedule_notes TEXT DEFAULT '',
    status TEXT NOT NULL CHECK(status IN ('assigned', 'in_progress', 'completed')) DEFAULT 'assigned',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS guest_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    wedding_id INTEGER NOT NULL REFERENCES weddings(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    guest_id INTEGER NOT NULL,
    invitation_code TEXT NOT NULL,
    rsvp_status TEXT NOT NULL CHECK(rsvp_status IN ('confirmed', 'pending', 'declined')) DEFAULT 'confirmed',
    UNIQUE(wedding_id, user_id)
);

CREATE TABLE IF NOT EXISTS support_tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    wedding_id INTEGER NOT NULL REFERENCES weddings(id) ON DELETE CASCADE,
    guest_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    guest_id INTEGER,
    assigned_employee_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    category TEXT NOT NULL DEFAULT 'seating_preference',
    subject TEXT NOT NULL,
    description TEXT NOT NULL,
    priority TEXT NOT NULL CHECK(priority IN ('low', 'medium', 'high')) DEFAULT 'medium',
    status TEXT NOT NULL CHECK(status IN ('open', 'in_progress', 'resolved', 'closed')) DEFAULT 'open',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ticket_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id INTEGER NOT NULL REFERENCES support_tickets(id) ON DELETE CASCADE,
    sender_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    sender_role TEXT NOT NULL,
    sender_name TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    link_tab TEXT DEFAULT 'support',
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS activity_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    actor_name TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    action TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id TEXT DEFAULT '',
    details TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS platform_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def log_activity(
    conn: sqlite3.Connection,
    user: Optional[dict[str, Any]],
    action: str,
    target_type: str,
    target_id: Any = "",
    details: str = "",
) -> None:
    conn.execute(
        """
        INSERT INTO activity_logs (actor_user_id, actor_name, actor_role, action, target_type, target_id, details, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user["id"] if user else None,
            user["full_name"] if user else "System",
            user["role"] if user else "system",
            action,
            target_type,
            str(target_id),
            details,
            utc_now_iso(),
        ),
    )


def create_notification(
    conn: sqlite3.Connection,
    user_id: int,
    title: str,
    body: str,
    link_tab: str = "support",
) -> None:
    conn.execute(
        """
        INSERT INTO notifications (user_id, title, body, link_tab, is_read, created_at)
        VALUES (?, ?, ?, ?, 0, ?)
        """,
        (user_id, title, body, link_tab, utc_now_iso()),
    )


def _load_seed_problem(filename: str) -> tuple[dict[str, Any], dict[str, int], dict[str, Any]]:
    path = DATA_DIR / filename
    prob = SeatingProblem.from_json_file(path)
    sol = solve_cpsat(prob, time_limit_seconds=4.0)
    assignments = {str(k): int(v) for k, v in sol.assignments.items()}
    summary = {
        "solver": "CP-SAT",
        "status": sol.status,
        "feasible": sol.feasible,
        "solve_time_ms": round(sol.solve_time_ms, 2),
        "allocated_count": len(assignments),
        "total_guests": len(prob.active_guests()),
        "family_splits": sol.breakdown.family_splits if sol.breakdown else 0,
        "total_penalty": sol.breakdown.total_penalty if sol.breakdown else 0,
    }
    return prob.to_dict(), assignments, summary


def init_and_seed_db() -> None:
    """Create tables if missing; seed demo data ONLY in development and disable predictable demo accounts in prod."""
    app_env = os.environ.get("APP_ENV", "development").strip().lower()
    with get_db_connection() as conn:
        conn.executescript(SCHEMA_SQL)

        if app_env != "development":
            disable_seeded_legacy_demo_accounts(conn)
            return

        existing = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()["cnt"]
        if existing > 0:
            return

        now = utc_now_iso()

        # 1. Organisations
        cur = conn.execute(
            "INSERT INTO organisations (name, city, contact_email, plan, created_at) VALUES (?, ?, ?, ?, ?)",
            ("Royal Bandhan Events", "Jaipur", "hello@royalbandhan.in", "Royal Enterprise", now),
        )
        org1_id = cur.lastrowid

        cur = conn.execute(
            "INSERT INTO organisations (name, city, contact_email, plan, created_at) VALUES (?, ?, ?, ?, ?)",
            ("Utsav Heritage Planners", "Udaipur", "team@utsavheritage.in", "Pro", now),
        )
        org2_id = cur.lastrowid

        # 2. Users across all 5 roles
        def add_user(email: str, password: str, name: str, role: str, org_id: Optional[int], phone: str = "") -> int:
            c = conn.execute(
                """
                INSERT INTO users (email, password_hash, full_name, role, organisation_id, active, phone, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (email.lower(), hash_password(password), name, role, org_id, phone, now),
            )
            return int(c.lastrowid)

        admin_id = add_user("admin@shunya.in", "Admin@123", "Arjun Mehta (Admin)", "admin", None, "+91 98290 10001")
        org1_user_id = add_user("org@royalbandhan.in", "Org@123", "Priya Kapoor (Org Director)", "organisation", org1_id, "+91 98290 20002")
        add_user("org@utsavheritage.in", "Org@123", "Vikramaditya Singh", "organisation", org2_id, "+91 98290 20003")

        emp_rohit_id = add_user("rohit@royalbandhan.in", "Emp@123", "Rohit Verma", "employee", org1_id, "+91 98290 30001")
        emp_ananya_id = add_user("ananya@royalbandhan.in", "Emp@123", "Ananya Joshi", "employee", org1_id, "+91 98290 30002")
        emp_kabir_id = add_user("kabir@utsavheritage.in", "Emp@123", "Kabir Rathore", "employee", org2_id, "+91 98290 30003")

        couple1_id = add_user("couple@sharmaverma.in", "Couple@123", "Kavya & Vikram (Bride & Groom)", "couple", org1_id, "+91 98290 40001")
        couple2_id = add_user("couple@patelmehta.in", "Couple@123", "Diya & Dev (Bride & Groom)", "couple", org1_id, "+91 98290 40002")

        guest_dadi_id = add_user("dadi@sharmaverma.in", "Guest@123", "Dadi Savitri Sharma", "guest", org1_id, "+91 98290 50001")
        guest_uncle_id = add_user("uncle.ramesh@sharmaverma.in", "Guest@123", "Uncle Ramesh Sharma", "guest", org1_id, "+91 98290 50002")

        # 3. Weddings (Ongoing, Upcoming, Completed) backed by real CP-SAT solutions
        p50_dict, p50_assign, p50_summary = _load_seed_problem("wedding_50_full.json")
        p20_dict, p20_assign, p20_summary = _load_seed_problem("level2_constraints_20.json")
        p10_dict, p10_assign, p10_summary = _load_seed_problem("level1_basic_10.json")

        cur = conn.execute(
            """
            INSERT INTO weddings (
                organisation_id, title, couple_names, couple_user_id, city, venue,
                start_date, end_date, status, progress_pct,
                problem_json, assignments_json, last_solver_summary_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                org1_id,
                "Sharma–Verma Royal Pink City Wedding",
                "Kavya Sharma & Vikram Verma",
                couple1_id,
                "Jaipur",
                "Rambagh Palace Lawns, Jaipur",
                "2026-12-18",
                "2026-12-20",
                "ongoing",
                78,
                json.dumps(p50_dict),
                json.dumps(p50_assign),
                json.dumps(p50_summary),
                now,
            ),
        )
        w1_id = int(cur.lastrowid)

        cur = conn.execute(
            """
            INSERT INTO weddings (
                organisation_id, title, couple_names, couple_user_id, city, venue,
                start_date, end_date, status, progress_pct,
                problem_json, assignments_json, last_solver_summary_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                org1_id,
                "Patel–Mehta Winter Heritage Sangeet",
                "Diya Patel & Dev Mehta",
                couple2_id,
                "Jaipur",
                "Jai Mahal Palace Courtyard, Jaipur",
                "2027-01-12",
                "2027-01-14",
                "upcoming",
                45,
                json.dumps(p20_dict),
                json.dumps(p20_assign),
                json.dumps(p20_summary),
                now,
            ),
        )
        w2_id = int(cur.lastrowid)

        cur = conn.execute(
            """
            INSERT INTO weddings (
                organisation_id, title, couple_names, couple_user_id, city, venue,
                start_date, end_date, status, progress_pct,
                problem_json, assignments_json, last_solver_summary_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                org1_id,
                "Kapoor–Singhania Grand Reception",
                "Rhea Kapoor & Nikhil Singhania",
                None,
                "Jaipur",
                "Fairmont Jaipur Durbar Hall",
                "2026-11-22",
                "2026-11-23",
                "completed",
                100,
                json.dumps(p10_dict),
                json.dumps(p10_assign),
                json.dumps(p10_summary),
                now,
            ),
        )
        w3_id = int(cur.lastrowid)

        cur = conn.execute(
            """
            INSERT INTO weddings (
                organisation_id, title, couple_names, couple_user_id, city, venue,
                start_date, end_date, status, progress_pct,
                problem_json, assignments_json, last_solver_summary_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                org2_id,
                "Rathore–Bansal Lakefront Celebration",
                "Isha Rathore & Amit Bansal",
                None,
                "Udaipur",
                "Taj Lake Palace, Udaipur",
                "2027-02-05",
                "2027-02-07",
                "upcoming",
                30,
                json.dumps(p10_dict),
                json.dumps(p10_assign),
                json.dumps(p10_summary),
                now,
            ),
        )
        w4_id = int(cur.lastrowid)

        # 4. Wedding Functions (for Central Calendar)
        def add_func(wid: int, name: str, d: str, st: str, et: str, venue: str, status: str, notes: str) -> int:
            c = conn.execute(
                """
                INSERT INTO wedding_functions (wedding_id, name, event_date, start_time, end_time, venue, status, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (wid, name, d, st, et, venue, status, notes),
            )
            return int(c.lastrowid)

        f1_mehendi = add_func(w1_id, "Mehendi & High Tea", "2026-12-18", "14:00", "17:30", "Surya Mahal Verandah", "completed", "Elderly shaded seating near verandah")
        f1_sangeet = add_func(w1_id, "Royal Sangeet Gala", "2026-12-18", "19:30", "23:30", "Rambagh Palace Lawns", "ongoing", "50 guests, 7 tables, warm & wheelchair accessible bays verified")
        f1_pheras = add_func(w1_id, "Wedding Ceremony & Pheras", "2026-12-19", "18:00", "22:00", "Jaipur Pavilion Mandap", "scheduled", "Front row reserved for grandparents & parents")
        f1_reception = add_func(w1_id, "Grand Reception Banquet", "2026-12-20", "19:00", "23:30", "Swarna Mahal Ballroom", "scheduled", "CP-SAT seating map active with +16 RSVP buffer seats")

        f2_sangeet = add_func(w2_id, "Sangeet & Folk Night", "2027-01-12", "19:00", "23:00", "Jai Mahal Courtyard", "scheduled", "Heaters requested around Tables 1-2")
        f2_reception = add_func(w2_id, "Reception Dinner", "2027-01-14", "20:00", "23:30", "Darbar Hall", "scheduled", "VIP family tables near stage")

        f3_reception = add_func(w3_id, "Winter Reception Banquet", "2026-11-23", "19:30", "23:00", "Fairmont Durbar Hall", "completed", "Zero seating complaints; 100% families intact")
        f4_haldi = add_func(w4_id, "Lakefront Haldi", "2027-02-05", "11:00", "14:00", "Lily Pond Terrace", "scheduled", "Outdoor sunlit seating")

        # 5. Employee Assignments (Head & Team Member roles + schedules)
        def add_assign(wid: int, fid: Optional[int], eid: int, role: str, resp: str, sched: str, st: str) -> None:
            conn.execute(
                """
                INSERT INTO employee_assignments (
                    wedding_id, function_id, employee_user_id, assignment_role,
                    responsibility, schedule_notes, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (wid, fid, eid, role, resp, sched, st, now),
            )

        add_assign(w1_id, f1_sangeet, emp_rohit_id, "head", "Lead Seating Strategist & VIP Escort", "17:30 Setup check · 19:00 Guest seating · 20:00 Live reallocations", "in_progress")
        add_assign(w1_id, f1_reception, emp_rohit_id, "head", "Reception Floor Plan & CP-SAT Reallocation Head", "17:00 Table heater & wheelchair bay audit", "assigned")
        add_assign(w1_id, f1_sangeet, emp_ananya_id, "member", "Grandparent & Wheelchair Hospitality Desk", "18:30 Welcome elders · Assist Tables 1-4", "in_progress")
        add_assign(w1_id, f1_mehendi, emp_ananya_id, "member", "Family Seating Check-in Coordinator", "13:30–17:30 Verandah entry desk", "completed")
        add_assign(w2_id, f2_sangeet, emp_rohit_id, "member", "Seating Optimisation & Conflict Audit", "Pre-event CP-SAT verification & table layout", "assigned")
        add_assign(w2_id, f2_reception, emp_ananya_id, "head", "Guest Support & Family Seating Lead", "Coordinate couple preferences & RSVP changes", "assigned")
        add_assign(w3_id, f3_reception, emp_rohit_id, "head", "Overall Banquet Seating Head", "Completed with 0 splits & 0 complaints", "completed")
        add_assign(w3_id, f3_reception, emp_ananya_id, "member", "Guest Helpdesk & Ticket Resolution", "Completed all guest queries on time", "completed")
        add_assign(w4_id, f4_haldi, emp_kabir_id, "head", "Udaipur Lakefront Venue & Seating Head", "10:00 AM Setup & Guest Greeting", "assigned")

        # 6. Guest Links (connecting guest users to exact Guest IDs inside Wedding #1)
        conn.execute(
            "INSERT INTO guest_links (wedding_id, user_id, guest_id, invitation_code, rsvp_status) VALUES (?, ?, ?, ?, ?)",
            (w1_id, guest_dadi_id, 101, "SHARMA-F01-101", "confirmed"),
        )
        conn.execute(
            "INSERT INTO guest_links (wedding_id, user_id, guest_id, invitation_code, rsvp_status) VALUES (?, ?, ?, ?, ?)",
            (w1_id, guest_uncle_id, 107, "SHARMA-F02-107", "confirmed"),
        )

        # 7. Seed Support Tickets & Messages
        cur = conn.execute(
            """
            INSERT INTO support_tickets (
                wedding_id, guest_user_id, guest_id, assigned_employee_id,
                category, subject, description, priority, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                w1_id,
                guest_dadi_id,
                101,
                emp_rohit_id,
                "accessibility",
                "Confirm wheelchair ramp & heater near our family table",
                "Namaste! Please confirm that my wheelchair has clear space next to Dada Omprakash and the Sharma family, away from any cold entrance breeze.",
                "high",
                "in_progress",
                now,
                now,
            ),
        )
        t1_id = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO ticket_messages (ticket_id, sender_user_id, sender_role, sender_name, message, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (t1_id, guest_dadi_id, "guest", "Dadi Savitri Sharma", "Namaste! Please confirm wheelchair space and a warm seat with the Sharma family.", now),
        )
        conn.execute(
            """
            INSERT INTO ticket_messages (ticket_id, sender_user_id, sender_role, sender_name, message, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (t1_id, emp_rohit_id, "employee", "Rohit Verma", "Namaste Dadi ji! Confirmed — you and all 6 Sharma family members (F01) are seated together on a warm, draught-free, wheelchair-accessible table with 2 dedicated seat-units for your wheelchair.", now),
        )

        cur = conn.execute(
            """
            INSERT INTO support_tickets (
                wedding_id, guest_user_id, guest_id, assigned_employee_id,
                category, subject, description, priority, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                w1_id,
                couple1_id,
                None,
                emp_ananya_id,
                "seating_change",
                "Please double-check Uncle Ramesh and Uncle Suresh stay at different tables",
                "Hi team, just making sure our CP-SAT plan keeps Uncle Ramesh (#107) and Uncle Suresh (#115) strictly separated for tonight's Sangeet.",
                "medium",
                "open",
                now,
                now,
            ),
        )
        t2_id = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO ticket_messages (ticket_id, sender_user_id, sender_role, sender_name, message, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (t2_id, couple1_id, "couple", "Kavya & Vikram (Bride & Groom)", "Please verify Uncle Ramesh (#107) and Uncle Suresh (#115) are at separate tables.", now),
        )

        # 8. Seed Notifications
        create_notification(conn, guest_dadi_id, "Support Reply from Rohit Verma", "Your wheelchair & warm family table has been confirmed for tonight's Sangeet.", "support")
        create_notification(conn, emp_rohit_id, "Assigned as Seating Head", "You are Lead Seating Strategist for Sharma–Verma Royal Pink City Wedding.", "employee")
        create_notification(conn, emp_ananya_id, "New Couple Request (#2)", "Kavya & Vikram asked to verify Uncle Ramesh & Uncle Suresh separation.", "support")
        create_notification(conn, couple1_id, "CP-SAT Seating Plan Ready", "All 50 guests allocated with 0 family splits and 0 hard constraint violations.", "couple")
        create_notification(conn, org1_user_id, "Ongoing Wedding Active", "Sharma–Verma Royal Pink City Wedding is live today at Rambagh Palace Lawns.", "org")

        # 9. Platform Settings
        settings = {
            "platform_name": "Shunya — Royal Wedding Management & Seating Platform",
            "default_solver_time_limit": "8.0",
            "default_optimisation_mode": "lexicographic",
            "allow_guest_self_registration": "true",
            "support_auto_assign": "true",
            "maintenance_mode": "false",
        }
        for k, v in settings.items():
            conn.execute(
                "INSERT INTO platform_settings (key, value, updated_at) VALUES (?, ?, ?)",
                (k, v, now),
            )

        # 10. Activity Logs
        log_activity(conn, {"id": admin_id, "full_name": "Arjun Mehta (Admin)", "role": "admin"}, "PLATFORM_INITIALISED", "system", "shunya", "Seeded 2 organisations, 4 weddings, 10 users across 5 roles")
        log_activity(conn, {"id": org1_user_id, "full_name": "Priya Kapoor (Org Director)", "role": "organisation"}, "SOLVED_WEDDING_SEATING", "wedding", w1_id, "CP-SAT OPTIMAL allocation for 50 guests (0 family splits)")
        log_activity(conn, {"id": emp_rohit_id, "full_name": "Rohit Verma", "role": "employee"}, "REPLIED_TICKET", "support_ticket", t1_id, "Confirmed accessible & warm family table for Dadi Savitri Sharma")
