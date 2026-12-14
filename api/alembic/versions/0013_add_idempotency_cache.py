"""add idempotency_cache table and scope events idempotency key per actor

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-14
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "idempotency_cache",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("key", sa.String(length=100), nullable=False),
        sa.Column("actor", sa.String(length=255), nullable=False),
        sa.Column("endpoint", sa.String(length=255), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("response_body", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("key", "actor", "endpoint", name="uq_idempotency_scope"),
    )

    # La clave de idempotencia es por cliente. Con el UNIQUE global, el agente B
    # que repitiera la clave del agente A rompía al insertar el evento en lugar de
    # recibir su propia respuesta.
    op.drop_constraint("events_idempotency_key_key", "events", type_="unique")
    op.create_unique_constraint(
        "uq_events_key_actor", "events", ["idempotency_key", "actor_id"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_events_key_actor", "events", type_="unique")
    op.create_unique_constraint(
        "events_idempotency_key_key", "events", ["idempotency_key"]
    )
    op.drop_table("idempotency_cache")
