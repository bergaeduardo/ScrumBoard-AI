# Sprint 0 — Status Tracking

> Bootstrap manual (Phase 0). Imported as `events` in Phase 1, then deleted.
> Updated by orchestrator after each state transition.

| id        | status      | assignee | branch                               | commit_sha | rework_count | cost_usd |
|-----------|-------------|----------|--------------------------------------|------------|--------------|----------|
| SCRUM-001 | complete    | @dev     | feat/SCRUM-001-monorepo-docker       | e475248    | 0            | —        |
| SCRUM-002 | complete    | @dev     | feat/SCRUM-002-yaml-schema-seed      | b8b1e27    | 0            | —        |
| SCRUM-003 | complete    | @dev     | feat/SCRUM-003-worktree-ports        | c930dd9    | 0            | —        |
| SCRUM-004 | complete    | @dev     | feat/SCRUM-004-agents-md             | 23fdc84    | 0            | —        |
| SCRUM-005 | complete    | @dev     | feat/SCRUM-005-alembic-ci            | 82b1e57    | 0            | —        |

## Collision check (parallelism after SCRUM-001)

SCRUM-002: docs/, scripts/validate_yaml.py, scripts/seed.py
SCRUM-003: scripts/worktree.sh, scripts/port_assigner.py
SCRUM-004: AGENTS.md
SCRUM-005: api/alembic/, .github/

No file overlaps → SCRUM-002/003/004/005 run in parallel after SCRUM-001 merges to main.
