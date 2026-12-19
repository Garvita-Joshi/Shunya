"""Add seating comfort/accessibility flags to guest_profiles idempotently.

Revision ID: 0004_guest_profile_seating_flags
Revises: 0003_phase_e_operations
Create Date: 2026-12-19 12:05:00
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0004_guest_profile_seating_flags"
down_revision: Union[str, Sequence[str], None] = "0003_phase_e_operations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SEATING_FLAG_COLUMNS: tuple[str, ...] = (
    "wheelchair",
    "elderly",
    "grandparent",
    "prefers_warm",
    "vip",
)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "guest_profiles" not in inspector.get_table_names():
        return

    existing_cols = {col["name"] for col in inspector.get_columns("guest_profiles")}
    missing = [col for col in _SEATING_FLAG_COLUMNS if col not in existing_cols]
    if not missing:
        return

    with op.batch_alter_table("guest_profiles") as batch_op:
        for col in missing:
            batch_op.add_column(
                sa.Column(col, sa.Boolean(), nullable=False, server_default=sa.false())
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "guest_profiles" not in inspector.get_table_names():
        return

    existing_cols = {col["name"] for col in inspector.get_columns("guest_profiles")}
    present = [col for col in reversed(_SEATING_FLAG_COLUMNS) if col in existing_cols]
    if not present:
        return

    with op.batch_alter_table("guest_profiles") as batch_op:
        for col in present:
            batch_op.drop_column(col)
