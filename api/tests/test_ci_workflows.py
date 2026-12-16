import pathlib

import yaml

ROOT = pathlib.Path(__file__).parent.parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"


def _load(filename: str) -> dict:
    path = WORKFLOWS / filename
    assert path.exists(), f"{filename} not found in .github/workflows/"
    with open(path) as f:
        return yaml.safe_load(f)


def test_workflows_are_valid_yaml():
    for name in ("ci.yml", "docker-build.yml"):
        data = _load(name)
        assert isinstance(data, dict), f"{name} did not parse to a dict"
        assert "jobs" in data, f"{name} has no 'jobs' key"


def test_ci_has_test_api_job():
    data = _load("ci.yml")
    jobs = data.get("jobs", {})
    assert "test-api" in jobs, "ci.yml must include job 'test-api' that runs pytest in api/"


def test_ci_has_test_frontend_job():
    data = _load("ci.yml")
    jobs = data.get("jobs", {})
    assert "test-frontend" in jobs, "ci.yml must include job 'test-frontend'"


def test_ci_triggers_on_main_and_feature_branches():
    data = _load("ci.yml")
    # PyYAML 5+ parses bare `on:` as boolean True (YAML 1.1 compat)
    triggers = data.get(True, data.get("on", {}))
    branches = triggers.get("push", {}).get("branches", [])
    assert "main" in branches, "ci.yml push trigger must include 'main'"
    has_feature = any("feat" in b for b in branches)
    assert has_feature, "ci.yml push trigger must include feature/* or feat/**"


def test_docker_build_has_three_build_jobs():
    data = _load("docker-build.yml")
    jobs = data.get("jobs", {})
    build_jobs = [k for k in jobs if k.startswith("build-")]
    assert len(build_jobs) == 3, (
        f"docker-build.yml must define three build jobs (api, frontend, mcp-server), got: {build_jobs}"
    )
    assert "build-api" in jobs
    assert "build-frontend" in jobs
    assert "build-mcp-server" in jobs


def test_backlog_validation_job():
    data = _load("ci.yml")
    jobs = data.get("jobs", {})
    assert "backlog-validate" in jobs, (
        "ci.yml must include a job that validates backlog/ on every push"
    )
    steps = jobs["backlog-validate"].get("steps", [])
    run_commands = [s.get("run", "") for s in steps if isinstance(s, dict)]
    assert any("validate_yaml.py" in cmd and "backlog" in cmd for cmd in run_commands), (
        "backlog-validate job must run scripts/validate_yaml.py against backlog/"
    )


def test_docker_build_triggers_only_on_main():
    data = _load("docker-build.yml")
    triggers = data.get(True, data.get("on", {}))
    branches = triggers.get("push", {}).get("branches", [])
    assert branches == ["main"], (
        f"docker-build.yml should only trigger on push to main, got: {branches}"
    )
