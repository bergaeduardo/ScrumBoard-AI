"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-11-26
"""
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.execute("""
        CREATE TABLE users (
            id SERIAL PRIMARY KEY,
            email VARCHAR(255) UNIQUE NOT NULL,
            kind VARCHAR(10) NOT NULL DEFAULT 'human',
            role VARCHAR(50),
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        )
    """)

    op.execute("""
        CREATE TABLE agents (
            id SERIAL PRIMARY KEY,
            user_id INTEGER REFERENCES users(id),
            name VARCHAR(50) NOT NULL,
            role_scrum VARCHAR(10) NOT NULL,
            token_hash VARCHAR(255),
            max_budget_usd NUMERIC(10,4),
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        )
    """)

    op.execute("""
        CREATE TABLE boards (
            id SERIAL PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            repo_path VARCHAR(500),
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        )
    """)

    op.execute("""
        CREATE TABLE sprints (
            id SERIAL PRIMARY KEY,
            board_id INTEGER REFERENCES boards(id),
            goal TEXT,
            starts_at DATE,
            ends_at DATE,
            status VARCHAR(20) DEFAULT 'planned',
            capacity_points INTEGER,
            budget_usd NUMERIC(10,4),
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        )
    """)

    op.execute("""
        CREATE TABLE tickets (
            id VARCHAR(30) PRIMARY KEY,
            sprint_id INTEGER REFERENCES sprints(id),
            type VARCHAR(20) NOT NULL,
            title VARCHAR(255) NOT NULL,
            body TEXT,
            estimate VARCHAR(5),
            status VARCHAR(20) DEFAULT 'todo',
            assignee_id INTEGER REFERENCES agents(id),
            files_touched JSONB DEFAULT '[]',
            branch_name VARCHAR(200),
            pr_url VARCHAR(500),
            commit_sha VARCHAR(40),
            acpx_session_id VARCHAR(100),
            rework_count INTEGER DEFAULT 0,
            token_cost_usd NUMERIC(10,4),
            embedding vector(1536),
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        )
    """)

    op.execute("""
        CREATE TABLE acceptance_criteria (
            id SERIAL PRIMARY KEY,
            ticket_id VARCHAR(30) REFERENCES tickets(id),
            description TEXT NOT NULL,
            runner VARCHAR(20) NOT NULL,
            target TEXT NOT NULL,
            passed BOOLEAN,
            verified_by INTEGER REFERENCES agents(id),
            last_run_at TIMESTAMP WITH TIME ZONE,
            output_digest VARCHAR(64),
            commit_sha_verified VARCHAR(40),
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        )
    """)

    op.execute("""
        CREATE TABLE ticket_dependencies (
            ticket_id VARCHAR(30) REFERENCES tickets(id),
            depends_on_id VARCHAR(30) REFERENCES tickets(id),
            PRIMARY KEY (ticket_id, depends_on_id)
        )
    """)

    op.execute("""
        CREATE TABLE comments (
            id SERIAL PRIMARY KEY,
            ticket_id VARCHAR(30) REFERENCES tickets(id),
            author_id INTEGER REFERENCES users(id),
            body TEXT NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        )
    """)

    op.execute("""
        CREATE TABLE events (
            id SERIAL PRIMARY KEY,
            idempotency_key VARCHAR(100) UNIQUE NOT NULL,
            type VARCHAR(50) NOT NULL,
            actor_id INTEGER REFERENCES users(id),
            ticket_id VARCHAR(30) REFERENCES tickets(id),
            payload JSONB,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS events")
    op.execute("DROP TABLE IF EXISTS comments")
    op.execute("DROP TABLE IF EXISTS ticket_dependencies")
    op.execute("DROP TABLE IF EXISTS acceptance_criteria")
    op.execute("DROP TABLE IF EXISTS tickets")
    op.execute("DROP TABLE IF EXISTS sprints")
    op.execute("DROP TABLE IF EXISTS boards")
    op.execute("DROP TABLE IF EXISTS agents")
    op.execute("DROP TABLE IF EXISTS users")
    op.execute("DROP EXTENSION IF EXISTS vector")
