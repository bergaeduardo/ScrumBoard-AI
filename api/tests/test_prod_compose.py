"""SCRUM-056: production compose and config validation."""
import subprocess
import pathlib
import pytest

ROOT = pathlib.Path(__file__).parent.parent.parent


def test_prod_compose_valid(tmp_path):
    env_prod = ROOT / ".env.prod"
    created = not env_prod.exists()
    if created:
        env_prod.write_text(
            "POSTGRES_USER=test\nPOSTGRES_PASSWORD=test\nSECRET_KEY=test\nAGENT_TOKEN=test\n"
        )
    try:
        result = subprocess.run(
            ["docker", "compose", "-f", "docker-compose.prod.yml", "config", "--quiet"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr
    finally:
        if created:
            env_prod.unlink(missing_ok=True)


def test_no_skip_auth_in_prod():
    content = (ROOT / "docker-compose.prod.yml").read_text()
    assert "SKIP_AUTH" not in content or "SKIP_AUTH: \"false\"" in content or "SKIP_AUTH: 'false'" in content, (
        "docker-compose.prod.yml must not set SKIP_AUTH=true"
    )


def test_env_prod_example_has_required_vars():
    content = (ROOT / ".env.prod.example").read_text()
    for var in ("SECRET_KEY", "AGENT_TOKEN", "POSTGRES_PASSWORD"):
        assert var in content, f".env.prod.example is missing {var}"


def test_nginx_prod_has_tls():
    content = (ROOT / "nginx" / "nginx.prod.conf").read_text()
    assert "ssl_certificate" in content, "nginx.prod.conf must have ssl_certificate directive"
