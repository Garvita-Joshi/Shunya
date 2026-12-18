"""Phase D SQLAlchemy 2.x models: Tasks, Support Tickets, Notifications, Announcements, Preferences, Settings."""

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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.database import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


TICKET_CATEGORIES = (
    "seating",
    "food_catering",
    "vendors",
    "schedule",
    "venue",
    "invitation",
    "general",
)
TICKET_PRIORITIES = ("low", "medium", "high", "urgent")
TICKET_STATUSES = ("open", "in_progress", "resolved")
TASK_STATUSES = ("not_started", "pending", "in_progress", "blocked", "completed", "cancelled")


class WeddingTask(Base):
    """Operational wedding task assigned to an organisation employee."""

    __tablename__ = "wedding_tasks"
    __table_args__ = (
        CheckConstraint("priority IN ('low', 'medium', 'high', 'urgent')", name="valid_task_priority"),
        CheckConstraint(
            "status IN ('not_started', 'pending', 'in_progress', 'blocked', 'completed', 'cancelled')",
            name="valid_task_status",
        ),
        Index("ix_wedding_tasks_org_wedding", "organisation_id", "wedding_id"),
        Index("ix_wedding_tasks_assignee_status", "assigned_to_user_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    wedding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("weddings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    function_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("wedding_functions.id", ondelete="SET NULL"), nullable=True
    )
    assigned_to_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    start_date: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    due_date: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    progress_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    blocker_note: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )


class SupportTicket(Base):
    """Unified multi-role customer support ticket across all wedding categories."""

    __tablename__ = "support_tickets"
    __table_args__ = (
        CheckConstraint(
            "category IN ('seating', 'food_catering', 'vendors', 'schedule', 'venue', 'invitation', 'general')",
            name="valid_ticket_category",
        ),
        CheckConstraint("priority IN ('low', 'medium', 'high', 'urgent')", name="valid_ticket_priority"),
        CheckConstraint("status IN ('open', 'in_progress', 'resolved')", name="valid_ticket_status"),
        Index("ix_support_tickets_org_status", "organisation_id", "status"),
        Index("ix_support_tickets_wedding_status", "wedding_id", "status"),
        Index("ix_support_tickets_assignee_status", "assigned_employee_user_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False, index=True)
    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    wedding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("weddings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    creator_role: Mapped[str] = mapped_column(String(24), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="general")
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    assigned_employee_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    solver_guest_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    messages: Mapped[list["SupportTicketMessage"]] = relationship(
        "SupportTicketMessage",
        back_populates="ticket",
        cascade="all, delete-orphan",
        order_by="SupportTicketMessage.created_at.asc()",
    )


class SupportTicketMessage(Base):
    """Conversation response entry attached to a SupportTicket."""

    __tablename__ = "support_ticket_messages"
    __table_args__ = (Index("ix_ticket_messages_ticket_created", "ticket_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    sender_role: Mapped[str] = mapped_column(String(24), nullable=False)
    sender_name: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)

    ticket: Mapped["SupportTicket"] = relationship("SupportTicket", back_populates="messages")


class Notification(Base):
    """Persisted dashboard notification for any role user."""

    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_read_created", "user_id", "is_read", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    organisation_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=True
    )
    wedding_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("weddings.id", ondelete="CASCADE"), nullable=True
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="general")
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)


class WeddingAnnouncement(Base):
    """Wedding-scoped announcement visible to permitted audiences."""

    __tablename__ = "wedding_announcements"
    __table_args__ = (
        CheckConstraint("audience IN ('all', 'couple', 'guests', 'staff')", name="valid_announcement_audience"),
        Index("ix_announcements_wedding_created", "wedding_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    wedding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("weddings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    author_role: Mapped[str] = mapped_column(String(24), nullable=False)
    author_name: Mapped[str] = mapped_column(String(160), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    audience: Mapped[str] = mapped_column(String(16), nullable=False, default="all")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)


class SeatingPreference(Base):
    """Seating preference request submitted by Bride/Groom for guests on their wedding."""

    __tablename__ = "seating_preferences"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'reviewed', 'applied')", name="valid_pref_status"),
        Index("ix_seating_preferences_wedding_status", "wedding_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wedding_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("weddings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    guest_profile_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("guest_profiles.id", ondelete="SET NULL"), nullable=True
    )
    guest_name: Mapped[str] = mapped_column(String(160), nullable=False)
    submitted_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    family_grouping_note: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    elderly_comfort: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    wheelchair_accessible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    conflict_note: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )


class PlatformSetting(Base):
    """Admin-managed platform configuration setting."""

    __tablename__ = "platform_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    value: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    updated_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )
