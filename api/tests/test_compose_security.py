"""Tests for SCRUM-081: secure-by-default compose and controlled embeddings fallback."""
import pathlib

import pytest
import yaml

from app.main import lifespan, app
from app.adapters import embeddings as embed_adapter
from app.usecases import ticket_search

ROOT = pathlib.Path(__file__).parent.parent.parent


def _load_compose(filename: str) -> dict:
    path = ROOT / filename
    assert path.exists(), f"{filename} not found at repo root"
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def test_db_and_redis_not_public():
    data = _load_compose("docker-compose.yml")
    services = data["services"]

    for name in ("postgres", "redis"):
        ports = services[name].get("ports", [])
        assert ports, f"{name} must publish a port to run the dev stack"
        for mapping in ports:
            host_part = str(mapping).rsplit(":", 1)[0]
            assert host_part.startswith("127.0.0.1"), (
                f"{name} port {mapping!r} in docker-compose.yml must bind to 127.0.0.1, "
                f"not all interfaces"
            )

    prod_data = _load_compose("docker-compose.prod.yml")
    prod_services = prod_data["services"]
    for name in ("postgres", "redis"):
        assert "ports" not in prod_services[name], (
            f"{name} must not publish any port to the host in docker-compose.prod.yml"
        )


def _prod_env(monkeypatch, **overrides):
    env = {
        "APP_ENV": "production",
        "SKIP_AUTH": "false",
        "JWKS_URL": "https://example.com/jwks",
        "BETTER_AUTH_ISSUER": "https://example.com",
        "BETTER_AUTH_AUDIENCE": "scrum-board-api",
        "SECRET_KEY": "a" * 32,
        "POSTGRES_PASSWORD": "a_real_random_password",
    }
    env.update(overrides)
    for key, value in env.items():
        monkeypatch.setenv(key, value)


@pytest.mark.parametrize(
    "override",
    [
        {"SECRET_KEY": ""},
        {"SECRET_KEY": "dev_secret"},
        {"SECRET_KEY": "CHANGE_ME_at_least_32_random_chars"},
        {"POSTGRES_PASSWORD": ""},
        {"POSTGRES_PASSWORD": "scrumboard_pass"},
        {"POSTGRES_PASSWORD": "postgres"},
        {"POSTGRES_PASSWORD": "CHANGE_ME_strong_password_here"},
    ],
)
async def test_prod_rejects_default_secrets(monkeypatch, override):
    _prod_env(monkeypatch, **override)
    with pytest.raises(RuntimeError):
        async with lifespan(app):
            pass


async def test_prod_accepts_real_secrets(monkeypatch):
    _prod_env(monkeypatch)
    async with lifespan(app):
        pass


def test_embeddings_profile_declared_optional():
    data = _load_compose("docker-compose.yml")
    services = data["services"]
    assert "ollama" in services, (
        "docker-compose.yml must define an 'ollama' service for in-stack embeddings"
    )
    assert services["ollama"].get("profiles"), (
        "the 'ollama' service must be behind a compose profile (opt-in, not started by default)"
    )


async def test_embeddings_profile_and_fallback(monkeypatch):
    monkeypatch.setattr(embed_adapter, "_EMBED_URL", "http://127.0.0.1:1/unreachable")

    class _FakeScalars:
        def all(self):
            return []

    class _FakeResult:
        def scalars(self):
            return _FakeScalars()

    class _FakeDB:
        async def execute(self, *_args, **_kwargs):
            return _FakeResult()

    result = await ticket_search.search_tickets(_FakeDB(), "anything", top_n=5)
    assert result == [], "search_tickets must degrade to the SQL fallback, not raise"
