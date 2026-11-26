"""Secure acceptance criterion executor with runner whitelist."""
import hashlib
import subprocess
from dataclasses import dataclass

import httpx

ALLOWED_RUNNERS = {"pytest", "http_probe"}


class ForbiddenRunnerError(Exception):
    pass


@dataclass
class CriterionResult:
    passed: bool
    output: str
    output_digest: str


def execute(runner: str, target: str) -> CriterionResult:
    if runner not in ALLOWED_RUNNERS:
        raise ForbiddenRunnerError(f"Runner '{runner}' is not allowed")

    if runner == "pytest":
        result = subprocess.run(
            ["python", "-m", "pytest", target, "-v"],
            capture_output=True,
            text=True,
        )
        output = result.stdout + result.stderr
        passed = result.returncode == 0

    elif runner == "http_probe":
        response = httpx.get(target, timeout=10)
        output = f"HTTP {response.status_code}"
        passed = response.status_code < 400

    output_digest = hashlib.sha256(output.encode()).hexdigest()
    return CriterionResult(passed=passed, output=output, output_digest=output_digest)
