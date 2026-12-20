"""Phase E Complete Wedding Operations Router (/api/v1/ops/*):
Lifecycle, Venues, Functions, CSV Guests, Function RSVPs, Families, Tasks, Vendors, Budgets,
Calendar Conflicts, Real Progress Analytics, Function-Scoped Seating, and CSV Reports.
"""

from __future__ import annotations

import csv
import io
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR / "src") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "src"))

from shaadi_solver import Guest, SOLVER_STRATEGIES, SeatingProblem, Table  # noqa: E402

from backend.core.database import get_db
from backend.core.rbac import (
    AuthContext,
    assert_org_ownership,
    assert_wedding_access,
    assert_wedding_planner_access,
    get_current_auth_context,
    require_approved_organisation,
    require_roles,
)
from backend.models import (
    BudgetItem,
    EmployeeAssignment,
    EmployeeProfile,
    FamilyGroup,
    FunctionGuestInvitation,
    GuestCheckIn,
    GuestProfile,
    SeatingPreference,
    User,
    VALID_WEDDING_TRANSITIONS,
    Wedding,
    WeddingBudget,
    WeddingFunction,
    WeddingMembership,
    WeddingTask,
    WeddingVendor,
    WeddingVenue,
)
from backend.schemas.operations_v1 import (
    AssignFunctionGuestsRequest,
    CreateBudgetItemRequest,
    CreateFamilyGroupRequest,
    CreateOpsFunctionRequest,
    CreateVendorRequest,
    CreateVenueRequest,
    FunctionSeatingSolveRequest,
    GuestCsvImportRequest,
    GuestFunctionRSVPRequest,
    UpdateBudgetItemRequest,
    UpdateGuestDetailRequest,
    UpdateOpsTaskRequest,
    UpdateVendorRequest,
    UpdateVenueRequest,
    UpsertBudgetRequest,
    WeddingLifecycleUpdateRequest,
)
from backend.services.audit_service import record_audit
from backend.services.auth_service import ensure_utc, normalize_email, normalize_phone, utc_now
from backend.services.notification_service import (
    get_org_owner_user_ids,
    notify_users,
    notify_wedding_audience,
)
from backend.services.qr_checkin_service import (
    check_in_guest_by_token,
    issue_qr_token,
)

router = APIRouter(prefix="/api/v1/ops", tags=["Wedding Operations v1"])


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _safe_json(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return fallback


def _times_overlap(start_a: str, end_a: str, start_b: str, end_b: str) -> bool:
    return max(start_a, start_b) < min(end_a, end_b)


def _serialize_venue(v: WeddingVenue) -> dict[str, Any]:
    return {
        "id": v.id,
        "wedding_id": v.wedding_id,
        "name": v.name,
        "address": v.address,
        "map_url": v.map_url,
        "latitude": v.latitude,
        "longitude": v.longitude,
        "venue_type": v.venue_type,
        "capacity": v.capacity,
        "contact_name": v.contact_name,
        "contact_phone": v.contact_phone,
        "facilities": _safe_json(v.facilities_json, []),
        "accessibility_info": v.accessibility_info,
        "notes": v.notes,
    }


def _serialize_vendor(v: WeddingVendor, *, include_financials: bool) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": v.id,
        "wedding_id": v.wedding_id,
        "name": v.name,
        "category": v.category,
        "contact_person": v.contact_person,
        "phone": v.phone,
        "email": v.email,
        "address": v.address,
        "services_provided": v.services_provided,
        "assigned_function_ids": _safe_json(v.assigned_function_ids_json, []),
        "booking_status": v.booking_status,
        "notes": v.notes,
    }
    if include_financials:
        data.update(
            {
                "contract_ref": v.contract_ref,
                "payment_status": v.payment_status,
                "agreed_amount_inr": v.agreed_amount_inr,
                "advance_amount_inr": v.advance_amount_inr,
                "remaining_amount_inr": max(0, v.agreed_amount_inr - v.advance_amount_inr),
                "payment_due_date": v.payment_due_date,
            }
        )
    return data


# ---------------------------------------------------------------------------
# E1 — WEDDING PROFILE & LIFECYCLE MANAGEMENT
# ---------------------------------------------------------------------------


