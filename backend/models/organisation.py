"""Organisation, OrganisationMembership, and EmployeeProfile SQLAlchemy 2.x models."""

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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.database import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


ORG_APPROVAL_STATUSES = ("PENDING_APPROVAL", "APPROVED", "REJECTED", "SUSPENDED")


class Organisation(Base):
    """Multi-tenant wedding planning organisation with unique org_code and Admin approval gate."""

    __tablename__ = "organisations"
    __table_args__ = (
        CheckConstraint(
            "approval_status IN ('PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'SUSPENDED')",
            name="valid_approval_status",
        ),
        CheckConstraint("employee_seq >= 0", name="non_negative_employee_seq"),
        Index("ix_organisations_approval_status", "approval_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    org_code: Mapped[str] = mapped_column(String(12), unique=True, nullable=False, index=True)
    employee_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    city: Mapped[str] = mapped_column(String(100), nullable=False, default="Jaipur")
    contact_email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    contact_phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    plan: Mapped[str] = mapped_column(String(60), nullable=False, default="Standard")
    approval_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PENDING_APPROVAL"
    )
    approved_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    memberships: Mapped[list["OrganisationMembership"]] = relationship(
        "OrganisationMembership",
        back_populates="organisation",
        cascade="all, delete-orphan",
    )
    employees: Mapped[list["EmployeeProfile"]] = relationship(
        "EmployeeProfile",
        back_populates="organisation",
        cascade="all, delete-orphan",
    )
    weddings: Mapped[list["Wedding"]] = relationship(  # type: ignore[name-defined]
        "Wedding",
        back_populates="organisation",
        cascade="all, delete-orphan",
    )


class OrganisationMembership(Base):
    """Links an organisation owner, manager, or employee to strictly ONE organisation."""

    __tablename__ = "organisation_memberships"
    __table_args__ = (
        CheckConstraint("org_role IN ('owner', 'manager', 'employee')", name="valid_org_role"),
        Index("ix_org_memberships_org_role", "organisation_id", "org_role"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # UNIQUE(user_id) guarantees an employee/org-member belongs to at most one organisation
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    org_role: Mapped[str] = mapped_column(String(24), nullable=False, default="employee")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)

    organisation: Mapped["Organisation"] = relationship("Organisation", back_populates="memberships")
    user: Mapped["User"] = relationship("User", back_populates="organisation_membership")  # type: ignore[name-defined]


class EmployeeProfile(Base):
    """Organisation-owned employee identity with globally unique backend-generated ORGCODE-0001 ID."""

    __tablename__ = "employee_profiles"
    __table_args__ = (
        Index("ix_employee_profiles_org_active", "organisation_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Globally unique Employee ID (format ORGCODE-0001); never reused after deactivation
    employee_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    designation: Mapped[str] = mapped_column(String(120), nullable=False, default="Coordinator")
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    deactivated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)

    user: Mapped["User"] = relationship(  # type: ignore[name-defined]
        "User", foreign_keys=[user_id], back_populates="employee_profile"
    )
    organisation: Mapped["Organisation"] = relationship("Organisation", back_populates="employees")
