"""
Bootstrap CLI — create the first admin agent directly in the database.

Usage:
    python scripts/create_admin.py --name @admin --role admin
    docker compose exec api python scripts/create_admin.py --name @admin --role po
"""
import argparse
import asyncio
import hashlib
import os
import secrets
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from dotenv import load_dotenv

load_dotenv()

_raw_url = os.getenv("DB_URL", "postgresql+asyncpg://scrumboard:scrumboard_pass@localhost:5432/scrumboard")
DB_URL = (
    _raw_url
    .replace("postgresql+psycopg2://", "postgresql+asyncpg://")
    .replace("postgresql://", "postgresql+asyncpg://")
)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def _create(name: str, role: str) -> str:
    from sqlalchemy import text

    engine = create_async_engine(DB_URL, echo=False)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    raw_token = secrets.token_hex(32)

    async with Session() as db:
        result = await db.execute(
            text(
                "INSERT INTO agents (name, role_scrum, token_hash, is_admin) "
                "VALUES (:name, :role, :hash, TRUE) RETURNING id"
            ),
            {"name": name, "role": role, "hash": _hash(raw_token)},
        )
        agent_id = result.scalar_one()
        await db.commit()

    await engine.dispose()
    print(f"Admin agent created: id={agent_id} name={name} role={role}")
    print(f"Token: {raw_token}")
    return raw_token


def main() -> None:
    parser = argparse.ArgumentParser(description="Create an admin agent in the ScrumBoard-AI database.")
    parser.add_argument("--name", required=True, help="Agent name (e.g. @admin)")
    parser.add_argument("--role", default="admin", help="Scrum role (default: admin)")
    args = parser.parse_args()
    asyncio.run(_create(args.name, args.role))


if __name__ == "__main__":
    main()
