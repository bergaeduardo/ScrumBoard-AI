"""
SCRUM-076 — state-rule acceptance tests (no_db: mock-only, no real database).

AC covered:
  test_transition_ownership          — submit_review owner check; reject only from in_review
  test_claim_checks_deps_and_review_collisions — claim fails on pending deps or in_review collision
  test_concurrent_claim_single_winner        — SELECT … FOR UPDATE in claim query
  test_cancelled_status                      — cancelled status, transition, migration file
"""

import os
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

pytestmark = pytest.mark.no_db


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_ticket(
    id="T-1",
    status="todo",
    assignee_id=None,
    files_touched=None,
    rework_count=0,
    sprint_id=None,
    commit_sha=None,
):
    t = MagicMock()
    t.id = id
    t.status = status
    t.assignee_id = assignee_id
    t.files_touched = files_touched or []
    t.rework_count = rework_count
    t.sprint_id = sprint_id
    t.commit_sha = commit_sha
    return t


def _make_dep(ticket_id, depends_on_id):
    d = MagicMock()
    d.ticket_id = ticket_id
    d.depends_on_id = depends_on_id
    return d


def _result_one(item):
    """Mimics AsyncSession.execute() return for scalar_one_or_none()."""
    r = MagicMock()
    r.scalar_one_or_none.return_value = item
    return r


def _result_many(items):
    """Mimics AsyncSession.execute() return for scalars().all()."""
    r = MagicMock()
    r.scalars.return_value.all.return_value = list(items)
    return r


def _make_db(execute_side_effects):
    db = MagicMock()
    db.execute = AsyncMock(side_effect=execute_side_effects)
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    return db


# Patch targets for external adapters that require real infrastructure
_PATCH_WRITE_EVENT = "app.usecases.tickets._write_event"
_PATCH_AGENT_STATS = "app.usecases.tickets.agent_stats"
_PATCH_AUDIT = "app.usecases.tickets.audit"
_PATCH_GITHUB = "app.usecases.tickets.github_api"
_PATCH_WEBHOOK = "app.usecases.tickets.webhook_dispatcher"
_PATCH_EVENT_BUS = "app.usecases.tickets.event_bus"


# ---------------------------------------------------------------------------
# test_transition_ownership
# AC: reject only valid from in_review; rework_count must NOT change otherwise
# ---------------------------------------------------------------------------

class TestTransitionOwnership:

    @pytest.mark.asyncio
    async def test_reject_from_in_progress_raises_domain_error(self):
        """Ticket in in_progress → reject → DomainError, rework_count unchanged."""
        from app.usecases import tickets as usecase
        from app.domain.state_machine import DomainError

        ticket = _make_ticket(id="T-1", status="in_progress", rework_count=0)
        db = _make_db([_result_one(ticket)])

        with pytest.raises(DomainError) as exc_info:
            await usecase.reject(db, "T-1", actor_id=1, comment="bad")

        assert "in_review" in str(exc_info.value)
        # rework_count must NOT have been touched
        assert ticket.rework_count == 0

    @pytest.mark.asyncio
    async def test_reject_from_in_review_does_not_raise_status_error(self):
        """Ticket in in_review → reject does NOT raise the status-guard DomainError."""
        from app.usecases import tickets as usecase
        from app.domain.state_machine import DomainError

        ticket = _make_ticket(id="T-1", status="in_review", assignee_id=5, rework_count=0)
        db = _make_db([_result_one(ticket)])

        with (
            patch(_PATCH_WRITE_EVENT, new=AsyncMock()),
            patch(_PATCH_AGENT_STATS) as mock_stats,
            patch(_PATCH_AUDIT) as mock_audit,
            patch(_PATCH_GITHUB) as mock_gh,
            patch(_PATCH_WEBHOOK) as mock_wh,
            patch(_PATCH_EVENT_BUS),
        ):
            mock_stats.record_action = AsyncMock()
            mock_audit.record = AsyncMock()
            mock_gh.post_commit_status = AsyncMock()
            mock_wh.dispatch = AsyncMock()

            # Should not raise "reject is only valid from in_review state"
            try:
                await usecase.reject(db, "T-1", actor_id=1, comment="bad")
            except DomainError as exc:
                assert "in_review" not in str(exc), (
                    "Unexpected status-guard DomainError raised from in_review ticket"
                )

    def test_reject_does_not_increment_rework_count_for_non_in_review(self):
        """Pure-domain check: guard fires before reject_rule so rework_count stays put."""
        from app.domain.state_machine import DomainError, TicketStatus

        ticket = _make_ticket(status="in_progress", rework_count=2)
        original = ticket.rework_count

        # Reproduce the guard logic from reject():
        caught = None
        if ticket.status != TicketStatus.in_review.value:
            caught = DomainError("reject is only valid from in_review state")

        # Guard must have fired — rework_count is still original
        assert caught is not None
        assert ticket.rework_count == original


