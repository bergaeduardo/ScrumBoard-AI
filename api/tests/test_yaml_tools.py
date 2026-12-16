"""Tests for validate_yaml.py and seed.py (SCRUM-002, SCRUM-079)."""
import json
import subprocess
import sys
import textwrap
from pathlib import Path

import jsonschema
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
VALIDATE = REPO_ROOT / "scripts" / "validate_yaml.py"
SEED = REPO_ROOT / "scripts" / "seed.py"
BACKLOG_DIR = REPO_ROOT / "backlog"
SCHEMA_PATH = REPO_ROOT / "docs" / "ticket-schema.json"
DEFAULT_DB_URL = "postgresql://scrumboard:scrumboard_pass@localhost:5432/scrumboard"

VALID_YAML = textwrap.dedent("""\
    id: SCRUM-999
    title: "Test ticket for CI"
    type: feature
    phase: 0
    estimate: S
    assignee: testuser
    depends_on: []
    files_touched:
      - scripts/validate_yaml.py
    acceptance_criteria:
      - desc: "All tests pass"
        runner: pytest
        target: "api/tests/test_yaml_tools.py"
""")

MISSING_AC_YAML = textwrap.dedent("""\
    id: SCRUM-998
    title: "Ticket without AC"
    type: bug
    phase: 1
    estimate: M
    assignee: testuser
    depends_on: []
    files_touched:
      - scripts/seed.py
""")

SHELL_OP_YAML = textwrap.dedent("""\
    id: SCRUM-997
    title: "Ticket with shell operator in target"
    type: chore
    phase: 0
    estimate: S
    assignee: testuser
    depends_on: []
    files_touched:
      - scripts/validate_yaml.py
    acceptance_criteria:
      - desc: "Dangerous target"
        runner: pytest
        target: "pytest && rm -rf /"
""")


def _write_tmp(tmp_path: Path, name: str, content: str) -> Path:
    p = tmp_path / name
    p.write_text(content, encoding="utf-8")
    return p


def _run(script: Path, yaml_file: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(script), str(yaml_file)],
        capture_output=True,
        text=True,
    )


def _postgres_available() -> bool:
    try:
        import psycopg2
        conn = psycopg2.connect(DEFAULT_DB_URL, connect_timeout=3)
        conn.close()
        return True
    except Exception:
        return False


def test_valid_ticket_passes_schema(tmp_path: Path) -> None:
    yaml_file = _write_tmp(tmp_path, "valid.yaml", VALID_YAML)
    result = _run(VALIDATE, yaml_file)
    assert result.returncode == 0, f"Expected exit 0 but got {result.returncode}.\nstderr: {result.stderr}"


def test_missing_ac_rejected(tmp_path: Path) -> None:
    yaml_file = _write_tmp(tmp_path, "missing_ac.yaml", MISSING_AC_YAML)
    result = _run(VALIDATE, yaml_file)
    assert result.returncode == 1, f"Expected exit 1 but got {result.returncode}"
    assert result.stderr.strip(), "Expected descriptive error on stderr"
    assert "acceptance_criteria" in result.stderr.lower(), (
        f"Expected 'acceptance_criteria' in stderr.\nstderr: {result.stderr}"
    )


def test_shell_operator_in_target_rejected(tmp_path: Path) -> None:
    yaml_file = _write_tmp(tmp_path, "shell_op.yaml", SHELL_OP_YAML)
    result = _run(VALIDATE, yaml_file)
    assert result.returncode == 1, f"Expected exit 1 but got {result.returncode}"
    assert result.stderr.strip(), "Expected error message on stderr"


def test_all_backlog_valid() -> None:
    """validate_yaml.py accepts a directory and every backlog/*.yaml passes the schema."""
    result = _run(VALIDATE, BACKLOG_DIR)
    assert result.returncode == 0, (
        f"Expected all backlog/*.yaml to be valid.\nstdout: {result.stdout}\nstderr: {result.stderr}"
    )


def test_schema_rejects_shell_operators() -> None:
    """The JSON Schema itself (not just validate_yaml.py's own check) rejects shell
    operators in acceptance_criteria[].target."""
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    criterion_schema = schema["definitions"]["criterion"]
    validator = jsonschema.Draft7Validator(criterion_schema)

    for dangerous_target in (
        "pytest && rm -rf /",
        "pytest; rm -rf /",
        "pytest | sh",
        "pytest $(whoami)",
    ):
        criterion = {"desc": "x", "runner": "pytest", "target": dangerous_target}
        errors = list(validator.iter_errors(criterion))
        assert errors, f"Schema should reject target={dangerous_target!r} but it validated"

    safe_criterion = {
        "desc": "x",
        "runner": "pytest",
        "target": "api/tests/test_yaml_tools.py::test_all_backlog_valid",
    }
    assert not list(validator.iter_errors(safe_criterion)), "Schema rejected a safe target"


@pytest.mark.skipif(not _postgres_available(), reason="PostgreSQL not available")
def test_seed_inserts_ticket_to_db(tmp_path: Path) -> None:
    yaml_file = _write_tmp(tmp_path, "seed_valid.yaml", VALID_YAML)
    result = _run(SEED, yaml_file)
    assert result.returncode == 0, (
        f"seed.py exited {result.returncode}.\nstdout: {result.stdout}\nstderr: {result.stderr}"
    )
    row_id = result.stdout.strip()
    assert row_id, "Expected seed.py to print the inserted row id"
    assert row_id == "SCRUM-999", f"Expected row id 'SCRUM-999', got {row_id!r}"
