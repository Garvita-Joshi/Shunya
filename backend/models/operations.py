"""Phase E SQLAlchemy 2.x models: Venues, FamilyGroups, FunctionGuestInvitations, Vendors, and Budgets."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.database import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


WEDDING_LIFECYCLE_STATUSES = ("planning", "upcoming", "ongoing", "completed", "cancelled")
VALID_WEDDING_TRANSITIONS: dict[str, set[str]] = {
    "planning": {"planning", "upcoming", "ongoing", "cancelled"},
    "upcoming": {"planning", "upcoming", "ongoing", "cancelled"},
    "ongoing": {"ongoing", "completed", "cancelled"},
    "completed": {"completed"},
    "cancelled": {"cancelled", "planning"},
}
FUNCTION_RSVP_STATUSES = ("invited", "pending", "accepted", "declined", "maybe")


class WeddingVenue(Base):
    """Physical venue/location associated with a wedding and one or more functions."""

    __tablename__ = "wedding_venues"
    __table_args__ = (
        CheckConstraint("capacity >= 1", name="positive_venue_capacity"),
        Index("ix_wedding_venues_wedding", "wedding_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    wedding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("weddings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    address: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    map_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    venue_type: Mapped[str] = mapped_column(String(64), nullable=False, default="Banquet Lawn")
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=200)
    contact_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    contact_phone: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    facilities_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    accessibility_info: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    notes: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)


class FamilyGroup(Base):
    """Household / family grouping for guest coordination and seating preferences (never bypasses individual invite auth)."""

    __tablename__ = "family_groups"
    __table_args__ = (
        UniqueConstraint("wedding_id", "code", name="uq_family_groups_wedding_code"),
        Index("ix_family_groups_wedding", "wedding_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("weddings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(48), nullable=False)
    family_name: Mapped[str] = mapped_column(String(160), nullable=False)
    representative_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    representative_phone: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    relationship_notes: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    seating_preference_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)


class FunctionGuestInvitation(Base):
    """Tracks per-function guest invitations and independent per-function RSVPs."""

    __tablename__ = "function_guest_invitations"
    __table_args__ = (
        CheckConstraint(
            "rsvp_status IN ('invited', 'pending', 'accepted', 'declined', 'maybe')",
            name="valid_function_rsvp_status",
        ),
        UniqueConstraint("function_id", "guest_profile_id", name="uq_fn_guest_inv_fn_guest"),
        Index("ix_fn_guest_inv_wedding_fn", "wedding_id", "function_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("weddings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    function_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("wedding_functions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    guest_profile_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("guest_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rsvp_status: Mapped[str] = mapped_column(String(20), nullable=False, default="invited")
    accompanying_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    dietary_note: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    invited_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )


class WeddingVendor(Base):
    """Wedding vendor, quotation, booking status, and payment tracking."""

    __tablename__ = "wedding_vendors"
    __table_args__ = (
        CheckConstraint(
            "booking_status IN ('inquiry', 'shortlisted', 'booked', 'completed', 'cancelled')",
            name="valid_vendor_booking_status",
        ),
        CheckConstraint(
            "payment_status IN ('unpaid', 'advance_paid', 'partially_paid', 'paid')",
            name="valid_vendor_payment_status",
        ),
        Index("ix_wedding_vendors_org_wedding", "organisation_id", "wedding_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    wedding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("weddings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="caterer")
    contact_person: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    address: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    services_provided: Mapped[str] = mapped_column(Text, nullable=False, default="")
    assigned_function_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    contract_ref: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    booking_status: Mapped[str] = mapped_column(String(24), nullable=False, default="shortlisted")
    payment_status: Mapped[str] = mapped_column(String(24), nullable=False, default="unpaid")
    agreed_amount_inr: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    advance_amount_inr: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    payment_due_date: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )


class WeddingBudget(Base):
    """Master wedding budget configuration (restricted to Admin, Org, Bride, Groom)."""

    __tablename__ = "wedding_budgets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    wedding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("weddings.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    total_planned_budget_inr: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    notes: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )


class BudgetItem(Base):
    """Category-level expense item and payment tracking."""

    __tablename__ = "budget_items"
    __table_args__ = (
        CheckConstraint(
            "payment_status IN ('pending', 'advance_paid', 'paid')",
            name="valid_budget_payment_status",
        ),
        Index("ix_budget_items_wedding_cat", "wedding_id", "category"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    wedding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("weddings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    vendor_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("wedding_vendors.id", ondelete="SET NULL"), nullable=True
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="venue")
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    planned_amount_inr: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_amount_inr: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    actual_amount_inr: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    advance_paid_inr: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    payment_date: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    payment_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    notes: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )
