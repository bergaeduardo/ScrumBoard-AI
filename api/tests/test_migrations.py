import os
import subprocess
from pathlib import Path

import psycopg2

_DB_URL_RAW = os.environ.get("DATABASE_URL") or os.environ.get(
    "DB_URL",
    "postgresql+psycopg2://scrumboard:scrumboard_pass@localhost:5432/scrumboard",
)

# psycopg2 wants a plain postgresql:// URL (no driver suffix)
DB_URL = (
    _DB_URL_RAW.replace("postgresql+asyncpg://", "postgresql://")
    .replace("postgresql+psycopg2://", "postgresql://")
)

ALEMBIC_DIR = Path(__file__).resolve().parents[1]   # api/
REPO_ROOT = ALEMBIC_DIR.parent                       # project root

APP_TABLES = [
    "users",
    "agents",
    "boards",
    "sprints",
    "tickets",
    "acceptance_criteria",
    "ticket_dependencies",
    "comments",
    "events",
    # Added by later migrations
    "webhooks",
    "webhook_deliveries",
    "agent_actions",
    "audit_entries",
    "github_events",
    "idempotency_cache",
]


def _drop_app_tables() -> None:
    conn = psycopg2.connect(DB_URL)
    conn.autocommit = True
    with conn.cursor() as cur:
        for table in reversed(APP_TABLES):
            cur.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
        cur.execute("DROP TABLE IF EXISTS alembic_version")
        cur.execute("DROP EXTENSION IF EXISTS vector CASCADE")
    conn.close()


def _run_alembic(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["python", "-m", "alembic", *args],
        cwd=str(ALEMBIC_DIR),
        capture_output=True,
        text=True,
    )


def test_upgrade_head_clean_db():
    _drop_app_tables()
    result = _run_alembic("upgrade", "head")
    assert result.returncode == 0, f"alembic upgrade head failed:\n{result.stderr}"


def test_all_section3_tables_exist():
    conn = psycopg2.connect(DB_URL)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public'"
        )
        existing = {row[0] for row in cur.fetchall()}
    conn.close()

    missing = [t for t in APP_TABLES if t not in existing]
    assert not missing, f"Tables missing after upgrade head: {missing}"


def test_downgrade_base_leaves_empty_schema():
    result = _run_alembic("downgrade", "base")
    assert result.returncode == 0, f"alembic downgrade base failed:\n{result.stderr}"

    conn = psycopg2.connect(DB_URL)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public'"
        )
        remaining = {row[0] for row in cur.fetchall()}
    conn.close()

    leftover = remaining.intersection(set(APP_TABLES))
    assert not leftover, f"Tables still present after downgrade base: {leftover}"

    # Restore schema so subsequent tests can run
    _run_alembic("upgrade", "head")


def test_ci_yml_has_required_jobs():
    ci_path = REPO_ROOT / ".github" / "workflows" / "ci.yml"
    assert ci_path.exists(), f"CI workflow file not found: {ci_path}"
    content = ci_path.read_text()
    for job in ("lint", "pytest", "yaml-validate", "docker-build"):
        assert job in content, f"Required job '{job}' not found in ci.yml"
