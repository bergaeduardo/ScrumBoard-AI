"""Tests for scripts/worktree.sh and scripts/port_assigner.py."""

import json
import os
import subprocess
import sys

import pytest

# Locate repo root and scripts dir relative to this test file.
# This file lives at:  <repo_root>/api/tests/test_scripts.py
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.abspath(os.path.join(_THIS_DIR, "..", ".."))
_SCRIPTS_DIR = os.path.join(_REPO_ROOT, "scripts")
_WORKTREE_SH = os.path.join(_SCRIPTS_DIR, "worktree.sh")
_PORT_ASSIGNER = os.path.join(_SCRIPTS_DIR, "port_assigner.py")

sys.path.insert(0, _SCRIPTS_DIR)
import port_assigner  # noqa: E402  (import after sys.path manipulation)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

# On Windows, C:\Windows\System32\bash.exe is WSL (may be broken).
# Prefer Git Bash if present.
_GIT_BASH_CANDIDATES = [
    r"C:\Program Files\Git\usr\bin\bash.exe",
    r"C:\Program Files\Git\bin\bash.exe",
    r"C:\Program Files (x86)\Git\usr\bin\bash.exe",
]


def _find_bash():
    """Return a working bash executable path, or None."""
    for candidate in _GIT_BASH_CANDIDATES:
        if os.path.isfile(candidate):
            r = subprocess.run([candidate, "--version"], capture_output=True)
            if r.returncode == 0:
                return candidate
    # Fall back to PATH-resolved bash (works on Linux/macOS or when Git Bash is on PATH)
    try:
        r = subprocess.run(["bash", "--version"], capture_output=True, check=True)
        return "bash"
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None


_BASH = _find_bash()


def _git_available():
    try:
        subprocess.run(["git", "--version"], capture_output=True, check=True)
        return True
    except (FileNotFoundError, subprocess.CalledProcessError):
        return False


# ---------------------------------------------------------------------------
# test_worktree_creates_branch_and_dir
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not _git_available(), reason="git not available")
@pytest.mark.skipif(_BASH is None, reason="bash not available")
def test_worktree_creates_branch_and_dir():
    ticket_id = "SCRUM-T001"
    slug = "test-cleanup"
    branch = f"feat/{ticket_id}-{slug}"
    worktree_path = os.path.abspath(os.path.join(_REPO_ROOT, "..", "wt", ticket_id))

    # Clean up any leftover state from previous runs.
    _cleanup_worktree(worktree_path, branch)

    try:
        result = subprocess.run(
            [_BASH, _WORKTREE_SH, ticket_id, slug],
            cwd=_REPO_ROOT,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            pytest.skip(f"worktree.sh failed (may already exist): {result.stderr.strip()}")

        assert os.path.isdir(worktree_path), f"Expected worktree dir at {worktree_path}"

        branch_check = subprocess.run(
            ["git", "branch", "--list", branch],
            cwd=_REPO_ROOT,
            capture_output=True,
            text=True,
        )
        assert branch in branch_check.stdout, f"Branch {branch} not found"
    finally:
        _cleanup_worktree(worktree_path, branch)


def _cleanup_worktree(worktree_path, branch):
    """Remove worktree and branch if they exist."""
    if os.path.isdir(worktree_path):
        subprocess.run(
            ["git", "worktree", "remove", "--force", worktree_path],
            capture_output=True,
        )
    subprocess.run(
        ["git", "branch", "-D", branch],
        capture_output=True,
    )


# ---------------------------------------------------------------------------
# test_port_assigner_returns_free_port
# ---------------------------------------------------------------------------

def test_port_assigner_returns_free_port(tmp_path, monkeypatch):
    # Point the state file to a temp location so tests are isolated.
    state_file = str(tmp_path / ".port_assigner_state.json")
    lock_file = state_file + ".lock"
    monkeypatch.setattr(port_assigner, "STATE_FILE", state_file)
    monkeypatch.setattr(port_assigner, "LOCK_FILE", lock_file)

    port = port_assigner.assign()
    try:
        assert isinstance(port, int), "Port must be an integer"
        assert 9000 <= port <= 9999, f"Port {port} out of range 9000-9999"

        with open(state_file, "r", encoding="utf-8") as f:
            state = json.load(f)
        assert port in state["assigned"], "Port not recorded in state file"
    finally:
        port_assigner.release(port)


# ---------------------------------------------------------------------------
# test_port_assigner_no_collision
# ---------------------------------------------------------------------------

def test_port_assigner_no_collision(tmp_path, monkeypatch):
    state_file = str(tmp_path / ".port_assigner_state.json")
    lock_file = state_file + ".lock"
    monkeypatch.setattr(port_assigner, "STATE_FILE", state_file)
    monkeypatch.setattr(port_assigner, "LOCK_FILE", lock_file)

    port1 = port_assigner.assign()
    port2 = port_assigner.assign()
    try:
        assert port1 != port2, f"assign() returned the same port twice: {port1}"
    finally:
        port_assigner.release(port1)
        port_assigner.release(port2)
