"""Tests for validate_yaml.py and seed.py (SCRUM-002)."""
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
VALIDATE = REPO_ROOT / "scripts" / "validate_yaml.py"
SEED = REPO_ROOT / "scripts" / "seed.py"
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
        import psycopg2  # noqa: PLC0415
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
