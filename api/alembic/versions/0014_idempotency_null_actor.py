"""protect human actors against idempotency-key replay (NULLS NOT DISTINCT)

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-14
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # events.actor_id is NULL for every human actor (humans carry actor_sub
    # instead), and a standard UNIQUE constraint never treats two NULLs as
    # equal: two different humans — or the same human twice — could reuse an
    # idempotency key without the DB ever rejecting it. NULLS NOT DISTINCT
    # (Postgres 15+) makes NULL compare equal to NULL for this constraint, so
    # (key, NULL, 'alice-sub') now collides with a repeat of itself, while
    # still not colliding with (key, NULL, 'bob-sub').
    op.drop_constraint("uq_events_key_actor", "events", type_="unique")
    op.execute(
        "ALTER TABLE events ADD CONSTRAINT uq_events_key_actor_sub "
        "UNIQUE NULLS NOT DISTINCT (idempotency_key, actor_id, actor_sub)"
    )


def downgrade() -> None:
    op.drop_constraint("uq_events_key_actor_sub", "events", type_="unique")
    op.create_unique_constraint(
        "uq_events_key_actor", "events", ["idempotency_key", "actor_id"]
    )
