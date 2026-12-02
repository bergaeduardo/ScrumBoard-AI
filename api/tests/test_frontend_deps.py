"""
SCRUM-069 — CVE-2025-66478 regression guard.

Verifies that:
  1. next >= 15.5.0 (patched) and react/react-dom >= 19.0.0
  2. frontend/Dockerfile uses `npm ci`, not `npm install`

These tests MUST FAIL on the unpatched branch and PASS once the fix lands.
"""

import json
import re
from pathlib import Path

# Resolve project root relative to this file (api/tests/ → ../../)
_HERE = Path(__file__).resolve().parent
_ROOT = (_HERE / ".." / "..").resolve()
_PKG = _ROOT / "frontend" / "package.json"
_DOCKERFILE = _ROOT / "frontend" / "Dockerfile"


def _parse_ver(spec: str) -> tuple[int, ...]:
    """Strip leading ^~>= and return (major, minor, patch)."""
    cleaned = re.sub(r"^[^0-9]*", "", spec)
    parts = cleaned.split(".")[:3]
    return tuple(int(p) for p in parts)


class TestNextVersionPatched:
    def test_next_version_patched(self):
        """next must be >= 15.5.0 (CVE-2025-66478 patch) and react/react-dom >= 19.0.0."""
        assert _PKG.exists(), f"package.json not found at {_PKG}"

        pkg = json.loads(_PKG.read_text(encoding="utf-8"))
        deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}

        # --- next ---
        next_spec = deps.get("next", "")
        assert next_spec, "next not found in dependencies"
        next_ver = _parse_ver(next_spec)
        assert next_ver >= (15, 5, 0), (
            f"next {next_spec!r} is vulnerable to CVE-2025-66478 — "
            f"must be >= 15.5.0, got {next_ver}"
        )

        # --- react ---
        react_spec = deps.get("react", "")
        assert react_spec, "react not found in dependencies"
        react_ver = _parse_ver(react_spec)
        assert react_ver >= (19, 0, 0), (
            f"react {react_spec!r} must be >= 19.0.0 for Next 15.5 compat, got {react_ver}"
        )

        # --- react-dom ---
        rdom_spec = deps.get("react-dom", "")
        assert rdom_spec, "react-dom not found in dependencies"
        rdom_ver = _parse_ver(rdom_spec)
        assert rdom_ver >= (19, 0, 0), (
            f"react-dom {rdom_spec!r} must be >= 19.0.0, got {rdom_ver}"
        )


class TestDockerfileUsesNpmCi:
    def test_dockerfile_uses_npm_ci(self):
        """frontend/Dockerfile must use `npm ci` (reproducible installs), not `npm install`."""
        assert _DOCKERFILE.exists(), f"Dockerfile not found at {_DOCKERFILE}"

        content = _DOCKERFILE.read_text(encoding="utf-8")

        assert re.search(r"\bnpm ci\b", content), (
            "Dockerfile does not contain `npm ci` — reproducible installs required"
        )
        assert not re.search(r"\bnpm install\b", content), (
            "Dockerfile still contains `npm install` — replace with `npm ci`"
        )


_CI_WORKFLOW = _ROOT / ".github" / "workflows" / "ci.yml"


class TestDockerfileCopiesLockfile:
    def test_dockerfile_copies_lockfile_before_install(self):
        """frontend/Dockerfile must COPY package-lock.json before running npm ci."""
        assert _DOCKERFILE.exists(), f"Dockerfile not found at {_DOCKERFILE}"

        content = _DOCKERFILE.read_text(encoding="utf-8")

        lockfile_pos = content.find("package-lock.json")
        npm_ci_pos = content.find("npm ci")

        assert lockfile_pos != -1, (
            "Dockerfile does not COPY package-lock.json — required for npm ci to work"
        )
        assert npm_ci_pos != -1, "Dockerfile does not contain `npm ci`"
        assert lockfile_pos < npm_ci_pos, (
            f"package-lock.json (pos {lockfile_pos}) must appear BEFORE npm ci "
            f"(pos {npm_ci_pos}) in the Dockerfile"
        )


class TestCIBuildsAllThreeImages:
    def test_ci_builds_all_three_images(self):
        """CI workflow must build docker images for api/, frontend/, and mcp-server/."""
        assert _CI_WORKFLOW.exists(), f"ci.yml not found at {_CI_WORKFLOW}"

        content = _CI_WORKFLOW.read_text(encoding="utf-8")

        assert "api/" in content and "docker build" in content, (
            "CI workflow does not build the api/ Docker image"
        )
        assert "frontend/" in content, (
            "CI workflow does not build the frontend/ Docker image — missing 'frontend/' target"
        )
        assert "mcp-server/" in content, (
            "CI workflow does not build the mcp-server/ Docker image — missing 'mcp-server/' target"
        )
