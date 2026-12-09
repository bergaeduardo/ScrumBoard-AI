"""Tests for the secure criterion executor."""
import re

import pytest

from app.adapters.criterion_executor import (
    CriterionResult,
    ForbiddenRunnerError,
    execute,
)

pytestmark = pytest.mark.no_db


def test_pytest_runner_pass():
    result = execute("pytest", "tests/test_agents_md.py::test_all_four_roles_defined")
    assert isinstance(result, CriterionResult)
    assert result.passed is True
    assert re.fullmatch(r"[0-9a-f]{64}", result.output_digest), (
        f"output_digest is not a 64-char hex string: {result.output_digest!r}"
    )


def test_http_probe_runner():
    from unittest.mock import MagicMock, patch

    def _fake_get(url, timeout):
        resp = MagicMock()
        resp.status_code = 200 if url.endswith("/health") else 404
        return resp

    with patch("app.adapters.criterion_executor.httpx.get", side_effect=_fake_get):
        ok = execute("http_probe", "http://localhost:8000/health")
        assert ok.passed is True

        not_found = execute("http_probe", "http://localhost:8000/nonexistent-404")
        assert not_found.passed is False


def test_forbidden_runner_raises():
    with pytest.raises(ForbiddenRunnerError):
        execute("shell", "echo hi")


@pytest.mark.parametrize("bad_target", [
    # currently blocked by denylist
    "tests/test_foo.py; rm -rf /",
    "tests/test_foo.py | cat /etc/passwd",
    "tests/test_foo.py`id`",
    "tests/$(whoami).py",
    "../etc/passwd",
    "tests -p modulo",
    "tests --rootdir /tmp",
    "tests/test.py --co",
    "tests/test.py --collect-only",
    # NEW injection vectors — currently NOT blocked by denylist (must fail until allowlist is impl)
    "-o addopts=-pmodulo",
    "-c x.ini",
    "--override-ini=addopts=-rs",
])
def test_rejects_unsafe_targets(bad_target):
    # timeout=2 so non-blocked targets fail fast rather than hanging 60 s
    with pytest.raises(ValueError):
        execute("pytest", bad_target, timeout=2)


def test_allowlist_format_only():
    """Only targets matching ^[\\w/.-]+\\.py(::[\\w\\[\\]-]+)*$ should be accepted."""
    valid_targets = [
        "tests/test_foo.py",
        "tests/test_foo.py::test_bar",
        "tests/test_foo.py::TestClass::test_baz[param]",
    ]
    invalid_targets = [
        "-pmodulo",
        "-o addopts=-pmodulo",
        "-c x.ini",
        "../escape.py",
    ]

    for target in valid_targets:
        try:
            execute("pytest", target, timeout=2)
        except ValueError as exc:
            pytest.fail(f"Valid target {target!r} was incorrectly rejected: {exc}")
        except Exception:
            pass  # subprocess / runtime / timeout errors are not validation errors

    for target in invalid_targets:
        # timeout=2: if no ValueError is raised, subprocess starts and TimeoutExpired
        # propagates out of pytest.raises → test FAILS as intended
        with pytest.raises(ValueError, match="[Uu]nsafe|[Ii]nvalid|[Rr]ejected"):
            execute("pytest", target, timeout=2)


def test_cwd_required():
    """execute must require cwd; passing cwd=None must raise ValueError."""
    with pytest.raises(ValueError, match="[Cc][Ww][Dd]|working.dir"):
        execute("pytest", "tests/test_foo.py", cwd=None, timeout=2)


def test_runs_in_worktree_with_timeout():
    """execute must accept cwd and timeout kwargs and invoke subprocess inside the worktree."""
    with pytest.raises(Exception):
        execute("pytest", "tests/nonexistent.py", cwd="/tmp/fake_worktree", timeout=1)


def test_http_probe_allowlist():
    """http_probe must reject hosts not in the allowlist (SSRF guard)."""
    with pytest.raises(ValueError, match="[Ss][Ss][Rr][Ff]|allowlist"):
        execute("http_probe", "http://evil.example.com/steal")


def test_playwright_and_vitest_runners():
    """playwright and vitest runners must enforce their JS target allowlist."""
    for runner in ("playwright", "vitest"):
        # Invalid target must be rejected before subprocess starts
        with pytest.raises(ValueError, match="[Uu]nsafe|[Ii]nvalid|[Rr]ejected"):
            execute(runner, "-pmodulo", timeout=2)

    # Valid JS targets must not raise ValueError (subprocess errors are OK)
    for runner in ("playwright", "vitest"):
        try:
            execute(runner, "tests/login.spec.ts", timeout=2)
        except ValueError as exc:
            pytest.fail(f"Valid JS target was incorrectly rejected for {runner}: {exc}")
        except Exception:
            pass  # subprocess / runtime errors are expected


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
