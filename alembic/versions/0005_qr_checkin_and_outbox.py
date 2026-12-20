"""Add guest_checkins and outbox_events tables for QR check-in and transactional outbox.

Revision ID: 0005_qr_checkin_and_outbox
Revises: 0004_guest_profile_seating_flags
Create Date: 2026-12-20 13:15:00
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0005_qr_checkin_and_outbox"
down_revision: Union[str, Sequence[str], None] = "0004_guest_profile_seating_flags"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "guest_checkins" not in existing_tables:
        op.create_table(
            "guest_checkins",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("wedding_id", sa.Integer(), nullable=False),
            sa.Column("guest_profile_id", sa.Integer(), nullable=True),
            sa.Column("solver_guest_id", sa.Integer(), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("source_gate", sa.String(length=64), nullable=False, server_default="main_gate"),
            sa.Column("scan_count", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("checked_in_by_user_id", sa.Integer(), nullable=True),
            sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_scan_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("seat_table_id", sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(["wedding_id"], ["weddings.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["guest_profile_id"], ["guest_profiles.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["checked_in_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("wedding_id", "solver_guest_id", name="uq_guest_checkins_wedding_solver_gid"),
            sa.UniqueConstraint("token_hash", name="uq_guest_checkins_token_hash"),
        )
        op.create_index("ix_guest_checkins_wedding_id", "guest_checkins", ["wedding_id"])
        op.create_index("ix_guest_checkins_guest_profile_id", "guest_checkins", ["guest_profile_id"])
        op.create_index(
            "ix_guest_checkins_wedding_checked_at",
            "guest_checkins",
            ["wedding_id", "checked_in_at"],
        )

    if "outbox_events" not in existing_tables:
        op.create_table(
            "outbox_events",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("event_id", sa.String(length=64), nullable=False),
            sa.Column("aggregate_type", sa.String(length=48), nullable=False),
            sa.Column("aggregate_id", sa.String(length=64), nullable=False),
            sa.Column("event_type", sa.String(length=64), nullable=False),
            sa.Column("payload_json", sa.Text(), nullable=False),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="PENDING"),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("event_id", name="uq_outbox_events_event_id"),
        )
        op.create_index("ix_outbox_events_status_created", "outbox_events", ["status", "created_at"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    if "outbox_events" in existing_tables:
        op.drop_table("outbox_events")
    if "guest_checkins" in existing_tables:
        op.drop_table("guest_checkins")