@router.patch("/weddings/{wedding_id}/lifecycle")
def update_wedding_lifecycle(
    wedding_id: int,
    payload: WeddingLifecycleUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_planner_access(db, ctx, wedding_id, allow_employee=False)

    if payload.status is not None and payload.status != wedding.status:
        allowed = VALID_WEDDING_TRANSITIONS.get(wedding.status, set())
        if payload.status not in allowed:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid lifecycle transition from '{wedding.status}' to '{payload.status}'.",
            )
        wedding.status = payload.status

    new_start = payload.start_date.strip() if payload.start_date else wedding.start_date
    new_end = payload.end_date.strip() if payload.end_date else wedding.end_date
    if new_start > new_end:
        raise HTTPException(status_code=400, detail="start_date cannot be after end_date.")
    wedding.start_date = new_start
    wedding.end_date = new_end

    for field in (
        "title",
        "couple_names",
        "city",
        "venue",
        "description",
        "contact_email",
        "contact_phone",
        "operational_notes",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(wedding, field, val.strip())

    if payload.archive is True:
        wedding.archived_at = utc_now()
    elif payload.archive is False:
        wedding.archived_at = None

    record_audit(
        db,
        event_type="wedding.lifecycle_updated",
        actor_user=ctx.user,
        organisation_id=wedding.organisation_id,
        wedding_id=wedding.id,
        target_type="wedding",
        target_id=wedding.id,
        ip_address=_ip(request),
        metadata={"status": wedding.status},
    )
    db.commit()
    db.refresh(wedding)
    return {
        "wedding": {
            "id": wedding.id,
            "title": wedding.title,
            "couple_names": wedding.couple_names,
            "city": wedding.city,
            "venue": wedding.venue,
            "description": wedding.description,
            "contact_email": wedding.contact_email,
            "contact_phone": wedding.contact_phone,
            "operational_notes": wedding.operational_notes,
            "start_date": wedding.start_date,
            "end_date": wedding.end_date,
            "status": wedding.status,
            "archived_at": ensure_utc(wedding.archived_at).isoformat() if wedding.archived_at else None,
        }
    }


# ---------------------------------------------------------------------------
# E3 — VENUE & LOCATION MANAGEMENT + E2 FUNCTIONS WITH CAPACITY / CONFLICT CHECKS
# ---------------------------------------------------------------------------


@router.get("/weddings/{wedding_id}/venues")
def list_venues(
    wedding_id: int,
    ctx: AuthContext = Depends(require_roles("admin", "organisation", "employee", "bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=True, allow_couple=True)
    venues = db.scalars(
        select(WeddingVenue).where(WeddingVenue.wedding_id == wedding.id).order_by(WeddingVenue.id.asc())
    ).all()
    return {"venues": [_serialize_venue(v) for v in venues]}


@router.post("/weddings/{wedding_id}/venues", status_code=201)
def create_venue(
    wedding_id: int,
    payload: CreateVenueRequest,
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_planner_access(db, ctx, wedding_id, allow_employee=False)
    v = WeddingVenue(
        organisation_id=wedding.organisation_id,
        wedding_id=wedding.id,
        name=payload.name.strip(),
        address=payload.address.strip(),
        map_url=payload.map_url.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
        venue_type=payload.venue_type.strip(),
        capacity=payload.capacity,
        contact_name=payload.contact_name.strip(),
        contact_phone=payload.contact_phone.strip(),
        facilities_json=json.dumps([f.strip() for f in payload.facilities if f.strip()]),
        accessibility_info=payload.accessibility_info.strip(),
        notes=payload.notes.strip(),
    )
    db.add(v)
    db.commit()
    db.refresh(v)
    return {"venue": _serialize_venue(v)}


@router.patch("/weddings/{wedding_id}/venues/{venue_id}")
def update_venue(
    wedding_id: int,
    venue_id: int,
    payload: UpdateVenueRequest,
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_planner_access(db, ctx, wedding_id, allow_employee=False)
    v = db.get(WeddingVenue, venue_id)
    if v is None or v.wedding_id != wedding.id:
        raise HTTPException(status_code=404, detail="Venue not found in this wedding.")
    for field in ("name", "address", "map_url", "venue_type", "contact_name", "contact_phone", "accessibility_info", "notes"):
        val = getattr(payload, field)
        if val is not None:
            setattr(v, field, val.strip())
    if payload.capacity is not None:
        v.capacity = payload.capacity
    if payload.facilities is not None:
        v.facilities_json = json.dumps([f.strip() for f in payload.facilities if f.strip()])
    db.commit()
    db.refresh(v)
    return {"venue": _serialize_venue(v)}


@router.delete("/weddings/{wedding_id}/venues/{venue_id}")
def delete_venue(
    wedding_id: int,
    venue_id: int,
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_planner_access(db, ctx, wedding_id, allow_employee=False)
    v = db.get(WeddingVenue, venue_id)
    if v is None or v.wedding_id != wedding.id:
        raise HTTPException(status_code=404, detail="Venue not found in this wedding.")
    db.delete(v)
    db.commit()
    return {"deleted": True, "venue_id": venue_id}


@router.post("/weddings/{wedding_id}/functions", status_code=201)
def create_ops_function(
    wedding_id: int,
    payload: CreateOpsFunctionRequest,
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_planner_access(db, ctx, wedding_id, allow_employee=False)
    if payload.start_time >= payload.end_time:
        raise HTTPException(status_code=400, detail="Function start_time must be before end_time.")
    if payload.event_date < wedding.start_date or payload.event_date > wedding.end_date:
        raise HTTPException(
            status_code=400,
            detail=f"Function date {payload.event_date} falls outside wedding window ({wedding.start_date} to {wedding.end_date}).",
        )

    warnings: list[str] = []
    venue_name = (payload.venue or "").strip()
    location_addr = payload.location_address.strip()

    if payload.venue_id is not None:
        venue = db.get(WeddingVenue, payload.venue_id)
        if venue is None or venue.wedding_id != wedding.id:
            raise HTTPException(status_code=404, detail="Venue does not belong to this wedding.")
        venue_name = venue_name or venue.name
        location_addr = location_addr or venue.address
        if payload.expected_attendance > venue.capacity:
            warnings.append(
                f"Capacity warning: expected attendance ({payload.expected_attendance}) exceeds {venue.name} capacity ({venue.capacity})."
            )

    if not venue_name:
        venue_name = wedding.venue

    # Detect overlapping schedule on the same wedding date / venue without silently altering existing events
    same_day = db.scalars(
        select(WeddingFunction).where(
            WeddingFunction.wedding_id == wedding.id,
            WeddingFunction.event_date == payload.event_date,
        )
    ).all()
    for other in same_day:
        if _times_overlap(payload.start_time, payload.end_time, other.start_time, other.end_time):
            warnings.append(
                f"Schedule overlap with '{other.name}' ({other.start_time}–{other.end_time} at {other.venue})."
            )

    fn = WeddingFunction(
        wedding_id=wedding.id,
        venue_id=payload.venue_id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        event_date=payload.event_date.strip(),
        start_time=payload.start_time.strip(),
        end_time=payload.end_time.strip(),
        venue=venue_name,
        location_address=location_addr,
        expected_attendance=payload.expected_attendance,
        instructions=payload.instructions.strip(),
        notes=payload.notes.strip(),
    )
    db.add(fn)
    db.commit()
    db.refresh(fn)
    return {
        "function": {
            "id": fn.id,
            "wedding_id": fn.wedding_id,
            "venue_id": fn.venue_id,
            "name": fn.name,
            "description": fn.description,
            "event_date": fn.event_date,
            "start_time": fn.start_time,
            "end_time": fn.end_time,
            "venue": fn.venue,
            "location_address": fn.location_address,
            "expected_attendance": fn.expected_attendance,
            "status": fn.status,
            "instructions": fn.instructions,
            "notes": fn.notes,
        },
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# E4 & E5 — FAMILY GROUPS, PAGINATED GUESTS, CSV IMPORT & FUNCTION-WISE RSVP
# ---------------------------------------------------------------------------


@router.get("/weddings/{wedding_id}/families")
def list_families(
    wedding_id: int,
    ctx: AuthContext = Depends(require_roles("admin", "organisation", "employee", "bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=True, allow_couple=True)
    families = db.scalars(
        select(FamilyGroup).where(FamilyGroup.wedding_id == wedding.id).order_by(FamilyGroup.code.asc())
    ).all()
    guests = db.scalars(
        select(GuestProfile).where(GuestProfile.wedding_id == wedding.id, GuestProfile.is_active.is_(True))
    ).all()
    counts: dict[str, int] = {}
    for g in guests:
        key = g.family_id or ""
        if key:
            counts[key] = counts.get(key, 0) + 1

    return {
        "families": [
            {
                "id": f.id,
                "code": f.code,
                "family_name": f.family_name,
                "representative_name": f.representative_name,
                "representative_phone": f.representative_phone,
                "relationship_notes": f.relationship_notes,
                "seating_preference_note": f.seating_preference_note,
                "member_count": counts.get(f.code, 0),
            }
            for f in families
        ]
    }


@router.post("/weddings/{wedding_id}/families", status_code=201)
def create_family_group(
    wedding_id: int,
    payload: CreateFamilyGroupRequest,
    ctx: AuthContext = Depends(require_roles("admin", "organisation", "bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=False, allow_couple=True)
    code = payload.code.strip().upper()
    existing = db.scalar(
        select(FamilyGroup).where(FamilyGroup.wedding_id == wedding.id, FamilyGroup.code == code)
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail=f"Family code '{code}' already exists in this wedding.")

    fg = FamilyGroup(
        wedding_id=wedding.id,
        code=code,
        family_name=payload.family_name.strip(),
        representative_name=payload.representative_name.strip(),
        representative_phone=normalize_phone(payload.representative_phone) or "",
        relationship_notes=payload.relationship_notes.strip(),
        seating_preference_note=payload.seating_preference_note.strip(),
    )
    db.add(fg)
    db.commit()
    db.refresh(fg)
    return {
        "family": {
            "id": fg.id,
            "code": fg.code,
            "family_name": fg.family_name,
            "representative_name": fg.representative_name,
            "seating_preference_note": fg.seating_preference_note,
        }
    }


@router.get("/weddings/{wedding_id}/guests")
def list_paginated_guests(
    wedding_id: int,
    search: str | None = Query(default=None),
    family_id: str | None = Query(default=None),
    rsvp_status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    ctx: AuthContext = Depends(require_roles("admin", "organisation", "employee", "bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=True, allow_couple=True)
    stmt = (
        select(GuestProfile)
        .where(GuestProfile.wedding_id == wedding.id, GuestProfile.is_active.is_(True))
        .order_by(GuestProfile.solver_guest_id.asc())
    )
    if family_id:
        stmt = stmt.where(GuestProfile.family_id == family_id.strip())
    if rsvp_status:
        stmt = stmt.where(GuestProfile.rsvp_status == rsvp_status.lower())

    rows = list(db.scalars(stmt).all())
    if search:
        q = search.strip().lower()
        rows = [
            g
            for g in rows
            if q in g.full_name.lower()
            or (g.family_id and q in g.family_id.lower())
            or (g.phone and q in g.phone.lower())
        ]

    total = len(rows)
    start = (page - 1) * page_size
    sliced = rows[start : start + page_size]
    assignments = _safe_json(wedding.assignments_json, {})
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "guests": [
            {
                "id": g.id,
                "solver_guest_id": g.solver_guest_id,
                "full_name": g.full_name,
                "phone": g.phone,
                "email": g.email,
                "family_id": g.family_id,
                "relationship_category": g.relationship_category,
                "rsvp_status": g.rsvp_status,
                "accompanying_count": g.accompanying_count,
                "dietary_preference": g.dietary_preference,
                "accessibility_needs": g.accessibility_needs,
                "assigned_table_id": assignments.get(str(g.solver_guest_id)),
            }
            for g in sliced
        ],
    }


@router.post("/weddings/{wedding_id}/guests/import-csv")
def import_guests_csv(
    wedding_id: int,
    payload: GuestCsvImportRequest,
    ctx: AuthContext = Depends(require_roles("admin", "organisation", "bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Validate and optionally commit bulk CSV guest imports safely (supports 400+ guests cleanly)."""
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=False, allow_couple=True)
    reader = csv.DictReader(io.StringIO(payload.csv_text.strip()))
    if not reader.fieldnames or "full_name" not in {f.strip().lower() for f in reader.fieldnames if f}:
        raise HTTPException(
            status_code=400,
            detail="CSV must include a 'full_name' header column (optional: solver_guest_id, phone, email, family_id, relationship_category, dietary_preference, accessibility_needs, rsvp_status).",
        )

    existing_gids = set(
        db.scalars(select(GuestProfile.solver_guest_id).where(GuestProfile.wedding_id == wedding.id)).all()
    )
    next_gid = max(existing_gids, default=0) + 1

    preview_rows: list[dict[str, Any]] = []
    errors: list[str] = []
    seen_in_csv: set[int] = set()

    for idx, raw_row in enumerate(reader, start=2):
        row = {str(k).strip().lower(): (v or "").strip() for k, v in raw_row.items() if k}
        name = row.get("full_name", "")
        if not name:
            errors.append(f"Row {idx}: missing full_name.")
            continue
        raw_gid = row.get("solver_guest_id", "")
        if raw_gid:
            try:
                gid = int(raw_gid)
            except ValueError:
                errors.append(f"Row {idx}: invalid solver_guest_id '{raw_gid}'.")
                continue
        else:
            while next_gid in existing_gids or next_gid in seen_in_csv:
                next_gid += 1
            gid = next_gid

        if gid in existing_gids or gid in seen_in_csv:
            errors.append(f"Row {idx}: duplicate solver_guest_id {gid}.")
            continue
        seen_in_csv.add(gid)

        rsvp = row.get("rsvp_status", "pending").lower()
        if rsvp not in {"invited", "pending", "accepted", "declined", "maybe"}:
            rsvp = "pending"

        preview_rows.append(
            {
                "solver_guest_id": gid,
                "full_name": name,
                "phone": normalize_phone(row.get("phone") or None),
                "email": normalize_email(row.get("email") or None),
                "family_id": row.get("family_id") or None,
                "relationship_category": row.get("relationship_category") or "family",
                "rsvp_status": rsvp,
                "accompanying_count": int(row.get("accompanying_count") or 0),
                "dietary_preference": row.get("dietary_preference") or "",
                "accessibility_needs": row.get("accessibility_needs") or "",
            }
        )

    if payload.preview:
        return {
            "preview": True,
            "valid_count": len(preview_rows),
            "errors": errors,
            "sample_rows": preview_rows[:25],
        }

    if errors:
        raise HTTPException(status_code=400, detail=f"CSV validation failed: {errors[0]}")

    db.add_all(
        [
            GuestProfile(
                wedding_id=wedding.id,
                solver_guest_id=r["solver_guest_id"],
                full_name=r["full_name"],
                phone=r["phone"],
                email=r["email"],
                family_id=r["family_id"],
                relationship_category=r["relationship_category"],
                rsvp_status=r["rsvp_status"],
                accompanying_count=r["accompanying_count"],
                dietary_preference=r["dietary_preference"],
                accessibility_needs=r["accessibility_needs"],
            )
            for r in preview_rows
        ]
    )
    db.commit()
    return {"preview": False, "imported_count": len(preview_rows)}


@router.patch("/weddings/{wedding_id}/guests/{guest_id}")
def update_guest_profile(
    wedding_id: int,
    guest_id: int,
    payload: UpdateGuestDetailRequest,
    ctx: AuthContext = Depends(require_roles("admin", "organisation", "bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=False, allow_couple=True)
    gp = db.get(GuestProfile, guest_id)
    if gp is None or gp.wedding_id != wedding.id:
        raise HTTPException(status_code=404, detail="Guest not found in this wedding.")
    for field in (
        "full_name",
        "family_id",
        "relationship_category",
        "rsvp_status",
        "dietary_preference",
        "accessibility_needs",
        "notes",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(gp, field, val.strip())
    if payload.phone is not None:
        gp.phone = normalize_phone(payload.phone)
    if payload.email is not None:
        gp.email = normalize_email(payload.email)
    if payload.family_group_id is not None:
        gp.family_group_id = payload.family_group_id
    if payload.accompanying_count is not None:
        gp.accompanying_count = payload.accompanying_count
    if payload.is_active is not None:
        gp.is_active = payload.is_active
    db.commit()
    db.refresh(gp)
    return {
        "guest": {
            "id": gp.id,
            "solver_guest_id": gp.solver_guest_id,
            "full_name": gp.full_name,
            "rsvp_status": gp.rsvp_status,
            "family_id": gp.family_id,
            "is_active": gp.is_active,
        }
    }


@router.post("/weddings/{wedding_id}/functions/{function_id}/invitations", status_code=201)
def invite_guests_to_function(
    wedding_id: int,
    function_id: int,
    payload: AssignFunctionGuestsRequest,
    ctx: AuthContext = Depends(require_roles("admin", "organisation", "bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Associate specific guests with specific functions (not every guest attends every ceremony)."""
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=False, allow_couple=True)
    fn = db.get(WeddingFunction, function_id)
    if fn is None or fn.wedding_id != wedding.id:
        raise HTTPException(status_code=404, detail="Function does not belong to this wedding.")

    valid_guests = {
        g.id
        for g in db.scalars(
            select(GuestProfile).where(
                GuestProfile.wedding_id == wedding.id,
                GuestProfile.id.in_(payload.guest_profile_ids),
            )
        ).all()
    }
    if len(valid_guests) != len(set(payload.guest_profile_ids)):
        raise HTTPException(status_code=400, detail="One or more guest_profile_ids do not belong to this wedding.")

    existing = set(
        db.scalars(
            select(FunctionGuestInvitation.guest_profile_id).where(
                FunctionGuestInvitation.function_id == fn.id
            )
        ).all()
    )
    added = 0
    for gid in set(payload.guest_profile_ids):
        if gid not in existing:
            db.add(
                FunctionGuestInvitation(
                    wedding_id=wedding.id,
                    function_id=fn.id,
                    guest_profile_id=gid,
                    rsvp_status="invited",
                    invited_by_user_id=ctx.user.id,
                )
            )
            added += 1
    db.commit()
    return {"function_id": fn.id, "added_count": added, "total_invited": len(existing) + added}


@router.get("/weddings/{wedding_id}/functions/{function_id}/invitations")
def list_function_invitations(
    wedding_id: int,
    function_id: int,
    ctx: AuthContext = Depends(require_roles("admin", "organisation", "employee", "bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=True, allow_couple=True)
    fn = db.get(WeddingFunction, function_id)
    if fn is None or fn.wedding_id != wedding.id:
        raise HTTPException(status_code=404, detail="Function does not belong to this wedding.")
    rows = db.scalars(
        select(FunctionGuestInvitation).where(FunctionGuestInvitation.function_id == fn.id)
    ).all()
    gids = [r.guest_profile_id for r in rows]
    gmap = (
        {g.id: g for g in db.scalars(select(GuestProfile).where(GuestProfile.id.in_(gids))).all()}
        if gids
        else {}
    )
    return {
        "function_id": fn.id,
        "invitations": [
            {
                "id": r.id,
                "guest_profile_id": r.guest_profile_id,
                "full_name": gmap[r.guest_profile_id].full_name if r.guest_profile_id in gmap else "",
                "family_id": gmap[r.guest_profile_id].family_id if r.guest_profile_id in gmap else None,
                "rsvp_status": r.rsvp_status,
                "accompanying_count": r.accompanying_count,
                "dietary_note": r.dietary_note,
            }
            for r in rows
        ],
    }


@router.get("/guest/weddings/{wedding_id}/function-rsvps")
def guest_list_own_function_rsvps(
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
            WeddingMembership.is_active.is_(True),
        )
    )
    assert membership is not None
    gp = (
        db.scalar(
            select(GuestProfile).where(
                GuestProfile.wedding_id == wedding.id,
                GuestProfile.solver_guest_id == membership.solver_guest_id,
            )
        )
        if membership.solver_guest_id is not None
        else None
    )
    if gp is None:
        return {"function_rsvps": []}

    rows = db.scalars(
        select(FunctionGuestInvitation).where(
            FunctionGuestInvitation.wedding_id == wedding.id,
            FunctionGuestInvitation.guest_profile_id == gp.id,
        )
    ).all()
    fn_ids = [r.function_id for r in rows]
    fmap = (
        {f.id: f for f in db.scalars(select(WeddingFunction).where(WeddingFunction.id.in_(fn_ids))).all()}
        if fn_ids
        else {}
    )
    return {
        "function_rsvps": [
            {
                "function_id": r.function_id,
                "function_name": fmap[r.function_id].name if r.function_id in fmap else "",
                "event_date": fmap[r.function_id].event_date if r.function_id in fmap else "",
                "venue": fmap[r.function_id].venue if r.function_id in fmap else "",
                "rsvp_status": r.rsvp_status,
                "accompanying_count": r.accompanying_count,
                "dietary_note": r.dietary_note,
            }
            for r in rows
        ]
    }


@router.patch("/guest/functions/{function_id}/rsvp")
def guest_update_function_rsvp(
    function_id: int,
    payload: GuestFunctionRSVPRequest,
    ctx: AuthContext = Depends(require_roles("guest")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    fn = db.get(WeddingFunction, function_id)
    if fn is None:
        raise HTTPException(status_code=404, detail="Function not found.")
    wedding = assert_wedding_access(
        db, ctx, fn.wedding_id, allow_employee=False, allow_couple=False, allow_guest=True
    )
    membership = db.scalar(
        select(WeddingMembership).where(
            WeddingMembership.wedding_id == wedding.id,
            WeddingMembership.user_id == ctx.user.id,
            WeddingMembership.member_role == "guest",
            WeddingMembership.is_active.is_(True),
        )
    )
    gp = (
        db.scalar(
            select(GuestProfile).where(
                GuestProfile.wedding_id == wedding.id,
                GuestProfile.solver_guest_id == membership.solver_guest_id,
            )
        )
        if membership and membership.solver_guest_id is not None
        else None
    )
    if gp is None:
        raise HTTPException(status_code=403, detail="No guest profile linked to this wedding.")

    fgi = db.scalar(
        select(FunctionGuestInvitation).where(
            FunctionGuestInvitation.function_id == fn.id,
            FunctionGuestInvitation.guest_profile_id == gp.id,
        )
    )
    if fgi is None:
        raise HTTPException(status_code=403, detail="You are not invited to this specific function.")

    fgi.rsvp_status = payload.rsvp_status
    fgi.accompanying_count = payload.accompanying_count
    fgi.dietary_note = payload.dietary_note.strip()
    db.commit()
    return {
        "function_id": fn.id,
        "rsvp_status": fgi.rsvp_status,
        "accompanying_count": fgi.accompanying_count,
    }


# ---------------------------------------------------------------------------
# E6 — EXTENDED TASK LIFECYCLE & AUDIT TRAIL
# ---------------------------------------------------------------------------


@router.patch("/tasks/{task_id}")
def update_ops_task(
    task_id: int,
    payload: UpdateOpsTaskRequest,
    request: Request,
    ctx: AuthContext = Depends(require_approved_organisation),
    _role: AuthContext = Depends(require_roles("admin", "organisation", "employee")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    task = db.get(WeddingTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    assert_org_ownership(ctx, task.organisation_id)

    if ctx.role_code == "employee" and task.assigned_to_user_id != ctx.user.id:
        raise HTTPException(status_code=403, detail="Employees can only update tasks assigned to them.")

    if payload.assigned_to_user_id is not None:
        if ctx.role_code not in {"admin", "organisation"}:
            raise HTTPException(status_code=403, detail="Only Organisation or Admin can reassign tasks.")
        task.assigned_to_user_id = payload.assigned_to_user_id

    for field in ("priority", "start_date", "due_date", "progress_notes", "blocker_note"):
        val = getattr(payload, field)
        if val is not None:
            setattr(task, field, val.strip())

    if payload.status is not None:
        task.status = payload.status
        task.completed_at = utc_now() if payload.status == "completed" else None

    record_audit(
        db,
        event_type="task.updated",
        actor_user=ctx.user,
        organisation_id=task.organisation_id,
        wedding_id=task.wedding_id,
        target_type="wedding_task",
        target_id=task.id,
        ip_address=_ip(request),
        metadata={"status": task.status, "blocker": bool(task.blocker_note)},
    )
    if ctx.role_code == "employee":
        notify_users(
            db,
            user_ids=get_org_owner_user_ids(db, task.organisation_id),
            title=f"Task update: {task.title}",
            message=f"{ctx.user.full_name} set '{task.title}' to '{task.status}'.",
            category="task",
            organisation_id=task.organisation_id,
            wedding_id=task.wedding_id,
        )
    db.commit()
    db.refresh(task)
    return {
        "task": {
            "id": task.id,
            "status": task.status,
            "priority": task.priority,
            "progress_notes": task.progress_notes,
            "blocker_note": task.blocker_note,
            "due_date": task.due_date,
        }
    }


# ---------------------------------------------------------------------------
# E7 & E8 — VENDORS, QUOTATIONS & BUDGET / EXPENSE TRACKING (STRICTLY NO EMPLOYEE/GUEST FINANCIAL ACCESS)
# ---------------------------------------------------------------------------


@router.get("/weddings/{wedding_id}/vendors")
def list_vendors(
    wedding_id: int,
    ctx: AuthContext = Depends(require_roles("admin", "organisation", "employee", "bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=True, allow_couple=True)
    include_financials = ctx.role_code in {"admin", "organisation", "bride", "groom"}
    vendors = db.scalars(
        select(WeddingVendor).where(WeddingVendor.wedding_id == wedding.id).order_by(WeddingVendor.id.desc())
    ).all()
    return {"vendors": [_serialize_vendor(v, include_financials=include_financials) for v in vendors]}


@router.post("/weddings/{wedding_id}/vendors", status_code=201)
def create_vendor(
    wedding_id: int,
    payload: CreateVendorRequest,
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_planner_access(db, ctx, wedding_id, allow_employee=False)
    v = WeddingVendor(
        organisation_id=wedding.organisation_id,
        wedding_id=wedding.id,
        name=payload.name.strip(),
        category=payload.category.strip().lower(),
        contact_person=payload.contact_person.strip(),
        phone=payload.phone.strip(),
        email=payload.email.strip(),
        address=payload.address.strip(),
        services_provided=payload.services_provided.strip(),
        assigned_function_ids_json=json.dumps(payload.assigned_function_ids),
        contract_ref=payload.contract_ref.strip(),
        booking_status=payload.booking_status,
        payment_status=payload.payment_status,
        agreed_amount_inr=payload.agreed_amount_inr,
        advance_amount_inr=payload.advance_amount_inr,
        payment_due_date=payload.payment_due_date.strip(),
        notes=payload.notes.strip(),
    )
    db.add(v)
    db.commit()
    db.refresh(v)
    return {"vendor": _serialize_vendor(v, include_financials=True)}


@router.patch("/weddings/{wedding_id}/vendors/{vendor_id}")
def update_vendor(
    wedding_id: int,
    vendor_id: int,
    payload: UpdateVendorRequest,
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_planner_access(db, ctx, wedding_id, allow_employee=False)
    v = db.get(WeddingVendor, vendor_id)
    if v is None or v.wedding_id != wedding.id:
        raise HTTPException(status_code=404, detail="Vendor not found in this wedding.")
    for field in ("booking_status", "payment_status", "agreed_amount_inr", "advance_amount_inr", "payment_due_date", "contract_ref", "notes"):
        val = getattr(payload, field)
        if val is not None:
            setattr(v, field, val.strip() if isinstance(val, str) else val)
    db.commit()
    db.refresh(v)
    return {"vendor": _serialize_vendor(v, include_financials=True)}


@router.get("/weddings/{wedding_id}/budget")
def get_wedding_budget(
    wedding_id: int,
    ctx: AuthContext = Depends(require_roles("admin", "organisation", "bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Strictly restricted to Admin, Organisation, and Bride/Groom (never Employees or Guests)."""
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=False, allow_couple=True)
    budget = db.scalar(select(WeddingBudget).where(WeddingBudget.wedding_id == wedding.id))
    items = db.scalars(
        select(BudgetItem).where(BudgetItem.wedding_id == wedding.id).order_by(BudgetItem.id.asc())
    ).all()

    total_planned = budget.total_planned_budget_inr if budget else 0
    sum_estimated = sum(i.estimated_amount_inr for i in items)
    sum_actual = sum(i.actual_amount_inr for i in items)
    sum_advance = sum(i.advance_paid_inr for i in items)
    by_category: dict[str, dict[str, int]] = {}
    for i in items:
        cat = by_category.setdefault(i.category, {"planned": 0, "estimated": 0, "actual": 0, "paid": 0})
        cat["planned"] += i.planned_amount_inr
        cat["estimated"] += i.estimated_amount_inr
        cat["actual"] += i.actual_amount_inr
        cat["paid"] += i.advance_paid_inr

    return {
        "budget": {
            "total_planned_budget_inr": total_planned,
            "currency": budget.currency if budget else "INR",
            "notes": budget.notes if budget else "",
            "total_estimated_inr": sum_estimated,
            "total_actual_inr": sum_actual,
            "total_paid_inr": sum_advance,
            "outstanding_inr": max(0, sum_actual - sum_advance),
            "remaining_budget_inr": total_planned - sum_actual,
            "over_budget": total_planned > 0 and sum_actual > total_planned,
        },
        "by_category": by_category,
        "items": [
            {
                "id": i.id,
                "vendor_id": i.vendor_id,
                "category": i.category,
                "title": i.title,
                "planned_amount_inr": i.planned_amount_inr,
                "estimated_amount_inr": i.estimated_amount_inr,
                "actual_amount_inr": i.actual_amount_inr,
                "advance_paid_inr": i.advance_paid_inr,
                "remaining_inr": max(0, i.actual_amount_inr - i.advance_paid_inr),
                "payment_date": i.payment_date,
                "payment_status": i.payment_status,
                "notes": i.notes,
            }
            for i in items
        ],
    }


@router.put("/weddings/{wedding_id}/budget")
def upsert_wedding_budget(
    wedding_id: int,
    payload: UpsertBudgetRequest,
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_planner_access(db, ctx, wedding_id, allow_employee=False)
    budget = db.scalar(select(WeddingBudget).where(WeddingBudget.wedding_id == wedding.id))
    if budget is None:
        budget = WeddingBudget(
            organisation_id=wedding.organisation_id,
            wedding_id=wedding.id,
            total_planned_budget_inr=payload.total_planned_budget_inr,
            currency=payload.currency.strip().upper(),
            notes=payload.notes.strip(),
        )
        db.add(budget)
    else:
        budget.total_planned_budget_inr = payload.total_planned_budget_inr
        budget.currency = payload.currency.strip().upper()
        budget.notes = payload.notes.strip()
    db.commit()
    return get_wedding_budget(wedding_id=wedding.id, ctx=ctx, db=db)


@router.post("/weddings/{wedding_id}/budget/items", status_code=201)
def add_budget_item(
    wedding_id: int,
    payload: CreateBudgetItemRequest,
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_planner_access(db, ctx, wedding_id, allow_employee=False)
    if payload.vendor_id is not None:
        v = db.get(WeddingVendor, payload.vendor_id)
        if v is None or v.wedding_id != wedding.id:
            raise HTTPException(status_code=404, detail="Vendor not found in this wedding.")
    item = BudgetItem(
        organisation_id=wedding.organisation_id,
        wedding_id=wedding.id,
        vendor_id=payload.vendor_id,
        category=payload.category.strip().lower(),
        title=payload.title.strip(),
        planned_amount_inr=payload.planned_amount_inr,
        estimated_amount_inr=payload.estimated_amount_inr,
        actual_amount_inr=payload.actual_amount_inr,
        advance_paid_inr=payload.advance_paid_inr,
        payment_date=payload.payment_date.strip(),
        payment_status=payload.payment_status,
        notes=payload.notes.strip(),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"item_id": item.id, "title": item.title, "actual_amount_inr": item.actual_amount_inr}


@router.patch("/weddings/{wedding_id}/budget/items/{item_id}")
def update_budget_item(
    wedding_id: int,
    item_id: int,
    payload: UpdateBudgetItemRequest,
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_planner_access(db, ctx, wedding_id, allow_employee=False)
    item = db.get(BudgetItem, item_id)
    if item is None or item.wedding_id != wedding.id:
        raise HTTPException(status_code=404, detail="Budget item not found in this wedding.")
    for field in ("planned_amount_inr", "estimated_amount_inr", "actual_amount_inr", "advance_paid_inr", "payment_date", "payment_status", "notes"):
        val = getattr(payload, field)
        if val is not None:
            setattr(item, field, val.strip() if isinstance(val, str) else val)
    db.commit()
    return {"item_id": item.id, "actual_amount_inr": item.actual_amount_inr, "payment_status": item.payment_status}


# ---------------------------------------------------------------------------
# E9 & E10 — UNIFIED WEDDING CALENDAR (WITH CONFLICTS) & REAL PROGRESS ANALYTICS
# ---------------------------------------------------------------------------


@router.get("/weddings/{wedding_id}/calendar")
def wedding_calendar_with_conflicts(
    wedding_id: int,
    ctx: AuthContext = Depends(require_roles("admin", "organisation", "employee", "bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=True, allow_couple=True)
    functions = db.scalars(
        select(WeddingFunction)
        .where(WeddingFunction.wedding_id == wedding.id)
        .order_by(WeddingFunction.event_date.asc(), WeddingFunction.start_time.asc())
    ).all()
    tasks = db.scalars(select(WeddingTask).where(WeddingTask.wedding_id == wedding.id)).all()
    vendors = db.scalars(select(WeddingVendor).where(WeddingVendor.wedding_id == wedding.id)).all()

    conflicts: list[dict[str, Any]] = []
    for idx, f1 in enumerate(functions):
        for f2 in functions[idx + 1 :]:
            if f1.event_date == f2.event_date and _times_overlap(f1.start_time, f1.end_time, f2.start_time, f2.end_time):
                conflicts.append(
                    {
                        "type": "function_overlap",
                        "date": f1.event_date,
                        "message": f"'{f1.name}' ({f1.start_time}–{f1.end_time}) overlaps with '{f2.name}' ({f2.start_time}–{f2.end_time}).",
                    }
                )

    return {
        "wedding_window": {"start_date": wedding.start_date, "end_date": wedding.end_date},
        "functions": [
            {
                "id": f.id,
                "name": f.name,
                "event_date": f.event_date,
                "start_time": f.start_time,
                "end_time": f.end_time,
                "venue": f.venue,
                "status": f.status,
                "expected_attendance": f.expected_attendance,
            }
            for f in functions
        ],
        "task_deadlines": [
            {"id": t.id, "title": t.title, "due_date": t.due_date, "status": t.status, "priority": t.priority}
            for t in tasks
            if t.due_date
        ],
        "vendor_milestones": [
            {"id": v.id, "name": v.name, "category": v.category, "due_date": v.payment_due_date, "booking_status": v.booking_status}
            for v in vendors
            if v.payment_due_date
        ],
        "conflicts": conflicts,
    }


@router.get("/weddings/{wedding_id}/progress")
def wedding_operational_progress(
    wedding_id: int,
    ctx: AuthContext = Depends(require_roles("admin", "organisation", "employee", "bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Compute real operational readiness metrics strictly from underlying database rows (no fake stats)."""
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=True, allow_couple=True)
    functions = db.scalars(select(WeddingFunction).where(WeddingFunction.wedding_id == wedding.id)).all()
    guests = db.scalars(select(GuestProfile).where(GuestProfile.wedding_id == wedding.id, GuestProfile.is_active.is_(True))).all()
    tasks = db.scalars(select(WeddingTask).where(WeddingTask.wedding_id == wedding.id)).all()
    vendors = db.scalars(select(WeddingVendor).where(WeddingVendor.wedding_id == wedding.id)).all()
    assignments_map = _safe_json(wedding.assignments_json, {})
    today_iso = date.today().isoformat()

    overdue_tasks = [
        t for t in tasks if t.due_date and t.due_date < today_iso and t.status not in {"completed", "cancelled"}
    ]
    data: dict[str, Any] = {
        "wedding_id": wedding.id,
        "status": wedding.status,
        "functions": {
            "total": len(functions),
            "completed": sum(1 for f in functions if f.status == "completed"),
            "upcoming": sum(1 for f in functions if f.status in {"scheduled", "in_progress"}),
        },
        "guests": {
            "total": len(guests),
            "accepted": sum(1 for g in guests if g.rsvp_status in {"accepted", "confirmed"}),
            "pending": sum(1 for g in guests if g.rsvp_status in {"pending", "invited"}),
            "declined": sum(1 for g in guests if g.rsvp_status == "declined"),
            "maybe": sum(1 for g in guests if g.rsvp_status == "maybe"),
        },
        "tasks": {
            "total": len(tasks),
            "completed": sum(1 for t in tasks if t.status == "completed"),
            "pending": sum(1 for t in tasks if t.status not in {"completed", "cancelled"}),
            "blocked": sum(1 for t in tasks if t.status == "blocked"),
            "overdue": len(overdue_tasks),
        },
        "vendors": {
            "total": len(vendors),
            "booked": sum(1 for v in vendors if v.booking_status in {"booked", "completed"}),
        },
        "seating": {
            "total_guests": len(guests),
            "seated_guests": len(assignments_map),
            "coverage_pct": round((len(assignments_map) / len(guests)) * 100) if guests else 0,
        },
    }
    if ctx.role_code in {"admin", "organisation", "bride", "groom"}:
        budget = db.scalar(select(WeddingBudget).where(WeddingBudget.wedding_id == wedding.id))
        items = db.scalars(select(BudgetItem).where(BudgetItem.wedding_id == wedding.id)).all()
        planned = budget.total_planned_budget_inr if budget else 0
        actual = sum(i.actual_amount_inr for i in items)
        data["budget"] = {
            "total_planned_inr": planned,
            "total_actual_inr": actual,
            "utilization_pct": round((actual / planned) * 100) if planned > 0 else 0,
        }
    return data


# ---------------------------------------------------------------------------
# E11 — FUNCTION-SCOPED SEATING SOLVER ADAPTER (DOES NOT TOUCH SOLVER FILES)
# ---------------------------------------------------------------------------


@router.post("/weddings/{wedding_id}/seating/solve")
def ops_solve_seating(
    wedding_id: int,
    payload: FunctionSeatingSolveRequest,
    request: Request,
    ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run existing CP-SAT/Greedy solver on either the wedding roster or guests invited to a specific function."""
    wedding = assert_wedding_planner_access(db, ctx, wedding_id, allow_employee=True)
    strategy = SOLVER_STRATEGIES.get(payload.solver)
    if strategy is None:
        raise HTTPException(status_code=400, detail="Invalid solver.")

    if payload.function_id is not None:
        fn = db.get(WeddingFunction, payload.function_id)
        if fn is None or fn.wedding_id != wedding.id:
            raise HTTPException(status_code=404, detail="Function not found in this wedding.")
        invited_ids = list(
            db.scalars(
                select(FunctionGuestInvitation.guest_profile_id).where(
                    FunctionGuestInvitation.function_id == fn.id,
                    FunctionGuestInvitation.rsvp_status != "declined",
                )
            ).all()
        )
        profiles = (
            list(
                db.scalars(
                    select(GuestProfile)
                    .where(GuestProfile.id.in_(invited_ids), GuestProfile.is_active.is_(True))
                    .order_by(GuestProfile.solver_guest_id.asc())
                ).all()
            )
            if invited_ids
            else []
        )
        context_name = f"{wedding.title} — {fn.name}"
    else:
        profiles = list(
            db.scalars(
                select(GuestProfile)
                .where(
                    GuestProfile.wedding_id == wedding.id,
                    GuestProfile.is_active.is_(True),
                    GuestProfile.rsvp_status != "declined",
                )
                .order_by(GuestProfile.solver_guest_id.asc())
            ).all()
        )
        context_name = wedding.title

    if not profiles:
        raise HTTPException(status_code=400, detail="No active/invited guests available to seat in this scope.")

    prefs = db.scalars(select(SeatingPreference).where(SeatingPreference.wedding_id == wedding.id)).all()
    pref_by_gp = {p.guest_profile_id: p for p in prefs if p.guest_profile_id}
    guests = [
        Guest(
            id=gp.solver_guest_id,
            name=gp.full_name,
            family_id=gp.family_id,
            elderly=(bool(pref_by_gp[gp.id].elderly_comfort) if gp.id in pref_by_gp else False),
            wheelchair=(
                bool(pref_by_gp[gp.id].wheelchair_accessible)
                if gp.id in pref_by_gp
                else ("wheelchair" in gp.accessibility_needs.lower())
            ),
        )
        for gp in profiles
    ]
    num_tables = max(2, (len(guests) + 7) // 8)
    tables = [
        Table(
            id=i + 1,
            name=f"Table {i + 1}",
            capacity=8,
            accessible=(i < max(1, num_tables // 4)),
            near_heater=(i < max(2, num_tables // 2)),
            draught_free=(i < max(2, num_tables // 2)),
            wheelchair_spots=2 if i == 0 else None,
        )
        for i in range(num_tables)
    ]
    problem = SeatingProblem(name=context_name, guests=guests, tables=tables)
    result = strategy.solve(problem, time_limit_seconds=payload.time_limit_seconds)
    assignments = {str(gid): tid for gid, tid in result.assignments.items()}
    summary = {
        "context": context_name,
        "function_id": payload.function_id,
        "solver": result.solver_name,
        "feasible": result.feasible,
        "status": result.status,
        "total_penalty": result.breakdown.total_penalty if result.breakdown else 0,
        "solve_time_ms": round(result.solve_time_ms, 3),
        "guest_count": len(guests),
        "table_count": len(tables),
        "solved_at": utc_now().isoformat(),
    }
    if payload.function_id is None:
        wedding.problem_json = json.dumps(problem.to_dict())
        wedding.assignments_json = json.dumps(assignments)
        wedding.last_solver_summary_json = json.dumps(summary)
    record_audit(
        db,
        event_type="seating.ops_solved",
        actor_user=ctx.user,
        organisation_id=wedding.organisation_id,
        wedding_id=wedding.id,
        target_type="wedding",
        target_id=wedding.id,
        ip_address=_ip(request),
        metadata={"function_id": payload.function_id, "solver": result.solver_name, "feasible": result.feasible},
    )
    db.commit()
    return {"summary": summary, "assignments": assignments}


# ---------------------------------------------------------------------------
# E12 — AUTHORISED CSV REPORTS & EXPORTS
# ---------------------------------------------------------------------------


@router.get("/weddings/{wedding_id}/reports/{report_type}")
def export_wedding_csv_report(
    wedding_id: int,
    report_type: str,
    ctx: AuthContext = Depends(require_roles("admin", "organisation", "employee", "bride", "groom")),
    db: Session = Depends(get_db),
) -> Response:
    """Export authorised CSV reports with strict RBAC (guests blocked; employee blocked from budget/vendor financials)."""
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=True, allow_couple=True)
    rt = report_type.strip().lower()
    if rt in {"budget", "vendors"} and ctx.role_code not in {"admin", "organisation", "bride", "groom"}:
        raise HTTPException(status_code=403, detail="Financial and vendor reports are restricted.")

    buf = io.StringIO()
    writer = csv.writer(buf)

    if rt in {"guests", "rsvp"}:
        writer.writerow(["solver_guest_id", "full_name", "family_id", "relationship_category", "rsvp_status", "accompanying_count", "dietary_preference", "accessibility_needs"])
        for g in db.scalars(select(GuestProfile).where(GuestProfile.wedding_id == wedding.id, GuestProfile.is_active.is_(True)).order_by(GuestProfile.solver_guest_id.asc())).all():
            writer.writerow([g.solver_guest_id, g.full_name, g.family_id or "", g.relationship_category, g.rsvp_status, g.accompanying_count, g.dietary_preference, g.accessibility_needs])
    elif rt == "functions":
        writer.writerow(["function_id", "name", "event_date", "start_time", "end_time", "venue", "expected_attendance", "status"])
        for f in db.scalars(select(WeddingFunction).where(WeddingFunction.wedding_id == wedding.id).order_by(WeddingFunction.event_date.asc())).all():
            writer.writerow([f.id, f.name, f.event_date, f.start_time, f.end_time, f.venue, f.expected_attendance, f.status])
    elif rt == "tasks":
        writer.writerow(["task_id", "title", "priority", "status", "due_date", "assigned_to_user_id"])
        for t in db.scalars(select(WeddingTask).where(WeddingTask.wedding_id == wedding.id)).all():
            writer.writerow([t.id, t.title, t.priority, t.status, t.due_date or "", t.assigned_to_user_id or ""])
    elif rt == "vendors":
        writer.writerow(["vendor_id", "name", "category", "booking_status", "payment_status", "agreed_amount_inr", "advance_amount_inr", "payment_due_date"])
        for v in db.scalars(select(WeddingVendor).where(WeddingVendor.wedding_id == wedding.id)).all():
            writer.writerow([v.id, v.name, v.category, v.booking_status, v.payment_status, v.agreed_amount_inr, v.advance_amount_inr, v.payment_due_date])
    elif rt == "budget":
        writer.writerow(["item_id", "category", "title", "planned_amount_inr", "estimated_amount_inr", "actual_amount_inr", "advance_paid_inr", "payment_status", "payment_date"])
        for b in db.scalars(select(BudgetItem).where(BudgetItem.wedding_id == wedding.id)).all():
            writer.writerow([b.id, b.category, b.title, b.planned_amount_inr, b.estimated_amount_inr, b.actual_amount_inr, b.advance_paid_inr, b.payment_status, b.payment_date])
    elif rt == "seating":
        amap = _safe_json(wedding.assignments_json, {})
        writer.writerow(["solver_guest_id", "full_name", "family_id", "assigned_table_id"])
        for g in db.scalars(select(GuestProfile).where(GuestProfile.wedding_id == wedding.id, GuestProfile.is_active.is_(True)).order_by(GuestProfile.solver_guest_id.asc())).all():
            writer.writerow([g.solver_guest_id, g.full_name, g.family_id or "", amap.get(str(g.solver_guest_id), "UNASSIGNED")])
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported report_type '{report_type}'.")

    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="wedding_{wedding.id}_{rt}_report.csv"'},
    )


# ---------------------------------------------------------------------------
# E13 — QR-BASED GUEST CHECK-IN (SIGNED TOKENS, IDEMPOTENT, REAL-TIME)
# ---------------------------------------------------------------------------


@router.post("/weddings/{wedding_id}/guests/{solver_guest_id}/qr-token")
def generate_guest_qr_token(
    wedding_id: int,
    solver_guest_id: int,
    ttl_hours: int | None = Query(default=None, ge=1, le=720),
    ctx: AuthContext = Depends(require_roles("admin", "organisation", "employee")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Issue a signed HMAC-SHA256 QR check-in token for an active wedding guest."""
    wedding = assert_wedding_planner_access(db, ctx, wedding_id, allow_employee=True)
    guest = db.scalar(
        select(GuestProfile).where(
            GuestProfile.wedding_id == wedding.id,
            GuestProfile.solver_guest_id == solver_guest_id,
            GuestProfile.is_active.is_(True),
        )
    )
    if guest is None:
        raise HTTPException(status_code=404, detail=f"Guest {solver_guest_id} not found in wedding {wedding_id}.")
    issued = issue_qr_token(
        wedding_id=wedding.id,
        solver_guest_id=guest.solver_guest_id,
        guest_profile_id=guest.id,
        ttl_hours=ttl_hours,
    )
    return {
        "wedding_id": wedding.id,
        "solver_guest_id": guest.solver_guest_id,
        "guest_name": guest.full_name,
        **issued,
    }


@router.post("/weddings/{wedding_id}/checkin/qr")
def scan_guest_qr_checkin(
    wedding_id: int,
    payload: dict[str, Any],
    ctx: AuthContext = Depends(require_roles("admin", "organisation", "employee")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Idempotent QR check-in with duplicate scan prevention, notifications, and optional reallocation trigger."""
    wedding = assert_wedding_planner_access(db, ctx, wedding_id, allow_employee=True)
    qr_token = str(payload.get("qr_token") or payload.get("token") or "").strip()
    if not qr_token:
        raise HTTPException(status_code=400, detail="qr_token is required.")
    source_gate = str(payload.get("source_gate") or "main_gate").strip()[:64] or "main_gate"
    auto_reallocate = bool(payload.get("auto_reallocate_if_unseated", False))
    try:
        result = check_in_guest_by_token(
            db,
            wedding_id=wedding.id,
            qr_token=qr_token,
            scanner_user_id=ctx.user.id,
            source_gate=source_gate,
            auto_reallocate_if_unseated=auto_reallocate,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return result


@router.get("/weddings/{wedding_id}/checkins")
def list_wedding_checkins(
    wedding_id: int,
    ctx: AuthContext = Depends(require_roles("admin", "organisation", "employee", "bride", "groom")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List recorded QR check-ins for a wedding (tenant-isolated)."""
    wedding = assert_wedding_access(db, ctx, wedding_id, allow_employee=True, allow_couple=True)
    rows = db.scalars(
        select(GuestCheckIn)
        .where(GuestCheckIn.wedding_id == wedding.id)
        .order_by(GuestCheckIn.checked_in_at.desc())
    ).all()
    return {
        "wedding_id": wedding.id,
        "count": len(rows),
        "checkins": [
            {
                "id": r.id,
                "wedding_id": r.wedding_id,
                "solver_guest_id": r.solver_guest_id,
                "guest_profile_id": r.guest_profile_id,
                "checked_in_by_user_id": r.checked_in_by_user_id,
                "source_gate": r.source_gate,
                "assigned_table_id": r.assigned_table_id,
                "checked_in_at": r.checked_in_at.isoformat() if r.checked_in_at else None,
            }
            for r in rows
        ],
    }
