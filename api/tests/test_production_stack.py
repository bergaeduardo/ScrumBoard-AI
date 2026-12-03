import pathlib
import shutil
import subprocess

import pytest
import yaml

ROOT = pathlib.Path(__file__).parent.parent.parent


def test_nginx_proxies_api_and_frontend():
    nginx_conf = ROOT / "nginx" / "nginx.conf"
    assert nginx_conf.exists(), "nginx/nginx.conf not found"
    content = nginx_conf.read_text()
    assert "api:8000" in content, "nginx.conf must proxy /api/ to api:8000"
    assert "frontend:3000" in content, "nginx.conf must proxy / to frontend:3000"


def test_prod_compose_uses_images_not_build():
    prod_path = ROOT / "docker-compose.prod.yml"
    assert prod_path.exists(), "docker-compose.prod.yml not found"

    with open(prod_path) as f:
        config = yaml.safe_load(f)

    services = config.get("services", {})
    assert len(services) > 0, "docker-compose.prod.yml has no services"

    for name, svc in services.items():
        assert "build" not in svc, f"Service '{name}' has 'build:' in prod override — use 'image:' instead"
        assert "image" in svc, f"Service '{name}' is missing 'image:' in prod override"
        assert svc.get("restart") == "unless-stopped", (
            f"Service '{name}' must have 'restart: unless-stopped' in prod override"
        )


def test_gen_cert_script_produces_valid_cert(tmp_path):
    cert_script = ROOT / "scripts" / "gen_selfsigned_cert.sh"
    assert cert_script.exists(), "scripts/gen_selfsigned_cert.sh not found"

    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash not available")
    if shutil.which("openssl") is None:
        pytest.skip("openssl not available")

    result = subprocess.run(
        [bash, str(cert_script), str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, f"gen_selfsigned_cert.sh failed:\n{result.stderr}"

    cert_file = tmp_path / "cert.pem"
    key_file = tmp_path / "key.pem"
    assert cert_file.exists(), "cert.pem not generated"
    assert key_file.exists(), "key.pem not generated"

    # Verify cert won't expire for at least 364 days (checkend = seconds)
    check = subprocess.run(
        ["openssl", "x509", "-in", str(cert_file), "-noout", "-checkend", "31449600"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert check.returncode == 0, "Certificate expires before 364 days"


def test_compose_override_validates():
    if shutil.which("docker") is None:
        pytest.skip("docker not available")

    env_prod = ROOT / ".env.prod"
    created = not env_prod.exists()
    if created:
        env_prod.write_text(
            "POSTGRES_USER=test\nPOSTGRES_PASSWORD=test\nSECRET_KEY=test\nAGENT_TOKEN=test\n"
        )
    try:
        result = subprocess.run(
            [
                "docker", "compose",
                "-f", str(ROOT / "docker-compose.yml"),
                "-f", str(ROOT / "docker-compose.prod.yml"),
                "config", "--quiet",
            ],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=str(ROOT),
        )
        assert result.returncode == 0, f"docker compose config failed:\n{result.stderr}"
    finally:
        if created:
            env_prod.unlink(missing_ok=True)
