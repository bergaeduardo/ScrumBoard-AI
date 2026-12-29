from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Date,
    DateTime,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, nullable=False)
    kind = Column(String(10), nullable=False, default="human")
    role = Column(String(50))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class Agent(Base):
    __tablename__ = "agents"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer)
    name = Column(String(50), nullable=False)
    role_scrum = Column(String(10), nullable=False)
    token_hash = Column(String(255))
    max_budget_usd = Column(Numeric(10, 4))
    capabilities = Column(JSONB, default=list)
    is_admin = Column(Boolean, nullable=False, default=False, server_default="false")
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class Board(Base):
    __tablename__ = "boards"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    repo_path = Column(String(500))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class Sprint(Base):
    __tablename__ = "sprints"

    id = Column(Integer, primary_key=True)
    board_id = Column(Integer)
    goal = Column(Text)
    starts_at = Column(Date)
    ends_at = Column(Date)
    status = Column(String(20), default="planned")
    capacity_points = Column(Integer)
    budget_usd = Column(Numeric(10, 4))
    goal_embedding = Column(Vector(1536), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(String(30), primary_key=True)
    sprint_id = Column(Integer)
    type = Column(String(20), nullable=False)
    title = Column(String(255), nullable=False)
    body = Column(Text)
    estimate = Column(String(5))
    priority = Column(String(10), default="medium")
    status = Column(String(20), default="todo")
    assignee_id = Column(Integer)
    files_touched = Column(JSON, default=list)
    required_skills = Column(JSONB, default=list)
    branch_name = Column(String(200))
    pr_url = Column(String(500))
    commit_sha = Column(String(40))
    assigned_port = Column(Integer)
    acpx_session_id = Column(String(100))
    rework_count = Column(Integer, default=0)
    token_cost_usd = Column(Numeric(10, 4))
    embedding = Column(Vector(1536), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class AcceptanceCriterion(Base):
    __tablename__ = "acceptance_criteria"

    id = Column(Integer, primary_key=True)
    ticket_id = Column(String(30))
    description = Column(Text, nullable=False)
    runner = Column(String(20), nullable=False)
    target = Column(Text, nullable=False)
    passed = Column(Boolean)
    verified_by = Column(Integer)
    last_run_at = Column(DateTime(timezone=True))
    output_digest = Column(String(64))
    commit_sha_verified = Column(String(40))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class TicketDependency(Base):
    __tablename__ = "ticket_dependencies"

    ticket_id = Column(String(30), primary_key=True)
    depends_on_id = Column(String(30), primary_key=True)


class Webhook(Base):
    __tablename__ = "webhooks"

    id = Column(Integer, primary_key=True)
    url = Column(String(500), nullable=False)
    secret = Column(String(255), nullable=False)
    event_filter = Column(String(50), nullable=False, default="ticket.transitioned")
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"

    id = Column(Integer, primary_key=True)
    webhook_id = Column(Integer, nullable=False)
    event_type = Column(String(50), nullable=False)
    payload = Column(JSON, nullable=False)
    status = Column(String(20), nullable=False, default="pending")
    attempt_count = Column(Integer, default=0)
    last_error = Column(Text)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class GithubEvent(Base):
    __tablename__ = "github_events"

    id = Column(Integer, primary_key=True)
    delivery_id = Column(String(100), unique=True, nullable=False)
    event_type = Column(String(50), nullable=False)
    payload = Column(JSON, nullable=False)
    received_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class AuditEntry(Base):
    __tablename__ = "audit_entries"

    id = Column(Integer, primary_key=True)
    actor_id = Column(Integer, nullable=False)
    resource_type = Column(String(30), nullable=False)
    resource_id = Column(String(50), nullable=False)
    action = Column(String(50), nullable=False)
    payload = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class AgentAction(Base):
    __tablename__ = "agent_actions"

    id = Column(Integer, primary_key=True)
    agent_id = Column(Integer, nullable=False)
    action = Column(String(20), nullable=False)
    ticket_id = Column(String(30), nullable=False)
    occurred_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class Comment(Base):
    __tablename__ = "comments"

    id = Column(Integer, primary_key=True)
    ticket_id = Column(String(30))
    author_id = Column(Integer)
    body = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class Event(Base):
    __tablename__ = "events"
    # La clave de idempotencia es por cliente, no global: dos agentes distintos
    # pueden elegir la misma cadena sin que uno bloquee al otro. actor_id es NULL
    # para humanos (usan actor_sub); NULLS NOT DISTINCT hace que NULL cuente como
    # igual a NULL en esta constraint, así que dos humanos distintos (actor_sub
    # distinto) no colisionan entre sí, pero el mismo humano reusando la clave sí.
    __table_args__ = (
        UniqueConstraint(
            "idempotency_key", "actor_id", "actor_sub",
            name="uq_events_key_actor_sub",
            postgresql_nulls_not_distinct=True,
        ),
    )

    id = Column(Integer, primary_key=True)
    idempotency_key = Column(String(100), nullable=False)
    type = Column(String(50), nullable=False)
    actor_id = Column(Integer)
    actor_sub = Column(String(255))
    ticket_id = Column(String(30))
    payload = Column(JSON)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class IdempotencyCache(Base):
    """Respuesta ya emitida para una (clave, actor, método+ruta).

    En memoria la caché se perdía al reiniciar, no se compartía entre workers y
    estaba indexada solo por la clave: otro agente que repitiera la clave recibía
    la respuesta ajena.
    """

    __tablename__ = "idempotency_cache"
    __table_args__ = (
        UniqueConstraint("key", "actor", "endpoint", name="uq_idempotency_scope"),
    )

    id = Column(Integer, primary_key=True)
    key = Column(String(100), nullable=False)
    actor = Column(String(255), nullable=False)
    endpoint = Column(String(255), nullable=False)
    status_code = Column(Integer, nullable=False)
    response_body = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
