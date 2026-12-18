"""Phase D: Wedding Tasks, Support Tickets, Notifications, Announcements, Seating Preferences, Platform Settings.

Revision ID: 0002_phase_d_workflows
Revises: 0001_c2_1_core_auth_schema
Create Date: 2026-12-18 13:12:00
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_phase_d_workflows"
down_revision: Union[str, Sequence[str], None] = "0001_c2_1_core_auth_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "wedding_tasks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("organisation_id", sa.Integer(), nullable=False),
        sa.Column("wedding_id", sa.Integer(), nullable=False),
        sa.Column("function_id", sa.Integer(), nullable=True),
        sa.Column("assigned_to_user_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("due_date", sa.String(length=24), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "priority IN ('low', 'medium', 'high', 'urgent')",
            name=op.f("ck_wedding_tasks_valid_task_priority"),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'in_progress', 'completed')",
            name=op.f("ck_wedding_tasks_valid_task_status"),
        ),
        sa.ForeignKeyConstraint(
            ["assigned_to_user_id"],
            ["users.id"],
            name=op.f("fk_wedding_tasks_assigned_to_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_wedding_tasks_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["function_id"],
            ["wedding_functions.id"],
            name=op.f("fk_wedding_tasks_function_id_wedding_functions"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisations.id"],
            name=op.f("fk_wedding_tasks_organisation_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["wedding_id"],
            ["weddings.id"],
            name=op.f("fk_wedding_tasks_wedding_id_weddings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_wedding_tasks")),
    )
    op.create_index(op.f("ix_wedding_tasks_assigned_to_user_id"), "wedding_tasks", ["assigned_to_user_id"], unique=False)
    op.create_index("ix_wedding_tasks_assignee_status", "wedding_tasks", ["assigned_to_user_id", "status"], unique=False)
    op.create_index("ix_wedding_tasks_org_wedding", "wedding_tasks", ["organisation_id", "wedding_id"], unique=False)
    op.create_index(op.f("ix_wedding_tasks_organisation_id"), "wedding_tasks", ["organisation_id"], unique=False)
    op.create_index(op.f("ix_wedding_tasks_wedding_id"), "wedding_tasks", ["wedding_id"], unique=False)

    op.create_table(
        "support_tickets",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ticket_code", sa.String(length=24), nullable=False),
        sa.Column("organisation_id", sa.Integer(), nullable=False),
        sa.Column("wedding_id", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("creator_role", sa.String(length=24), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("assigned_employee_user_id", sa.Integer(), nullable=True),
        sa.Column("solver_guest_id", sa.Integer(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "category IN ('seating', 'food_catering', 'vendors', 'schedule', 'venue', 'invitation', 'general')",
            name=op.f("ck_support_tickets_valid_ticket_category"),
        ),
        sa.CheckConstraint(
            "priority IN ('low', 'medium', 'high', 'urgent')",
            name=op.f("ck_support_tickets_valid_ticket_priority"),
        ),
        sa.CheckConstraint(
            "status IN ('open', 'in_progress', 'resolved')",
            name=op.f("ck_support_tickets_valid_ticket_status"),
        ),
        sa.ForeignKeyConstraint(
            ["assigned_employee_user_id"],
            ["users.id"],
            name=op.f("fk_support_tickets_assigned_employee_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_support_tickets_created_by_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisations.id"],
            name=op.f("fk_support_tickets_organisation_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["wedding_id"],
            ["weddings.id"],
            name=op.f("fk_support_tickets_wedding_id_weddings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_support_tickets")),
    )
    op.create_index(op.f("ix_support_tickets_assigned_employee_user_id"), "support_tickets", ["assigned_employee_user_id"], unique=False)
    op.create_index("ix_support_tickets_assignee_status", "support_tickets", ["assigned_employee_user_id", "status"], unique=False)
    op.create_index(op.f("ix_support_tickets_created_by_user_id"), "support_tickets", ["created_by_user_id"], unique=False)
    op.create_index("ix_support_tickets_org_status", "support_tickets", ["organisation_id", "status"], unique=False)
    op.create_index(op.f("ix_support_tickets_organisation_id"), "support_tickets", ["organisation_id"], unique=False)
    op.create_index(op.f("ix_support_tickets_ticket_code"), "support_tickets", ["ticket_code"], unique=True)
    op.create_index(op.f("ix_support_tickets_wedding_id"), "support_tickets", ["wedding_id"], unique=False)
    op.create_index("ix_support_tickets_wedding_status", "support_tickets", ["wedding_id", "status"], unique=False)

    op.create_table(
        "support_ticket_messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ticket_id", sa.Integer(), nullable=False),
        sa.Column("sender_user_id", sa.Integer(), nullable=False),
        sa.Column("sender_role", sa.String(length=24), nullable=False),
        sa.Column("sender_name", sa.String(length=160), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["sender_user_id"],
            ["users.id"],
            name=op.f("fk_support_ticket_messages_sender_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["support_tickets.id"],
            name=op.f("fk_support_ticket_messages_ticket_id_support_tickets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_support_ticket_messages")),
    )
    op.create_index(op.f("ix_support_ticket_messages_ticket_id"), "support_ticket_messages", ["ticket_id"], unique=False)
    op.create_index("ix_ticket_messages_ticket_created", "support_ticket_messages", ["ticket_id", "created_at"], unique=False)

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("organisation_id", sa.Integer(), nullable=True),
        sa.Column("wedding_id", sa.Integer(), nullable=True),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisations.id"],
            name=op.f("fk_notifications_organisation_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_notifications_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["wedding_id"],
            ["weddings.id"],
            name=op.f("fk_notifications_wedding_id_weddings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
    )
    op.create_index("ix_notifications_user_read_created", "notifications", ["user_id", "is_read", "created_at"], unique=False)
    op.create_index(op.f("ix_notifications_user_id"), "notifications", ["user_id"], unique=False)

    op.create_table(
        "wedding_announcements",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("organisation_id", sa.Integer(), nullable=False),
        sa.Column("wedding_id", sa.Integer(), nullable=False),
        sa.Column("author_user_id", sa.Integer(), nullable=True),
        sa.Column("author_role", sa.String(length=24), nullable=False),
        sa.Column("author_name", sa.String(length=160), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("audience", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "audience IN ('all', 'couple', 'guests', 'staff')",
            name=op.f("ck_wedding_announcements_valid_announcement_audience"),
        ),
        sa.ForeignKeyConstraint(
            ["author_user_id"],
            ["users.id"],
            name=op.f("fk_wedding_announcements_author_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisations.id"],
            name=op.f("fk_wedding_announcements_organisation_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["wedding_id"],
            ["weddings.id"],
            name=op.f("fk_wedding_announcements_wedding_id_weddings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_wedding_announcements")),
    )
    op.create_index("ix_announcements_wedding_created", "wedding_announcements", ["wedding_id", "created_at"], unique=False)
    op.create_index(op.f("ix_wedding_announcements_organisation_id"), "wedding_announcements", ["organisation_id"], unique=False)
    op.create_index(op.f("ix_wedding_announcements_wedding_id"), "wedding_announcements", ["wedding_id"], unique=False)

    op.create_table(
        "seating_preferences",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("wedding_id", sa.Integer(), nullable=False),
        sa.Column("guest_profile_id", sa.Integer(), nullable=True),
        sa.Column("guest_name", sa.String(length=160), nullable=False),
        sa.Column("submitted_by_user_id", sa.Integer(), nullable=True),
        sa.Column("family_grouping_note", sa.String(length=255), nullable=False),
        sa.Column("elderly_comfort", sa.Boolean(), nullable=False),
        sa.Column("wheelchair_accessible", sa.Boolean(), nullable=False),
        sa.Column("conflict_note", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'reviewed', 'applied')",
            name=op.f("ck_seating_preferences_valid_pref_status"),
        ),
        sa.ForeignKeyConstraint(
            ["guest_profile_id"],
            ["guest_profiles.id"],
            name=op.f("fk_seating_preferences_guest_profile_id_guest_profiles"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by_user_id"],
            ["users.id"],
            name=op.f("fk_seating_preferences_submitted_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["wedding_id"],
            ["weddings.id"],
            name=op.f("fk_seating_preferences_wedding_id_weddings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_seating_preferences")),
    )
    op.create_index("ix_seating_preferences_wedding_status", "seating_preferences", ["wedding_id", "status"], unique=False)
    op.create_index(op.f("ix_seating_preferences_wedding_id"), "seating_preferences", ["wedding_id"], unique=False)

    op.create_table(
        "platform_settings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("value", sa.String(length=500), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("updated_by_user_id", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"],
            ["users.id"],
            name=op.f("fk_platform_settings_updated_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_settings")),
    )
    op.create_index(op.f("ix_platform_settings_key"), "platform_settings", ["key"], unique=True)


def downgrade() -> None:
    op.drop_table("platform_settings")
    op.drop_table("seating_preferences")
    op.drop_table("wedding_announcements")
    op.drop_table("notifications")
    op.drop_table("support_ticket_messages")
    op.drop_table("support_tickets")
    op.drop_table("wedding_tasks")
