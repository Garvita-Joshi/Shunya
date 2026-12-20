"""Phase E: Complete Wedding Operations Schema (Venues, Families, Function Invites, Vendors, Budgets).

Revision ID: 0003_phase_e_operations
Revises: 0002_phase_d_workflows
Create Date: 2026-12-18 13:50:00
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_phase_e_operations"
down_revision: Union[str, Sequence[str], None] = "0002_phase_d_workflows"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. wedding_venues
    op.create_table(
        "wedding_venues",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("organisation_id", sa.Integer(), nullable=False),
        sa.Column("wedding_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("address", sa.String(length=400), nullable=False),
        sa.Column("map_url", sa.String(length=500), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("venue_type", sa.String(length=64), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("contact_name", sa.String(length=120), nullable=False),
        sa.Column("contact_phone", sa.String(length=32), nullable=False),
        sa.Column("facilities_json", sa.Text(), nullable=False),
        sa.Column("accessibility_info", sa.String(length=300), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("capacity >= 1", name=op.f("ck_wedding_venues_positive_venue_capacity")),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisations.id"],
            name=op.f("fk_wedding_venues_organisation_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["wedding_id"],
            ["weddings.id"],
            name=op.f("fk_wedding_venues_wedding_id_weddings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_wedding_venues")),
    )
    op.create_index(op.f("ix_wedding_venues_organisation_id"), "wedding_venues", ["organisation_id"], unique=False)
    op.create_index("ix_wedding_venues_wedding", "wedding_venues", ["wedding_id"], unique=False)
    op.create_index(op.f("ix_wedding_venues_wedding_id"), "wedding_venues", ["wedding_id"], unique=False)

    # 2. family_groups
    op.create_table(
        "family_groups",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("wedding_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=48), nullable=False),
        sa.Column("family_name", sa.String(length=160), nullable=False),
        sa.Column("representative_name", sa.String(length=160), nullable=False),
        sa.Column("representative_phone", sa.String(length=32), nullable=False),
        sa.Column("relationship_notes", sa.String(length=300), nullable=False),
        sa.Column("seating_preference_note", sa.String(length=300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["wedding_id"],
            ["weddings.id"],
            name=op.f("fk_family_groups_wedding_id_weddings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_family_groups")),
        sa.UniqueConstraint("wedding_id", "code", name="uq_family_groups_wedding_code"),
    )
    op.create_index("ix_family_groups_wedding", "family_groups", ["wedding_id"], unique=False)
    op.create_index(op.f("ix_family_groups_wedding_id"), "family_groups", ["wedding_id"], unique=False)

    # 3. wedding_vendors
    op.create_table(
        "wedding_vendors",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("organisation_id", sa.Integer(), nullable=False),
        sa.Column("wedding_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("contact_person", sa.String(length=160), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("address", sa.String(length=300), nullable=False),
        sa.Column("services_provided", sa.Text(), nullable=False),
        sa.Column("assigned_function_ids_json", sa.Text(), nullable=False),
        sa.Column("contract_ref", sa.String(length=120), nullable=False),
        sa.Column("booking_status", sa.String(length=24), nullable=False),
        sa.Column("payment_status", sa.String(length=24), nullable=False),
        sa.Column("agreed_amount_inr", sa.Integer(), nullable=False),
        sa.Column("advance_amount_inr", sa.Integer(), nullable=False),
        sa.Column("payment_due_date", sa.String(length=24), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "booking_status IN ('inquiry', 'shortlisted', 'booked', 'completed', 'cancelled')",
            name=op.f("ck_wedding_vendors_valid_vendor_booking_status"),
        ),
        sa.CheckConstraint(
            "payment_status IN ('unpaid', 'advance_paid', 'partially_paid', 'paid')",
            name=op.f("ck_wedding_vendors_valid_vendor_payment_status"),
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisations.id"],
            name=op.f("fk_wedding_vendors_organisation_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["wedding_id"],
            ["weddings.id"],
            name=op.f("fk_wedding_vendors_wedding_id_weddings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_wedding_vendors")),
    )
    op.create_index("ix_wedding_vendors_org_wedding", "wedding_vendors", ["organisation_id", "wedding_id"], unique=False)
    op.create_index(op.f("ix_wedding_vendors_organisation_id"), "wedding_vendors", ["organisation_id"], unique=False)
    op.create_index(op.f("ix_wedding_vendors_wedding_id"), "wedding_vendors", ["wedding_id"], unique=False)

    # 4. wedding_budgets & budget_items
    op.create_table(
        "wedding_budgets",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("organisation_id", sa.Integer(), nullable=False),
        sa.Column("wedding_id", sa.Integer(), nullable=False),
        sa.Column("total_planned_budget_inr", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisations.id"],
            name=op.f("fk_wedding_budgets_organisation_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["wedding_id"],
            ["weddings.id"],
            name=op.f("fk_wedding_budgets_wedding_id_weddings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_wedding_budgets")),
        sa.UniqueConstraint("wedding_id", name=op.f("uq_wedding_budgets_wedding_id")),
    )
    op.create_index(op.f("ix_wedding_budgets_organisation_id"), "wedding_budgets", ["organisation_id"], unique=False)

    op.create_table(
        "budget_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("organisation_id", sa.Integer(), nullable=False),
        sa.Column("wedding_id", sa.Integer(), nullable=False),
        sa.Column("vendor_id", sa.Integer(), nullable=True),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("planned_amount_inr", sa.Integer(), nullable=False),
        sa.Column("estimated_amount_inr", sa.Integer(), nullable=False),
        sa.Column("actual_amount_inr", sa.Integer(), nullable=False),
        sa.Column("advance_paid_inr", sa.Integer(), nullable=False),
        sa.Column("payment_date", sa.String(length=24), nullable=False),
        sa.Column("payment_status", sa.String(length=24), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "payment_status IN ('pending', 'advance_paid', 'paid')",
            name=op.f("ck_budget_items_valid_budget_payment_status"),
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisations.id"],
            name=op.f("fk_budget_items_organisation_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["vendor_id"],
            ["wedding_vendors.id"],
            name=op.f("fk_budget_items_vendor_id_wedding_vendors"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["wedding_id"],
            ["weddings.id"],
            name=op.f("fk_budget_items_wedding_id_weddings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_budget_items")),
    )
    op.create_index(op.f("ix_budget_items_organisation_id"), "budget_items", ["organisation_id"], unique=False)
    op.create_index("ix_budget_items_wedding_cat", "budget_items", ["wedding_id", "category"], unique=False)
    op.create_index(op.f("ix_budget_items_wedding_id"), "budget_items", ["wedding_id"], unique=False)

    # 5. Alter weddings (extend lifecycle columns & status CHECK)
    with op.batch_alter_table("weddings", recreate="always" if op.get_bind().dialect.name == "sqlite" else "never") as batch_op:
        batch_op.add_column(sa.Column("description", sa.Text(), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("contact_email", sa.String(length=255), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("contact_phone", sa.String(length=32), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("operational_notes", sa.Text(), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.drop_constraint("valid_wedding_status", type_="check")
        batch_op.create_check_constraint(
            "valid_wedding_status",
            "status IN ('planning', 'upcoming', 'ongoing', 'completed', 'cancelled')",
        )

    # 6. Alter wedding_functions (link venue & add operational details)
    with op.batch_alter_table("wedding_functions", recreate="always" if op.get_bind().dialect.name == "sqlite" else "never") as batch_op:
        batch_op.add_column(sa.Column("venue_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("description", sa.String(length=500), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("location_address", sa.String(length=300), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("expected_attendance", sa.Integer(), nullable=False, server_default="150"))
        batch_op.add_column(sa.Column("instructions", sa.String(length=500), nullable=False, server_default=""))
        batch_op.create_foreign_key(
            op.f("fk_wedding_functions_venue_id_wedding_venues"),
            "wedding_venues",
            ["venue_id"],
            ["id"],
            ondelete="SET NULL",
        )

    # 7. Alter guest_profiles (richer guest fields & family_group_id)
    with op.batch_alter_table("guest_profiles", recreate="always" if op.get_bind().dialect.name == "sqlite" else "never") as batch_op:
        batch_op.add_column(sa.Column("family_group_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("relationship_category", sa.String(length=64), nullable=False, server_default="family"))
        batch_op.add_column(sa.Column("invitation_status", sa.String(length=24), nullable=False, server_default="invited"))
        batch_op.add_column(sa.Column("rsvp_status", sa.String(length=24), nullable=False, server_default="pending"))
        batch_op.add_column(sa.Column("accompanying_count", sa.Integer(), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("dietary_preference", sa.String(length=120), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("accessibility_needs", sa.String(length=160), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("notes", sa.String(length=400), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch_op.create_foreign_key(
            op.f("fk_guest_profiles_family_group_id_family_groups"),
            "family_groups",
            ["family_group_id"],
            ["id"],
            ondelete="SET NULL",
        )

    # 8. function_guest_invitations (depends on wedding_functions & guest_profiles)
    op.create_table(
        "function_guest_invitations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("wedding_id", sa.Integer(), nullable=False),
        sa.Column("function_id", sa.Integer(), nullable=False),
        sa.Column("guest_profile_id", sa.Integer(), nullable=False),
        sa.Column("rsvp_status", sa.String(length=20), nullable=False),
        sa.Column("accompanying_count", sa.Integer(), nullable=False),
        sa.Column("dietary_note", sa.String(length=200), nullable=False),
        sa.Column("invited_by_user_id", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "rsvp_status IN ('invited', 'pending', 'accepted', 'declined', 'maybe')",
            name=op.f("ck_function_guest_invitations_valid_function_rsvp_status"),
        ),
        sa.ForeignKeyConstraint(
            ["function_id"],
            ["wedding_functions.id"],
            name=op.f("fk_function_guest_invitations_function_id_wedding_functions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["guest_profile_id"],
            ["guest_profiles.id"],
            name=op.f("fk_function_guest_invitations_guest_profile_id_guest_profiles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_user_id"],
            ["users.id"],
            name=op.f("fk_function_guest_invitations_invited_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["wedding_id"],
            ["weddings.id"],
            name=op.f("fk_function_guest_invitations_wedding_id_weddings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_function_guest_invitations")),
        sa.UniqueConstraint("function_id", "guest_profile_id", name="uq_fn_guest_inv_fn_guest"),
    )
    op.create_index("ix_fn_guest_inv_wedding_fn", "function_guest_invitations", ["wedding_id", "function_id"], unique=False)
    op.create_index(op.f("ix_function_guest_invitations_function_id"), "function_guest_invitations", ["function_id"], unique=False)
    op.create_index(op.f("ix_function_guest_invitations_guest_profile_id"), "function_guest_invitations", ["guest_profile_id"], unique=False)
    op.create_index(op.f("ix_function_guest_invitations_wedding_id"), "function_guest_invitations", ["wedding_id"], unique=False)

    # 9. Alter wedding_tasks (support blocked/cancelled/not_started + start_date/notes)
    with op.batch_alter_table("wedding_tasks", recreate="always" if op.get_bind().dialect.name == "sqlite" else "never") as batch_op:
        batch_op.add_column(sa.Column("start_date", sa.String(length=24), nullable=True))
        batch_op.add_column(sa.Column("progress_notes", sa.Text(), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("blocker_note", sa.String(length=500), nullable=False, server_default=""))
        batch_op.drop_constraint("valid_task_status", type_="check")
        batch_op.create_check_constraint(
            "valid_task_status",
            "status IN ('not_started', 'pending', 'in_progress', 'blocked', 'completed', 'cancelled')",
        )


def downgrade() -> None:
    with op.batch_alter_table("wedding_tasks", recreate="always" if op.get_bind().dialect.name == "sqlite" else "never") as batch_op:
        batch_op.drop_constraint("valid_task_status", type_="check")
        batch_op.create_check_constraint(
            "valid_task_status",
            "status IN ('pending', 'in_progress', 'completed')",
        )
        batch_op.drop_column("blocker_note")
        batch_op.drop_column("progress_notes")
        batch_op.drop_column("start_date")

    op.drop_table("function_guest_invitations")

    with op.batch_alter_table("guest_profiles", recreate="always" if op.get_bind().dialect.name == "sqlite" else "never") as batch_op:
        batch_op.drop_constraint(op.f("fk_guest_profiles_family_group_id_family_groups"), type_="foreignkey")
        batch_op.drop_column("is_active")
        batch_op.drop_column("notes")
        batch_op.drop_column("accessibility_needs")
        batch_op.drop_column("dietary_preference")
        batch_op.drop_column("accompanying_count")
        batch_op.drop_column("rsvp_status")
        batch_op.drop_column("invitation_status")
        batch_op.drop_column("relationship_category")
        batch_op.drop_column("family_group_id")

    with op.batch_alter_table("wedding_functions", recreate="always" if op.get_bind().dialect.name == "sqlite" else "never") as batch_op:
        batch_op.drop_constraint(op.f("fk_wedding_functions_venue_id_wedding_venues"), type_="foreignkey")
        batch_op.drop_column("instructions")
        batch_op.drop_column("expected_attendance")
        batch_op.drop_column("location_address")
        batch_op.drop_column("description")
        batch_op.drop_column("venue_id")

    with op.batch_alter_table("weddings", recreate="always" if op.get_bind().dialect.name == "sqlite" else "never") as batch_op:
        batch_op.drop_constraint("valid_wedding_status", type_="check")
        batch_op.create_check_constraint(
            "valid_wedding_status",
            "status IN ('upcoming', 'ongoing', 'completed')",
        )
        batch_op.drop_column("archived_at")
        batch_op.drop_column("operational_notes")
        batch_op.drop_column("contact_phone")
        batch_op.drop_column("contact_email")
        batch_op.drop_column("description")

    op.drop_table("budget_items")
    op.drop_table("wedding_budgets")
    op.drop_table("wedding_vendors")
    op.drop_table("family_groups")
    op.drop_table("wedding_venues")
