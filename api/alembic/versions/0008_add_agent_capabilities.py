"""add capabilities JSONB column to agents table

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-29
"""
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("capabilities", JSONB, nullable=True, server_default="[]"))


def downgrade() -> None:
    op.drop_column("agents", "capabilities")
