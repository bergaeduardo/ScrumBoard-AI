"""Secure acceptance criterion executor with runner whitelist."""
import hashlib
import os
import re
import subprocess
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

ALLOWED_RUNNERS = {"pytest", "http_probe", "playwright", "vitest"}

_PROBE_ALLOWLIST_ENV = os.environ.get("HTTP_PROBE_ALLOWLIST", "")
HTTP_PROBE_ALLOWLIST = (
    set(_PROBE_ALLOWLIST_ENV.split(",")) if _PROBE_ALLOWLIST_ENV
    else {"localhost", "127.0.0.1", "api"}
)

# Allowlist estricta: solo rutas de archivo Python + selección de test opcional
# (?!.*\.\.) rechaza explícitamente path traversal "../"
_PYTEST_TARGET_ALLOWLIST = re.compile(
    r'^(?!.*\.\.)[\w/.-]+\.py(::[\w\[\]-]+)*$'
)

# Allowlist equivalente para playwright/vitest
_JS_TARGET_ALLOWLIST = re.compile(
    r'^[\w/.-]+(\.spec|\.test)\.(ts|js)(::[\w\[\]-]+)?$'
)


class ForbiddenRunnerError(Exception):
    pass


# pytest sale con 4 cuando el invocador se equivoca y con 5 cuando no recolectó
# ningún test. Ninguno de los dos significa "el criterio no se cumple": significan
# que el criterio está mal definido. Colapsarlos a passed=False esconde el problema.
PYTEST_ERROR_EXIT_CODES = {
    4: "pytest usage error (exit 4): el criterio está mal definido",
    5: "no se recolectó ningún test (exit 5): el target no resuelve",
}

STATUS_PASSED = "passed"
STATUS_FAILED = "failed"
STATUS_ERROR = "error"


@dataclass
class CriterionResult:
    passed: bool
    output: str
    output_digest: str
    status: str = STATUS_PASSED
    error_reason: str | None = None


_UNSET = object()


def execute(runner: str, target: str, cwd=_UNSET, timeout: int = 60) -> CriterionResult:
    if cwd is None:
        raise ValueError("cwd is required and must be an absolute path inside a worktree")

    actual_cwd = None if cwd is _UNSET else cwd

    if runner not in ALLOWED_RUNNERS:
        raise ForbiddenRunnerError(f"Runner '{runner}' is not allowed")

    if runner == "pytest":
        if not _PYTEST_TARGET_ALLOWLIST.match(target):
            raise ValueError(f"Unsafe target rejected: {target!r}")
    elif runner in ("playwright", "vitest"):
        if not _JS_TARGET_ALLOWLIST.match(target):
            raise ValueError(f"Unsafe target rejected: {target!r}")

    status = STATUS_PASSED
    error_reason = None

    if runner == "pytest":
        result = subprocess.run(
            ["python", "-m", "pytest", "-v", "--", target],
            capture_output=True,
            text=True,
            cwd=actual_cwd,
            timeout=timeout,
        )
        output = result.stdout + result.stderr
        error_reason = PYTEST_ERROR_EXIT_CODES.get(result.returncode)
        if error_reason is not None:
            status = STATUS_ERROR
            passed = False
        else:
            passed = result.returncode == 0
            status = STATUS_PASSED if passed else STATUS_FAILED

    elif runner == "http_probe":
        parsed = urlparse(target)
        host = parsed.hostname or ""
        if host not in HTTP_PROBE_ALLOWLIST:
            raise ValueError(f"SSRF blocked: host not in allowlist: {host!r}")
        response = httpx.get(target, timeout=10)
        output = f"HTTP {response.status_code}"
        passed = response.status_code < 400

    elif runner == "playwright":
        result = subprocess.run(
            ["npx", "playwright", "test", target],
            capture_output=True,
            text=True,
            cwd=actual_cwd,
            timeout=timeout,
        )
        output = result.stdout + result.stderr
        passed = result.returncode == 0

    elif runner == "vitest":
        result = subprocess.run(
            ["npx", "vitest", "run", target],
            capture_output=True,
            text=True,
            cwd=actual_cwd,
            timeout=timeout,
        )
        output = result.stdout + result.stderr
        passed = result.returncode == 0

    if runner != "pytest":
        status = STATUS_PASSED if passed else STATUS_FAILED

    output_digest = hashlib.sha256(output.encode()).hexdigest()
    return CriterionResult(
        passed=passed,
        output=output,
        output_digest=output_digest,
        status=status,
        error_reason=error_reason,
    )
