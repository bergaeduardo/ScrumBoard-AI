import json
import pathlib
import shutil
import subprocess
import sys
import tomllib

import pytest
import yaml

ROOT = pathlib.Path(__file__).parent.parent.parent


def test_stdio_initialize_roundtrip():
    transport_path = pathlib.Path(__file__).parent.parent / "transport.py"
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "0.1.0"},
        },
    }
    result = subprocess.run(
        [sys.executable, str(transport_path)],
        input=json.dumps(request) + "\n",
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0
    response = json.loads(result.stdout.strip())
    assert response["jsonrpc"] == "2.0"
    assert response["id"] == 1
    assert "result" in response
    assert response["result"]["protocolVersion"] == "2024-11-05"
    assert "serverInfo" in response["result"]
    assert "tools" in response["result"]["capabilities"]


def test_dockerfile_builds():
    if shutil.which("docker") is None:
        pytest.skip("Docker not available")
    mcp_dir = pathlib.Path(__file__).parent.parent
    result = subprocess.run(
        ["docker", "build", "-t", "scrumboard-mcp-test:smoke", str(mcp_dir)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, f"docker build failed:\n{result.stderr}"


def test_docker_compose_includes_mcp_service():
    compose_path = ROOT / "docker-compose.yml"
    with open(compose_path) as f:
        config = yaml.safe_load(f)

    services = config.get("services", {})
    assert "mcp-server" in services, "mcp-server service missing from docker-compose.yml"

    mcp = services["mcp-server"]
    depends = mcp.get("depends_on", {})
    # depends_on can be a list or a dict
    if isinstance(depends, dict):
        assert "api" in depends, "mcp-server depends_on must include api"
    else:
        assert "api" in depends, "mcp-server depends_on must include api"

    env = mcp.get("environment", {})
    env_str = str(env)
    assert "AGENT_TOKEN" in env_str, "AGENT_TOKEN must be referenced in mcp-server environment"


def test_ci_includes_mcp_smoke_job():
    ci_path = ROOT / ".github" / "workflows" / "ci.yml"
    with open(ci_path) as f:
        config = yaml.safe_load(f)

    jobs = config.get("jobs", {})
    assert "mcp-server-smoke" in jobs, "mcp-server-smoke job missing from ci.yml"

    smoke_job = jobs["mcp-server-smoke"]
    steps_text = str(smoke_job.get("steps", []))
    assert "mcp-server" in steps_text, "mcp-server-smoke job must reference mcp-server"
    assert "pytest" in steps_text, "mcp-server-smoke job must run pytest"
    assert "tests" in steps_text, "mcp-server-smoke job must target tests/"


def test_runtime_deps_clean():
    """SCRUM-083: pytest/pytest-asyncio/respx are test-only and must not ship
    in the runtime dependency list; prometheus-client (imported by metrics.py)
    must be declared, not just installed ad hoc in CI/Dockerfile."""
    pyproject_path = pathlib.Path(__file__).parent.parent / "pyproject.toml"
    with open(pyproject_path, "rb") as f:
        config = tomllib.load(f)

    runtime_deps = config["project"]["dependencies"]
    runtime_names = {dep.split(">=")[0].split("==")[0].strip() for dep in runtime_deps}

    test_only = {"pytest", "pytest-asyncio", "respx"}
    leaked = test_only & runtime_names
    assert not leaked, f"test-only deps leaked into runtime dependencies: {leaked}"

    assert "prometheus-client" in runtime_names, (
        "prometheus-client is imported by metrics.py and must be a declared runtime dependency"
    )

    dev_deps = config["project"]["optional-dependencies"]["dev"]
    dev_names = {dep.split(">=")[0].split("==")[0].strip() for dep in dev_deps}
    assert test_only <= dev_names, (
        f"test-only deps must be declared under [project.optional-dependencies].dev: "
        f"missing {test_only - dev_names}"
    )
