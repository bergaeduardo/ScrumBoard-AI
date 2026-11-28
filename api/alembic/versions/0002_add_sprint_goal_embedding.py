"""add sprint goal_embedding

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-28
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE sprints ADD COLUMN IF NOT EXISTS goal_embedding vector(1536)")


def downgrade() -> None:
    op.execute("ALTER TABLE sprints DROP COLUMN IF EXISTS goal_embedding")
