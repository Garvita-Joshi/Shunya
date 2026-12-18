"""Wedding, WeddingFunction, WeddingMembership, GuestProfile, and EmployeeAssignment models."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.database import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Wedding(Base):
    """Organisation-owned wedding preserving existing seating problem/assignment JSON payloads."""

    __tablename__ = "weddings"
    __table_args__ = (
        CheckConstraint(
            "status IN ('planning', 'upcoming', 'ongoing', 'completed', 'cancelled')",
            name="valid_wedding_status",
        ),
        CheckConstraint("progress_pct >= 0 AND progress_pct <= 100", name="valid_progress_pct"),
        Index("ix_weddings_org_status", "organisation_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    couple_names: Mapped[str] = mapped_column(String(180), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False, default="Jaipur")
    venue: Mapped[str] = mapped_column(String(200), nullable=False, default="Rambagh Palace Lawns")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    contact_email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    contact_phone: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    operational_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    start_date: Mapped[str] = mapped_column(String(20), nullable=False)
    end_date: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="upcoming")
    progress_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # Preserves existing SeatingProblem + CP-SAT/Greedy assignments & solver breakdown
    problem_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    assignments_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    last_solver_summary_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    organisation: Mapped["Organisation"] = relationship("Organisation", back_populates="weddings")  # type: ignore[name-defined]
    functions: Mapped[list["WeddingFunction"]] = relationship(
        "WeddingFunction", back_populates="wedding", cascade="all, delete-orphan"
    )
    memberships: Mapped[list["WeddingMembership"]] = relationship(
        "WeddingMembership", back_populates="wedding", cascade="all, delete-orphan"
    )
    guest_profiles: Mapped[list["GuestProfile"]] = relationship(
        "GuestProfile", back_populates="wedding", cascade="all, delete-orphan"
    )
    employee_assignments: Mapped[list["EmployeeAssignment"]] = relationship(
        "EmployeeAssignment", back_populates="wedding", cascade="all, delete-orphan"
    )
    invitations: Mapped[list["Invitation"]] = relationship(  # type: ignore[name-defined]
        "Invitation", back_populates="wedding", cascade="all, delete-orphan"
    )


class WeddingFunction(Base):
    """Ceremony/function belonging to a wedding (Mehendi, Haldi, Sangeet, Pheras, Reception)."""

    __tablename__ = "wedding_functions"
    __table_args__ = (
        Index("ix_wedding_functions_wedding_date", "wedding_id", "event_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("weddings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    venue_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("wedding_venues.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    event_date: Mapped[str] = mapped_column(String(20), nullable=False)
    start_time: Mapped[str] = mapped_column(String(16), nullable=False, default="19:00")
    end_time: Mapped[str] = mapped_column(String(16), nullable=False, default="23:00")
    venue: Mapped[str] = mapped_column(String(200), nullable=False)
    location_address: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    expected_attendance: Mapped[int] = mapped_column(Integer, nullable=False, default=150)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="scheduled")
    notes: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    instructions: Mapped[str] = mapped_column(String(500), nullable=False, default="")

    wedding: Mapped["Wedding"] = relationship("Wedding", back_populates="functions")


class GuestProfile(Base):
    """Individual wedding roster entry linking solver guest IDs to invitations and guest users."""

    __tablename__ = "guest_profiles"
    __table_args__ = (
        UniqueConstraint("wedding_id", "solver_guest_id", name="uq_guest_profiles_wedding_solver_gid"),
        Index("ix_guest_profiles_wedding_family", "wedding_id", "family_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("weddings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    solver_guest_id: Mapped[int] = mapped_column(Integer, nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    family_id: Mapped[Optional[str]] = mapped_column(String(48), nullable=True)
    family_group_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("family_groups.id", ondelete="SET NULL"), nullable=True
    )
    relationship_category: Mapped[str] = mapped_column(String(64), nullable=False, default="family")
    invitation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="invited")
    rsvp_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    accompanying_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    dietary_preference: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    accessibility_needs: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    wheelchair: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    elderly: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    grandparent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    prefers_warm: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    vip: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    linked_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)

    wedding: Mapped["Wedding"] = relationship("Wedding", back_populates="guest_profiles")


class WeddingMembership(Base):
    """Verified membership linking independent bride, groom, or multi-wedding guest users to a wedding."""

    __tablename__ = "wedding_memberships"
    __table_args__ = (
        CheckConstraint("member_role IN ('bride', 'groom', 'guest')", name="valid_member_role"),
        CheckConstraint("rsvp_status IN ('pending', 'confirmed', 'declined')", name="valid_rsvp_status"),
        # One membership per user per wedding, while allowing one guest user across many weddings
        UniqueConstraint("wedding_id", "user_id", name="uq_wedding_memberships_wedding_user"),
        # Enforce at most one active bride and one active groom per wedding (separate accounts)
        Index(
            "uq_wedding_memberships_single_bride_groom",
            "wedding_id",
            "member_role",
            unique=True,
            sqlite_where=text("member_role IN ('bride', 'groom') AND is_active = 1"),
            postgresql_where=text("member_role IN ('bride', 'groom') AND is_active = true"),
        ),
        Index("ix_wedding_memberships_user_active", "user_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("weddings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    member_role: Mapped[str] = mapped_column(String(16), nullable=False)
    solver_guest_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    rsvp_status: Mapped[str] = mapped_column(String(16), nullable=False, default="confirmed")
    invitation_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("invitations.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)

    wedding: Mapped["Wedding"] = relationship("Wedding", back_populates="memberships")
    user: Mapped["User"] = relationship("User", back_populates="wedding_memberships")  # type: ignore[name-defined]


class EmployeeAssignment(Base):
    """Assigns an organisation's employee to one or more weddings/functions as head or member."""

    __tablename__ = "employee_assignments"
    __table_args__ = (
        CheckConstraint("assignment_role IN ('head', 'member')", name="valid_assignment_role"),
        CheckConstraint("status IN ('assigned', 'in_progress', 'completed')", name="valid_assignment_status"),
        Index("ix_employee_assignments_emp_wedding", "employee_user_id", "wedding_id"),
        Index("ix_employee_assignments_org_wedding", "organisation_id", "wedding_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False
    )
    wedding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("weddings.id", ondelete="CASCADE"), nullable=False
    )
    function_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("wedding_functions.id", ondelete="SET NULL"), nullable=True
    )
    employee_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    assignment_role: Mapped[str] = mapped_column(String(16), nullable=False, default="member")
    responsibility: Mapped[str] = mapped_column(String(255), nullable=False)
    schedule_notes: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="assigned")
    assigned_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)

    wedding: Mapped["Wedding"] = relationship("Wedding", back_populates="employee_assignments")
