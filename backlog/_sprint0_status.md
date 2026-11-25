# Sprint 0 — Status Tracking

> Bootstrap manual (Phase 0). Imported as `events` in Phase 1, then deleted.
> Updated by orchestrator after each state transition.

| id        | status      | assignee | branch                               | commit_sha | rework_count | cost_usd |
|-----------|-------------|----------|--------------------------------------|------------|--------------|----------|
| SCRUM-001 | in-progress | @dev     | feat/SCRUM-001-monorepo-docker       | —          | 0            | —        |
| SCRUM-002 | todo        | @dev     | feat/SCRUM-002-yaml-schema-seed      | —          | 0            | —        |
| SCRUM-003 | todo        | @dev     | feat/SCRUM-003-worktree-ports        | —          | 0            | —        |
| SCRUM-004 | todo        | @dev     | feat/SCRUM-004-agents-md             | —          | 0            | —        |
| SCRUM-005 | todo        | @dev     | feat/SCRUM-005-alembic-ci            | —          | 0            | —        |

## Collision check (parallelism after SCRUM-001)

SCRUM-002: docs/, scripts/validate_yaml.py, scripts/seed.py
SCRUM-003: scripts/worktree.sh, scripts/port_assigner.py
SCRUM-004: AGENTS.md
SCRUM-005: api/alembic/, .github/

No file overlaps → SCRUM-002/003/004/005 run in parallel after SCRUM-001 merges to main.
