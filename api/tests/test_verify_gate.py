"""SCRUM-075: Tests for /verify criterion execution and /complete commit_sha gate.

All tests run without a real Postgres connection (pytest.mark.no_db).
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.adapters.criterion_executor import CriterionResult

pytestmark = pytest.mark.no_db


# ── Test 1: run_criteria persists results ─────────────────────────────────────

async def test_verify_persists_results():
    """run_criteria() calls criterion_executor.execute and persists the result
    onto each AcceptanceCriterion row (passed, output_digest, verified_by,
    commit_sha_verified, last_run_at).
    """
    criterion = MagicMock()
    criterion.id = 1
    criterion.description = "Should run green"
    criterion.runner = "pytest"
    criterion.target = "tests/test_foo.py"

    db = AsyncMock()
    criteria_result = MagicMock()
    criteria_result.scalars.return_value.all.return_value = [criterion]
    db.execute.return_value = criteria_result

    fake_digest = "a" * 64
    fake_cr = CriterionResult(passed=True, output="OK", output_digest=fake_digest)

    with patch("app.adapters.criterion_executor.execute", return_value=fake_cr):
        from app.usecases.verification import run_criteria

        results = await run_criteria(
            db,
            ticket_id="TEST-001",
            commit_sha="deadbeef",
            actor_id=42,
            worktree_path="/fake/path",
        )

    # Criterion model must have been mutated in-place
    assert criterion.passed is True
    assert criterion.output_digest == fake_digest
    assert criterion.verified_by == 42
    assert criterion.commit_sha_verified == "deadbeef"
    assert criterion.last_run_at is not None

    # Return value must include the result dict
    assert len(results) == 1
    assert results[0]["passed"] is True
    assert results[0]["output_digest"] == fake_digest
    assert results[0]["commit_sha_verified"] == "deadbeef"


# ── Test 2: complete() validates commit_sha ───────────────────────────────────

async def test_complete_requires_verified_current_sha():
    """complete() raises DomainError when any AC has a stale commit_sha_verified
    or passed=False/None; it succeeds when all criteria are current and passing.
    """
    from app.domain.state_machine import DomainError
    from app.usecases import tickets as svc

    # --- Scenario 1: stale sha → DomainError ---
    ticket_stale = MagicMock()
    ticket_stale.id = "TEST-001"
    ticket_stale.commit_sha = "abc"
    ticket_stale.assignee_id = 99   # different from actor_id to pass review_gate

    criterion_stale = MagicMock()
    criterion_stale.passed = True
    criterion_stale.commit_sha_verified = "old"  # stale

    db_stale = AsyncMock()
    ticket_result_stale = MagicMock()
    ticket_result_stale.scalar_one_or_none.return_value = ticket_stale
    ac_result_stale = MagicMock()
    ac_result_stale.scalars.return_value.all.return_value = [criterion_stale]
    db_stale.execute.side_effect = [ticket_result_stale, ac_result_stale]

    with pytest.raises(DomainError, match="stale"):
        await svc.complete(db_stale, "TEST-001", actor_id=1)

    # --- Scenario 2: current sha + passed=True → success ---
    ticket_ok = MagicMock()
    ticket_ok.id = "TEST-001"
    ticket_ok.commit_sha = "abc"
    ticket_ok.assignee_id = 99   # different from actor_id to pass review_gate

    criterion_ok = MagicMock()
    criterion_ok.passed = True
    criterion_ok.commit_sha_verified = "abc"  # matches

    db_ok = AsyncMock()
    ticket_result_ok = MagicMock()
    ticket_result_ok.scalar_one_or_none.return_value = ticket_ok
    ac_result_ok = MagicMock()
    ac_result_ok.scalars.return_value.all.return_value = [criterion_ok]
    db_ok.execute.side_effect = [ticket_result_ok, ac_result_ok]

    with patch("app.domain.state_machine.StateMachine.transition"), \
         patch("app.usecases.tickets._write_event", new_callable=AsyncMock), \
         patch("app.usecases.tickets.agent_stats") as mock_stats, \
         patch("app.usecases.tickets.audit") as mock_audit, \
         patch("app.usecases.tickets.github_api") as mock_github:
        mock_stats.record_action = AsyncMock()
        mock_audit.record = AsyncMock()
        mock_github.post_commit_status = AsyncMock()
        # Should not raise
        await svc.complete(db_ok, "TEST-001", actor_id=1)


# ── Test 3: sprint close blocks tickets with passed IS NULL ───────────────────

async def test_sprint_close_blocks_unverified_null():
    """get_sprint_close_blockers() must include a done ticket whose AC has
    passed IS NULL (i.e., never verified) in the returned blockers list.
    """
    db = AsyncMock()

    # First execute: non-done tickets → none (all are done)
    non_done_result = MagicMock()
    non_done_result.scalars.return_value.all.return_value = []

    # Second execute: done ticket ids → one ticket
    done_ids_result = MagicMock()
    done_ids_result.scalars.return_value.all.return_value = ["TICKET-1"]

    # Third execute: count of unverified/failed criteria for TICKET-1 → 1
    unverified_count_result = MagicMock()
    unverified_count_result.scalar.return_value = 1

    db.execute.side_effect = [non_done_result, done_ids_result, unverified_count_result]

    from app.usecases.sprints import get_sprint_close_blockers

    blockers = await get_sprint_close_blockers(db, sprint_id=1)

    assert "TICKET-1" in blockers, (
        f"TICKET-1 with passed=NULL criteria should block sprint close; "
        f"got blockers: {blockers}"
    )
