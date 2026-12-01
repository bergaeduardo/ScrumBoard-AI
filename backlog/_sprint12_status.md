# Sprint 12 — Phase 4: Automated Ceremonies

**Status:** closed  
**Phase:** 4  
**Closed:** 2026-11-30

## Tickets

| ID | Title | Estimate | Status |
|----|-------|----------|--------|
| SCRUM-060 | POST /boards/{id}/plan-sprint — DAG topological sort + capacity fit | M | done |
| SCRUM-061 | POST /tickets/{id}/suggest-estimate — files_touched heuristic | S | done |
| SCRUM-062 | Sprint close guard on PATCH /sprints/{id} | S | done |
| SCRUM-063 | Retrospective event storage | S | done |
| SCRUM-064 | Frontend: Sprint Planning UI + Retrospective panel | M | done |

## Exit Criterion (Phase 4)

Full sprint can be planned, executed, closed, and retrospective generated without human intervention (except initial goal definition). ✅

- DAG planning: `POST /boards/{id}/plan-sprint` respects dependencies and capacity
- Estimate heuristic: `POST /tickets/{id}/suggest-estimate` returns S/M/L bucket
- Sprint close guard: 409 when tickets have unverified acceptance criteria
- Retrospective event: `sprint.retrospective` persisted to `events` table
- Frontend: Plan Sprint button + capacity input, Retrospective panel per closed sprint
