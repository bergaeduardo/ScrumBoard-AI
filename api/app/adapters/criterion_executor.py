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

# Shell metacharacters, dangerous pytest flags, and path traversal
_UNSAFE_TARGET_RE = re.compile(
    r"""
    [;|`]           |   # shell metacharacters
    \$\(            |   # command substitution
    \.\.[\\/]       |   # path traversal
    \s+-p\s         |   # pytest plugin injection
    --rootdir       |   # pytest rootdir override
    --co\b          |   # pytest --collect-only short form
    --collect-only      # pytest collect-only long form
    """,
    re.VERBOSE,
)


class ForbiddenRunnerError(Exception):
    pass


@dataclass
class CriterionResult:
    passed: bool
    output: str
    output_digest: str


def execute(runner: str, target: str, cwd=None, timeout=60) -> CriterionResult:
    if runner not in ALLOWED_RUNNERS:
        raise ForbiddenRunnerError(f"Runner '{runner}' is not allowed")

    if _UNSAFE_TARGET_RE.search(target):
        raise ValueError(f"Unsafe target rejected: {target!r}")

    if runner == "pytest":
        result = subprocess.run(
            ["python", "-m", "pytest", target, "-v"],
            capture_output=True,
            text=True,
            cwd=cwd,
            timeout=timeout,
        )
        output = result.stdout + result.stderr
        passed = result.returncode == 0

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
            cwd=cwd,
            timeout=timeout,
        )
        output = result.stdout + result.stderr
        passed = result.returncode == 0

    elif runner == "vitest":
        result = subprocess.run(
            ["npx", "vitest", "run", target],
            capture_output=True,
            text=True,
            cwd=cwd,
            timeout=timeout,
        )
        output = result.stdout + result.stderr
        passed = result.returncode == 0

    output_digest = hashlib.sha256(output.encode()).hexdigest()
    return CriterionResult(passed=passed, output=output, output_digest=output_digest)
