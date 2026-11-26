"""Tests for the secure criterion executor."""
import re

import pytest

from app.adapters.criterion_executor import CriterionResult, ForbiddenRunnerError, execute


def test_pytest_runner_pass():
    result = execute("pytest", "tests/test_agents_md.py::test_all_four_roles_defined")
    assert isinstance(result, CriterionResult)
    assert result.passed is True
    assert re.fullmatch(r"[0-9a-f]{64}", result.output_digest), (
        f"output_digest is not a 64-char hex string: {result.output_digest!r}"
    )


def test_http_probe_runner():
    ok = execute("http_probe", "http://localhost:8000/health")
    assert ok.passed is True

    not_found = execute("http_probe", "http://localhost:8000/nonexistent-404")
    assert not_found.passed is False


def test_forbidden_runner_raises():
    with pytest.raises(ForbiddenRunnerError):
        execute("shell", "echo hi")
