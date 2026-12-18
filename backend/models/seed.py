"""Idempotent RBAC role/permission seeding and concurrency-safe ORGCODE-0001 allocator."""

from __future__ import annotations

import re

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .organisation import Organisation
from .rbac import Permission, Role, RolePermission

ORG_CODE_PATTERN = re.compile(r"^[A-Z0-9]{2,8}$")

CANONICAL_ROLES: list[tuple[str, str, str]] = [
    ("admin", "Admin / Developer", "Complete platform monitoring, organisation approval, and user/role management"),
    ("organisation", "Organisation", "Manages weddings, functions, employees, and wedding invitations for its organisation"),
    ("employee", "Employee", "Assigned organisation staff handling weddings, functions, seating, and support"),
    ("bride", "Bride", "Independent bride account linked to her invited wedding"),
    ("groom", "Groom", "Independent groom account linked to his invited wedding"),
    ("guest", "Relative / Guest", "Invited wedding guest capable of holding memberships across multiple weddings"),
]

CANONICAL_PERMISSIONS: list[tuple[str, str]] = [
    ("platform:all", "Full platform administrative access"),
    ("orgs:approve", "Approve, reject, or suspend organisation registrations"),
    ("orgs:read_all", "View all organisations across the platform"),
    ("users:manage", "Manage platform users and account status"),
    ("roles:manage", "Manage roles and permission mappings"),
    ("audit:read_all", "Inspect security and platform audit trails"),
    ("org:status_read", "View own organisation profile and approval status"),
    ("org:manage", "Manage approved organisation profile and settings"),
    ("employees:create", "Create organisation employee accounts and allocate Employee IDs"),
    ("employees:manage", "Manage organisation employees and active status"),
    ("employees:reset_password", "Initiate employee password recovery"),
    ("weddings:create", "Create new weddings under an approved organisation"),
    ("weddings:manage_org", "Manage weddings and functions belonging to own organisation"),
    ("weddings:read_all", "View all weddings platform-wide"),
    ("weddings:read_assigned", "View weddings assigned to the employee"),
    ("wedding:read_own", "View own wedding dashboard and progress"),
    ("invitations:manage_org", "Issue, revoke, and regenerate bride, groom, and guest invitations"),
    ("invitations:guest_manage_own", "Issue and revoke individual guest invitations for own wedding"),
    ("guests:manage_own_wedding", "Add and update guests and seating preferences on own wedding"),
    ("assignments:manage_org", "Assign employees to organisation weddings and functions"),
    ("seating:manage_assigned", "Run seating optimisation on assigned weddings"),
    ("seating:view_own", "View seating arrangements for own wedding"),
    ("seating:view_own_seat", "View own assigned table, seat, and family grouping"),
    ("seating:request_change", "Request seating updates or raise concerns"),
    ("invitation:read_own", "Access own personal wedding invitations"),
    ("rsvp:update_own", "Update own wedding RSVP status"),
    ("support:handle_assigned", "Respond to and resolve assigned customer support tickets"),
    ("support:create_own", "Create and track own support concerns"),
]

ROLE_PERMISSION_MAP: dict[str, list[str]] = {
    "admin": [
        "platform:all",
        "orgs:approve",
        "orgs:read_all",
        "users:manage",
        "roles:manage",
        "audit:read_all",
        "weddings:read_all",
    ],
    "organisation": [
        "org:status_read",
        "org:manage",
        "employees:create",
        "employees:manage",
        "employees:reset_password",
        "weddings:create",
        "weddings:manage_org",
        "invitations:manage_org",
        "assignments:manage_org",
    ],
    "employee": [
        "weddings:read_assigned",
        "seating:manage_assigned",
        "support:handle_assigned",
    ],
    "bride": [
        "wedding:read_own",
        "guests:manage_own_wedding",
        "invitations:guest_manage_own",
        "seating:view_own",
        "seating:request_change",
        "support:create_own",
    ],
    "groom": [
        "wedding:read_own",
        "guests:manage_own_wedding",
        "invitations:guest_manage_own",
        "seating:view_own",
        "seating:request_change",
        "support:create_own",
    ],
    "guest": [
        "invitation:read_own",
        "rsvp:update_own",
        "seating:view_own_seat",
        "support:create_own",
    ],
}


def seed_roles_and_permissions(db: Session) -> dict[str, Role]:
    """Idempotently seed canonical roles, permissions, and role_permissions mappings."""
    roles_by_code: dict[str, Role] = {}
    for code, name, desc in CANONICAL_ROLES:
        role = db.scalar(select(Role).where(Role.code == code))
        if role is None:
            role = Role(code=code, name=name, description=desc)
            db.add(role)
            db.flush()
        roles_by_code[code] = role

    perms_by_code: dict[str, Permission] = {}
    for code, desc in CANONICAL_PERMISSIONS:
        perm = db.scalar(select(Permission).where(Permission.code == code))
        if perm is None:
            perm = Permission(code=code, description=desc)
            db.add(perm)
            db.flush()
        perms_by_code[code] = perm

    for role_code, perm_codes in ROLE_PERMISSION_MAP.items():
        role = roles_by_code[role_code]
        for perm_code in perm_codes:
            perm = perms_by_code[perm_code]
            existing = db.scalar(
                select(RolePermission).where(
                    RolePermission.role_id == role.id,
                    RolePermission.permission_id == perm.id,
                )
            )
            if existing is None:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    db.flush()
    return roles_by_code


def normalize_org_code(raw_code: str) -> str:
    """Validate and normalise an organisation code used in ORGCODE-0001 Employee IDs."""
    code = raw_code.strip().upper()
    if not ORG_CODE_PATTERN.fullmatch(code):
        raise ValueError(
            "Organisation code must be 2 to 8 uppercase alphanumeric characters (e.g., ABC, RBE)."
        )
    return code


def allocate_next_employee_code(db: Session, organisation_id: int) -> str:
    """Atomically increment organisations.employee_seq and format globally unique ORGCODE-0001.

    Uses a single atomic UPDATE ... RETURNING statement so concurrent creations cannot
    generate duplicate Employee IDs, and deactivated IDs are never reused.
    """
    stmt = (
        update(Organisation)
        .where(Organisation.id == organisation_id)
        .values(employee_seq=Organisation.employee_seq + 1)
        .returning(Organisation.org_code, Organisation.employee_seq)
    )
    row = db.execute(stmt).first()
    if row is None:
        raise ValueError(f"Organisation {organisation_id} not found.")
    org_code, seq = row[0], int(row[1])
    return f"{org_code}-{seq:04d}"
