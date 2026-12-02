"""SCRUM-073 regression tests — real subprocess execution via tmp_path."""
import pytest

from app.adapters.criterion_executor import execute

pytestmark = pytest.mark.no_db  # exclude from conftest Postgres autouse


def test_execute_real_passing_test(tmp_path):
    test_file = tmp_path / "test_always_pass.py"
    test_file.write_text("def test_always_pass():\n    assert True\n")
    result = execute("pytest", "test_always_pass.py", cwd=str(tmp_path))
    assert result.passed is True, f"Expected passed=True but got False.\nOutput:\n{result.output}"


def test_execute_real_failing_test(tmp_path):
    test_file = tmp_path / "test_always_fail.py"
    test_file.write_text('def test_always_fail():\n    assert False, "this should fail"\n')
    result = execute("pytest", "test_always_fail.py", cwd=str(tmp_path))
    assert result.passed is False, f"Expected passed=False but got True.\nOutput:\n{result.output}"
