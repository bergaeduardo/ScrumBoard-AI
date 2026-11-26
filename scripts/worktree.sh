#!/usr/bin/env bash
set -euo pipefail

usage() {
    echo "Usage: bash scripts/worktree.sh <TICKET_ID> <slug>"
    echo "  Example: bash scripts/worktree.sh SCRUM-006 add-auth"
    exit 1
}

if [ "$#" -lt 2 ]; then
    echo "Error: requires at least 2 arguments." >&2
    usage
fi

TICKET_ID="$1"
SLUG="$2"
BRANCH="feat/${TICKET_ID}-${SLUG}"
WORKTREE_PATH="../wt/${TICKET_ID}"

# Ensure we run from the repo root (parent of scripts/)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$REPO_ROOT"

echo "Creating worktree at ${WORKTREE_PATH} on branch ${BRANCH}..."
if ! git worktree add "${WORKTREE_PATH}" -b "${BRANCH}"; then
    echo "Error: git worktree add failed." >&2
    exit 1
fi

echo "Done. Worktree created at ${WORKTREE_PATH} on branch ${BRANCH}."
exit 0
