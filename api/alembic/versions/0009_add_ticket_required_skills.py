"""add required_skills JSONB column to tickets table

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-29
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tickets", sa.Column("required_skills", JSONB, nullable=True, server_default="[]"))


def downgrade() -> None:
    op.drop_column("tickets", "required_skills")
