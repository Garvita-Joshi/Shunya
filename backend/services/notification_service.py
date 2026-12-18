"""Persisted dashboard notification service for all 5 Shunya roles (Phase D)."""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import (
    EmployeeAssignment,
    Notification,
    OrganisationMembership,
    Wedding,
    WeddingMembership,
    WeddingTask,
)


def notify_user(
    db: Session,
    *,
    user_id: int,
    title: str,
    message: str,
    category: str = "general",
    organisation_id: int | None = None,
    wedding_id: int | None = None,
) -> Notification:
    """Create a persisted notification for a single user."""
    notif = Notification(
        user_id=user_id,
        organisation_id=organisation_id,
        wedding_id=wedding_id,
        category=category,
        title=title[:180],
        message=message,
        is_read=False,
    )
    db.add(notif)
    return notif


def notify_users(
    db: Session,
    *,
    user_ids: Iterable[int],
    title: str,
    message: str,
    category: str = "general",
    organisation_id: int | None = None,
    wedding_id: int | None = None,
    exclude_user_id: int | None = None,
) -> list[Notification]:
    """Create persisted notifications for a deduplicated set of users."""
    unique_ids = {uid for uid in user_ids if uid and uid != exclude_user_id}
    created: list[Notification] = []
    for uid in unique_ids:
        created.append(
            notify_user(
                db,
                user_id=uid,
                title=title,
                message=message,
                category=category,
                organisation_id=organisation_id,
                wedding_id=wedding_id,
            )
        )
    return created


def get_org_owner_user_ids(db: Session, organisation_id: int) -> list[int]:
    return list(
        db.scalars(
            select(OrganisationMembership.user_id).where(
                OrganisationMembership.organisation_id == organisation_id,
                OrganisationMembership.org_role.in_(("owner", "manager")),
                OrganisationMembership.is_active.is_(True),
            )
        ).all()
    )


def notify_wedding_audience(
    db: Session,
    *,
    wedding: Wedding,
    audience: str,
    title: str,
    message: str,
    category: str = "announcement",
    exclude_user_id: int | None = None,
) -> list[Notification]:
    """Notify stakeholders of a wedding based on audience ('all'|'couple'|'guests'|'staff')."""
    recipients: set[int] = set()

    if audience in {"all", "staff"}:
        recipients.update(get_org_owner_user_ids(db, wedding.organisation_id))
        assigned_emp_ids = db.scalars(
            select(EmployeeAssignment.employee_user_id).where(
                EmployeeAssignment.wedding_id == wedding.id
            )
        ).all()
        recipients.update(assigned_emp_ids)
        task_emp_ids = db.scalars(
            select(WeddingTask.assigned_to_user_id).where(
                WeddingTask.wedding_id == wedding.id,
                WeddingTask.assigned_to_user_id.is_not(None),
            )
        ).all()
        recipients.update(uid for uid in task_emp_ids if uid is not None)

    if audience in {"all", "couple"}:
        couple_ids = db.scalars(
            select(WeddingMembership.user_id).where(
                WeddingMembership.wedding_id == wedding.id,
                WeddingMembership.member_role.in_(("bride", "groom", "couple")),
                WeddingMembership.is_active.is_(True),
            )
        ).all()
        recipients.update(couple_ids)

    if audience in {"all", "guests"}:
        guest_ids = db.scalars(
            select(WeddingMembership.user_id).where(
                WeddingMembership.wedding_id == wedding.id,
                WeddingMembership.member_role.in_(("guest", "relative", "family")),
                WeddingMembership.is_active.is_(True),
            )
        ).all()
        recipients.update(guest_ids)

    return notify_users(
        db,
        user_ids=recipients,
        title=title,
        message=message,
        category=category,
        organisation_id=wedding.organisation_id,
        wedding_id=wedding.id,
        exclude_user_id=exclude_user_id,
    )
