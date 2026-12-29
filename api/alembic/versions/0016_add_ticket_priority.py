"""add priority to tickets (SCRUM-102: priority field on ticket creation)

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-29
"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tickets",
        sa.Column("priority", sa.String(10), nullable=True, server_default="medium"),
    )


def downgrade() -> None:
    op.drop_column("tickets", "priority")
