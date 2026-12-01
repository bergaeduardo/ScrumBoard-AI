"""SCRUM-068: docker-compose profiles dev/prod separation"""
import os
import pathlib

REPO_ROOT = pathlib.Path(__file__).parent.parent.parent


def test_dev_compose_exists():
    dev_file = REPO_ROOT / "docker-compose.dev.yml"
    assert dev_file.exists(), "docker-compose.dev.yml must exist"
    content = dev_file.read_text()
    assert "SKIP_AUTH" in content, "dev compose must set SKIP_AUTH"
    assert "reload" in content or "dev" in content.lower(), "dev compose must enable hot-reload or dev mode"


def test_prod_compose_no_hardcoded_skip_auth():
    prod_file = REPO_ROOT / "docker-compose.yml"
    assert prod_file.exists(), "docker-compose.yml must exist"
    content = prod_file.read_text()
    assert 'SKIP_AUTH: "true"' not in content, "prod compose must not hardcode SKIP_AUTH=true"
    assert "SKIP_AUTH" in content, "prod compose should reference SKIP_AUTH env var"
