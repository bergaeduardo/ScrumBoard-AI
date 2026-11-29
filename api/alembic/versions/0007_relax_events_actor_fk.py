"""relax events.actor_id foreign key to allow system/external actors

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-29
"""
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE events DROP CONSTRAINT IF EXISTS events_actor_id_fkey")


def downgrade() -> None:
    op.execute(
        "ALTER TABLE events ADD CONSTRAINT events_actor_id_fkey "
        "FOREIGN KEY (actor_id) REFERENCES users(id)"
    )