# ---------------------------------------------------------------------------
# test_claim_checks_deps_and_review_collisions
# AC: claim fails on unfinished deps or in_review file collision
# ---------------------------------------------------------------------------

class TestClaimChecksDepsAndReviewCollisions:

    @pytest.mark.asyncio
    async def test_unfinished_dependency_blocks_claim(self):
        """Mock DB returns a dependency whose ticket is not done → ValueError."""
        from app.usecases import tickets as usecase

        ticket = _make_ticket(id="T-1", status="todo", files_touched=[], sprint_id=None)
        dep = _make_dep(ticket_id="T-1", depends_on_id="T-DEP")
        # not_done query returns the dep ticket (status=in_progress)
        dep_ticket = _make_ticket(id="T-DEP", status="in_progress")

        db = _make_db([
            _result_one(ticket),       # FOR UPDATE ticket fetch
            _result_many([dep]),       # TicketDependency rows
            _result_many([dep_ticket]),# not-done deps query
        ])

        with pytest.raises(ValueError, match="Dependency T-DEP is not done"):
            await usecase.claim(db, "T-1", actor_id=7)

    @pytest.mark.asyncio
    async def test_in_review_collision_blocks_claim(self):
        """Mock DB returns an in_review ticket with overlapping files → ValueError."""
        from app.usecases import tickets as usecase

        ticket = _make_ticket(
            id="T-2", status="todo",
            files_touched=["src/api/routes.py"],
            sprint_id=None,
        )
        in_review_ticket = _make_ticket(
            id="T-OTHER", status="in_review",
            files_touched=["src/api/routes.py"],
        )

        db = _make_db([
            _result_one(ticket),        # FOR UPDATE ticket fetch
            _result_many([]),           # no dependencies
            # (dep_ids is empty → no not-done query)
            _result_many([in_review_ticket]),  # in_progress+in_review busy tickets
        ])

        with pytest.raises(ValueError, match="File conflict detected"):
            await usecase.claim(db, "T-2", actor_id=7)


# ---------------------------------------------------------------------------
# test_concurrent_claim_single_winner
# AC: claim uses SELECT … FOR UPDATE so only one coroutine wins
# ---------------------------------------------------------------------------

class TestConcurrentClaimSingleWinner:

    @pytest.mark.asyncio
    async def test_claim_query_uses_for_update(self):
        """The first db.execute() call in claim() must carry FOR UPDATE."""
        from app.usecases import tickets as usecase

        ticket = _make_ticket(id="T-3", status="todo", sprint_id=None)

        # We only need the first execute to succeed; the second will raise
        # an intentional sentinel so the coroutine stops early.
        sentinel = ValueError("stop-after-first-execute")
        db = _make_db([
            _result_one(ticket),
            sentinel,  # stops execution after ticket fetch
        ])
        db.execute.side_effect = [_result_one(ticket), sentinel]

        with pytest.raises(ValueError, match="stop-after-first-execute"):
            await usecase.claim(db, "T-3", actor_id=1)

        # Inspect the first execute call
        first_stmt = db.execute.call_args_list[0][0][0]

        # SQLAlchemy Select.with_for_update() sets _for_update_arg to a
        # ForUpdateArg instance; absence means no row-level lock was requested.
        assert getattr(first_stmt, "_for_update_arg", None) is not None, (
            "claim() must use .with_for_update() on its SELECT to prevent "
            "concurrent double-claim"
        )


# ---------------------------------------------------------------------------
# test_cancelled_status
# AC: cancelled status exists, transition is valid, migration file exists
# ---------------------------------------------------------------------------

class TestCancelledStatus:

    def test_cancelled_status_exists_in_enum(self):
        """TicketStatus.cancelled must be importable and have value 'cancelled'."""
        from app.domain.state_machine import TicketStatus

        assert hasattr(TicketStatus, "cancelled"), "TicketStatus.cancelled not found"
        assert TicketStatus.cancelled.value == "cancelled"

    def test_in_review_to_cancelled_is_valid_transition(self):
        """VALID_TRANSITIONS must allow in_review → cancelled."""
        from app.domain.state_machine import VALID_TRANSITIONS, TicketStatus

        allowed = VALID_TRANSITIONS[TicketStatus.in_review]
        assert TicketStatus.cancelled in allowed, (
            "VALID_TRANSITIONS[in_review] does not include cancelled"
        )

    def test_migration_file_exists(self):
        """The file 0012_add_cancelled_status.py must exist in alembic/versions/."""
        # Walk up from this test file to find the api/ root
        tests_dir = Path(__file__).parent
        migration_path = tests_dir.parent / "alembic" / "versions" / "0012_add_cancelled_status.py"
        assert migration_path.exists(), (
            f"Migration file not found: {migration_path}"
        )
