#!/usr/bin/env python3
"""Seed a ticket YAML file into PostgreSQL.

Usage: python scripts/seed.py <path_to_yaml>
Prints the inserted row id on success.
"""
import json
import os
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("pyyaml not installed. Run: pip install pyyaml", file=sys.stderr)
    sys.exit(1)

try:
    from dotenv import load_dotenv
except ImportError:
    print("python-dotenv not installed. Run: pip install python-dotenv", file=sys.stderr)
    sys.exit(1)

try:
    import psycopg2
except ImportError:
    print("psycopg2-binary not installed. Run: pip install psycopg2-binary", file=sys.stderr)
    sys.exit(1)

REPO_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(Path(__file__).parent))
from validate_yaml import validate  # noqa: E402

DEFAULT_DB_URL = "postgresql://scrumboard:scrumboard_pass@localhost:5432/scrumboard"

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS tickets (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    type TEXT NOT NULL,
    phase INTEGER NOT NULL,
    estimate TEXT NOT NULL,
    assignee TEXT NOT NULL,
    depends_on JSONB NOT NULL DEFAULT '[]',
    files_touched JSONB NOT NULL DEFAULT '[]',
    acceptance_criteria JSONB NOT NULL DEFAULT '[]'
);
"""

INSERT_SQL = """
INSERT INTO tickets (id, title, type, phase, estimate, assignee, depends_on, files_touched, acceptance_criteria)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (id) DO UPDATE SET
    title = EXCLUDED.title,
    type = EXCLUDED.type,
    phase = EXCLUDED.phase,
    estimate = EXCLUDED.estimate,
    assignee = EXCLUDED.assignee,
    depends_on = EXCLUDED.depends_on,
    files_touched = EXCLUDED.files_touched,
    acceptance_criteria = EXCLUDED.acceptance_criteria
RETURNING id;
"""


def get_db_url() -> str:
    env_file = REPO_ROOT / ".env"
    if env_file.exists():
        load_dotenv(env_file)
    else:
        load_dotenv()

    raw = os.getenv("DB_URL", DEFAULT_DB_URL)
    # Strip SQLAlchemy async driver suffix incompatible with psycopg2
    return raw.replace("postgresql+asyncpg://", "postgresql://")


def seed(yaml_path: str) -> str:
    errors = validate(yaml_path)
    if errors:
        for msg in errors:
            print(msg, file=sys.stderr)
        sys.exit(1)

    with open(yaml_path, encoding="utf-8") as f:
        data = yaml.safe_load(f)

    db_url = get_db_url()
    conn = psycopg2.connect(db_url)
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(CREATE_TABLE_SQL)
                cur.execute(
                    INSERT_SQL,
                    (
                        data["id"],
                        data["title"],
                        data["type"],
                        data["phase"],
                        data["estimate"],
                        data["assignee"],
                        json.dumps(data.get("depends_on", [])),
                        json.dumps(data.get("files_touched", [])),
                        json.dumps(data.get("acceptance_criteria", [])),
                    ),
                )
                row_id = cur.fetchone()[0]
    finally:
        conn.close()

    print(row_id)
    return row_id


def main() -> None:
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <path_to_yaml>", file=sys.stderr)
        sys.exit(1)

    seed(sys.argv[1])


if __name__ == "__main__":
    main()
