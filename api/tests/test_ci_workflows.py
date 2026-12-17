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


def test_frontend_build_and_e2e_jobs():
    data = _load("ci.yml")
    jobs = data.get("jobs", {})

    frontend_steps = jobs["test-frontend"].get("steps", [])
    frontend_run_cmds = [s.get("run", "") for s in frontend_steps if isinstance(s, dict)]
    assert any("npm run build" in cmd for cmd in frontend_run_cmds), (
        "test-frontend job must run 'npm run build' (next build)"
    )

    assert "e2e" in jobs, "ci.yml must include an e2e job"
    e2e_steps = jobs["e2e"].get("steps", [])
    e2e_run_cmds = [s.get("run", "") for s in e2e_steps if isinstance(s, dict)]
    assert any("docker compose" in cmd for cmd in e2e_run_cmds), (
        "e2e job must run against docker compose"
    )
    assert any("playwright test" in cmd for cmd in e2e_run_cmds), (
        "e2e job must run Playwright"
    )

    start_stack_step = next(
        (s for s in e2e_steps if isinstance(s, dict) and "docker compose up" in s.get("run", "")),
        None,
    )
    assert start_stack_step is not None, "e2e job must start the stack via docker compose up"
    assert str(start_stack_step.get("env", {}).get("SKIP_AUTH")) == "false", (
        "e2e job must run with SKIP_AUTH=false (real auth), not the SKIP_AUTH shortcut"
    )


def test_coverage_gate():
    data = _load("ci.yml")
    jobs = data.get("jobs", {})
    steps = jobs["test-api"].get("steps", [])
    pytest_step = next(
        (s for s in steps if isinstance(s, dict) and "pytest" in s.get("run", "")),
        None,
    )
    assert pytest_step is not None, "test-api job must have a step running pytest"
    cmd = pytest_step["run"]
    assert "--cov=app.domain" in cmd and "--cov=app.usecases" in cmd, (
        "test-api pytest step must measure coverage of app.domain and app.usecases"
    )
    assert "--cov-fail-under=85" in cmd, (
        "test-api pytest step must fail the build if coverage drops below 85%"
    )


def test_all_images_and_audits():
    data = _load("ci.yml")
    jobs = data.get("jobs", {})

    docker_build_steps = jobs["docker-build"].get("steps", [])
    docker_run_cmds = " ".join(s.get("run", "") for s in docker_build_steps if isinstance(s, dict))
    for image in ("api/", "frontend/", "mcp-server/"):
        assert image in docker_run_cmds, f"docker-build job must build the {image} image"

    assert "dependency-audit" in jobs, "ci.yml must include a dependency-audit job"
    audit_steps = jobs["dependency-audit"].get("steps", [])
    audit_run_cmds = " ".join(s.get("run", "") for s in audit_steps if isinstance(s, dict))
    assert "pip-audit" in audit_run_cmds, "dependency-audit job must run pip-audit"
    assert "npm audit" in audit_run_cmds, "dependency-audit job must run npm audit"

    dependabot_path = ROOT / ".github" / "dependabot.yml"
    assert dependabot_path.exists(), "Dependabot must be configured at .github/dependabot.yml"
    with open(dependabot_path) as f:
        dependabot_config = yaml.safe_load(f)
    ecosystems = {u["package-ecosystem"] for u in dependabot_config.get("updates", [])}
    assert {"pip", "npm", "docker", "github-actions"} <= ecosystems, (
        f"dependabot.yml must cover pip, npm, docker and github-actions, got: {ecosystems}"
    )


def test_docker_build_triggers_only_on_main():
    data = _load("docker-build.yml")
    triggers = data.get(True, data.get("on", {}))
    branches = triggers.get("push", {}).get("branches", [])
    assert branches == ["main"], (
        f"docker-build.yml should only trigger on push to main, got: {branches}"
    )
