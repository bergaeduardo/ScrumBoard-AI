"""add cancelled status to tickets

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-10
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # tickets.status is a VARCHAR(20) with no CHECK constraint, so the
    # 'cancelled' value is accepted without a DDL change.  This migration
    # records the intent and keeps the revision chain intact.
    op.execute(
        "COMMENT ON COLUMN tickets.status IS "
        "'Valid values: todo, in_progress, in_review, approved, done, blocked, cancelled'"
    )


def downgrade() -> None:
    op.execute(
        "COMMENT ON COLUMN tickets.status IS "
        "'Valid values: todo, in_progress, in_review, approved, done, blocked'"
    )
