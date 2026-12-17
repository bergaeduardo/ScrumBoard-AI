"""Direct (non-HTTP) calls into app.usecases.tickets — exercises branches that
are behaviorally covered by the HTTP-routed suites already, calling the real
usecase functions directly. Follows the AsyncMock-db / patched-adapter
convention established in tests/test_state_rules.py."""
from unittest.mock import AsyncMock, MagicMock, patch

import psycopg2
import pytest
import pytest_asyncio

from app.adapters.db import AsyncSessionLocal, DATABASE_URL
from app.domain.state_machine import DomainError

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "tktd-tst"


def _cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM events WHERE ticket_id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM ticket_dependencies WHERE ticket_id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM tickets WHERE id LIKE %s", (f"{_PREFIX}-%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    _cleanup()
    yield
    _cleanup()


def _insert_ticket(tid: str, status: str = "todo", **extra) -> None:
    cols = ["id", "type", "title", "status"]
    vals = [tid, "story", "ticket", status]
    for k, v in extra.items():
        cols.append(k)
        vals.append(v)
    placeholders = ", ".join(["%s"] * len(cols))
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(f"INSERT INTO tickets ({', '.join(cols)}) VALUES ({placeholders})", vals)
        conn.commit()
    finally:
        conn.close()


def _make_mock_ticket(id="T-1", status="todo", assignee_id=None, files_touched=None,
                       rework_count=0, sprint_id=None, commit_sha=None):
    t = MagicMock()
    t.id = id
    t.status = status
    t.assignee_id = assignee_id
    t.files_touched = files_touched or []
    t.rework_count = rework_count
    t.sprint_id = sprint_id
    t.commit_sha = commit_sha
    return t


def _result_one(item):
    r = MagicMock()
    r.scalar_one_or_none.return_value = item
    return r


def _result_many(items):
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


# ── create_ticket ─────────────────────────────────────────────────────────────

async def test_create_ticket_with_board_id_publishes_event():
    from app.usecases import tickets as svc

    tid = f"{_PREFIX}-{__import__('uuid').uuid4().hex[:8]}"
    db = MagicMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()

    with patch("app.usecases.tickets.event_bus") as mock_bus:
        mock_bus.publish_board_event = AsyncMock()
        ticket = await svc.create_ticket(db, {"id": tid, "type": "story", "title": "t", "board_id": 42})

    assert ticket.id == tid
    mock_bus.publish_board_event.assert_awaited_once_with(42, "ticket_created", {"ticket_id": tid})


async def test_create_ticket_without_board_id_skips_event():
    from app.usecases import tickets as svc

    tid = f"{_PREFIX}-{__import__('uuid').uuid4().hex[:8]}"
    db = MagicMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()

    with patch("app.usecases.tickets.event_bus") as mock_bus:
        mock_bus.publish_board_event = AsyncMock()
        await svc.create_ticket(db, {"id": tid, "type": "story", "title": "t"})

    mock_bus.publish_board_event.assert_not_called()


# ── suggest_estimate ─────────────────────────────────────────────────────────

async def test_suggest_estimate_not_found():
    from app.usecases import tickets as svc

    async with AsyncSessionLocal() as db:
        result = await svc.suggest_estimate(db, f"{_PREFIX}-missing")
    assert result is None


async def test_suggest_estimate_buckets_direct():
    from app.usecases import tickets as svc

    tid_s = f"{_PREFIX}-s"
    tid_m = f"{_PREFIX}-m"
    tid_l = f"{_PREFIX}-l"
    _insert_ticket(tid_s, files_touched='["a.py"]')
    _insert_ticket(tid_m, files_touched='["a.py","b.py","c.py","d.py"]')
    _insert_ticket(tid_l, files_touched='["a.py","b.py","c.py","d.py","e.py","f.py","g.py"]')

    async with AsyncSessionLocal() as db:
        s = await svc.suggest_estimate(db, tid_s)
        m = await svc.suggest_estimate(db, tid_m)
        large = await svc.suggest_estimate(db, tid_l)

    assert s["estimate"] == "S"
    assert m["estimate"] == "M"
    assert large["estimate"] == "L"


# ── list_tickets / get_ticket ────────────────────────────────────────────────

async def test_list_tickets_filters_by_sprint():
    from app.usecases import tickets as svc

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO boards (name) VALUES (%s) RETURNING id", (f"{_PREFIX}-board",))
            board_id = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO sprints (board_id, goal, status) VALUES (%s, %s, 'planned') RETURNING id",
                (board_id, f"{_PREFIX}-sprint"),
            )
            sprint_id = cur.fetchone()[0]
        conn.commit()
    finally:
        conn.close()

    tid_in = f"{_PREFIX}-in"
    tid_out = f"{_PREFIX}-out"
    _insert_ticket(tid_in, sprint_id=sprint_id)
    _insert_ticket(tid_out, sprint_id=None)

    async with AsyncSessionLocal() as db:
        scoped = await svc.list_tickets(db, sprint_id=sprint_id)
        all_tickets = await svc.list_tickets(db)

    scoped_ids = [t.id for t in scoped]
    all_ids = [t.id for t in all_tickets]
    assert tid_in in scoped_ids and tid_out not in scoped_ids
    assert tid_in in all_ids and tid_out in all_ids

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM tickets WHERE id IN (%s, %s)", (tid_in, tid_out))
            cur.execute("DELETE FROM sprints WHERE id = %s", (sprint_id,))
            cur.execute("DELETE FROM boards WHERE id = %s", (board_id,))
        conn.commit()
    finally:
        conn.close()


async def test_get_ticket_found_and_not_found():
    from app.usecases import tickets as svc

    tid = f"{_PREFIX}-gt"
    _insert_ticket(tid)
    async with AsyncSessionLocal() as db:
        found = await svc.get_ticket(db, tid)
        missing = await svc.get_ticket(db, f"{_PREFIX}-nope")
    assert found is not None and found.id == tid
    assert missing is None


# ── transition_ticket ────────────────────────────────────────────────────────

async def test_transition_ticket_invalid_status_raises_value_error():
    from app.usecases import tickets as svc

    tid = f"{_PREFIX}-tr1"
    _insert_ticket(tid, status="todo")
    async with AsyncSessionLocal() as db:
        with pytest.raises(ValueError, match="Invalid status"):
            await svc.transition_ticket(db, tid, "not_a_real_status", actor_id=1)


async def test_transition_ticket_success_dispatches_webhook():
    """webhook_dispatcher.dispatch() is left un-mocked here on purpose: it
    performs the db.commit() that actually persists the status change (there
    is no earlier commit in transition_ticket), so mocking it away would hide
    the real effect instead of just observing it."""
    from app.usecases import tickets as svc

    tid = f"{_PREFIX}-tr2"
    _insert_ticket(tid, status="todo")
    async with AsyncSessionLocal() as db:
        ticket = await svc.transition_ticket(db, tid, "in_progress", actor_id=1)

    assert ticket.status == "in_progress"

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM tickets WHERE id = %s", (tid,))
            assert cur.fetchone()[0] == "in_progress"
    finally:
        conn.close()


# ── claim: success path (deps/collision failure paths covered by test_state_rules.py) ──

async def test_claim_success_sets_workspace_fields_and_publishes_event():
    from app.usecases import tickets as svc

    ticket = _make_mock_ticket(id="T-CLAIM", status="todo", files_touched=["x.py"], sprint_id=77)
    sprint = MagicMock()
    sprint.board_id = 909

    db = _make_db([
        _result_one(ticket),       # FOR UPDATE ticket fetch
        _result_many([]),          # no dependencies
        _result_many([]),          # no busy (in_progress/in_review) tickets -> no conflicts
        _result_one(sprint),       # _resolve_board_id: Sprint lookup
    ])

    with (
        patch("app.usecases.tickets.event_bus") as mock_bus,
        patch("app.usecases.tickets.workspace") as mock_ws,
        patch("app.usecases.tickets.agent_stats") as mock_stats,
        patch("app.usecases.tickets.audit") as mock_audit,
    ):
        mock_bus.publish_board_event = AsyncMock()
        mock_ws.branch_name_for.return_value = "feat/T-CLAIM"
        mock_ws.assign_port.return_value = 9123
        mock_ws.create_worktree = MagicMock()
        mock_stats.record_action = AsyncMock()
        mock_audit.record = AsyncMock()

        result = await svc.claim(db, "T-CLAIM", actor_id=5)

    assert result.status == "in_progress"
    assert result.assignee_id == 5
    assert result.branch_name == "feat/T-CLAIM"
    assert result.assigned_port == 9123
    mock_ws.create_worktree.assert_called_once_with("T-CLAIM", "feat/T-CLAIM")
    mock_stats.record_action.assert_awaited_once()
    mock_audit.record.assert_awaited_once()
    db.commit.assert_awaited_once()
    # Published both ticket_claimed (board_id resolved via the ticket's sprint)
    assert any(
        call.args[0] == 909 and call.args[1] == "ticket_claimed"
        for call in mock_bus.publish_board_event.await_args_list
    )


async def test_claim_conflict_publishes_event_and_raises():
    from app.usecases import tickets as svc

    ticket = _make_mock_ticket(id="T-CONF", status="todo", files_touched=["shared.py"], sprint_id=12)
    busy_ticket = _make_mock_ticket(id="T-BUSY", status="in_progress", files_touched=["shared.py"])
    sprint = MagicMock()
    sprint.board_id = 404

    db = _make_db([
        _result_one(ticket),         # FOR UPDATE ticket fetch
        _result_many([]),            # no dependencies
        _result_many([busy_ticket]), # busy tickets -> file collision
        _result_one(sprint),         # _resolve_board_id lookup
    ])

    with patch("app.usecases.tickets.event_bus") as mock_bus:
        mock_bus.publish_board_event = AsyncMock()
        with pytest.raises(ValueError, match="File conflict detected"):
            await svc.claim(db, "T-CONF", actor_id=1)

    mock_bus.publish_board_event.assert_awaited_once_with(
        404, "ticket_conflict", {"ticket_id": "T-CONF", "actor_id": 1, "conflicts": [
            {"blocking_ticket_id": "T-BUSY", "overlapping_paths": ["shared.py"]}
        ]},
    )


async def test_claim_success_without_sprint_resolves_no_board():
    """ticket.sprint_id is None -> _resolve_board_id short-circuits to None
    without ever querying Sprint, and no board event is published."""
    from app.usecases import tickets as svc

    ticket = _make_mock_ticket(id="T-NOSPRINT", status="todo", sprint_id=None)

    db = _make_db([
        _result_one(ticket),   # FOR UPDATE ticket fetch
        _result_many([]),      # no dependencies
        _result_many([]),      # no busy tickets
    ])

    with (
        patch("app.usecases.tickets.event_bus") as mock_bus,
        patch("app.usecases.tickets.workspace") as mock_ws,
        patch("app.usecases.tickets.agent_stats") as mock_stats,
        patch("app.usecases.tickets.audit") as mock_audit,
    ):
        mock_bus.publish_board_event = AsyncMock()
        mock_ws.branch_name_for.return_value = "feat/T-NOSPRINT"
        mock_ws.assign_port.return_value = 9200
        mock_ws.create_worktree = MagicMock()
        mock_stats.record_action = AsyncMock()
        mock_audit.record = AsyncMock()

        result = await svc.claim(db, "T-NOSPRINT", actor_id=5)

    assert result.status == "in_progress"
    mock_bus.publish_board_event.assert_not_called()


async def test_claim_not_found_raises_domain_error():
    from app.usecases import tickets as svc

    db = _make_db([_result_one(None)])
    with pytest.raises(DomainError, match="not found"):
        await svc.claim(db, "T-MISSING", actor_id=1)


# ── submit_review ────────────────────────────────────────────────────────────

async def test_submit_review_not_found_raises_domain_error():
    from app.usecases import tickets as svc

    db = _make_db([_result_one(None)])
    with pytest.raises(DomainError, match="not found"):
        await svc.submit_review(db, "T-GONE", "sha", actor_id=1)


async def test_submit_review_sets_commit_sha_and_posts_status():
    from app.usecases import tickets as svc

    ticket = _make_mock_ticket(id="T-SR", status="in_progress")
    db = _make_db([_result_one(ticket)])

    with patch("app.usecases.tickets.github_api") as mock_gh:
        mock_gh.post_commit_status = AsyncMock()
        result = await svc.submit_review(db, "T-SR", "deadbeef123", actor_id=3)

    assert result.status == "in_review"
    assert result.commit_sha == "deadbeef123"
    mock_gh.post_commit_status.assert_awaited_once_with("deadbeef123", "pending", "In review")


# ── verify ───────────────────────────────────────────────────────────────────

async def test_verify_raises_when_worktree_unavailable():
    from app.usecases import tickets as svc
    from app.usecases.verification import WorktreeUnavailableError

    ticket = _make_mock_ticket(id="T-VF", status="in_review", assignee_id=99)
    db = _make_db([_result_one(ticket)])

    with pytest.raises(WorktreeUnavailableError):
        await svc.verify(db, "T-VF", actor_id=1, worktree_path=None)


async def test_verify_success_transitions_to_approved():
    from app.usecases import tickets as svc

    ticket = _make_mock_ticket(id="T-VF2", status="in_review", assignee_id=99, commit_sha="abc123")
    db = _make_db([_result_one(ticket)])

    fake_results = [{"id": 1, "status": "passed", "passed": True}]

    with (
        patch("app.usecases.verification.ensure_worktree_matches_commit") as mock_ensure,
        patch("app.usecases.verification.run_criteria", new=AsyncMock(return_value=fake_results)),
        patch("app.usecases.verification.raise_for_results") as mock_raise,
    ):
        result = await svc.verify(db, "T-VF2", actor_id=1, worktree_path="/fake/wt")

    mock_ensure.assert_called_once_with("/fake/wt", "abc123")
    mock_raise.assert_called_once_with(fake_results)
    assert result.status == "approved"


# ── complete ─────────────────────────────────────────────────────────────────

async def test_complete_success_releases_port_and_posts_status():
    from app.usecases import tickets as svc

    ticket = _make_mock_ticket(id="T-CMP", status="approved", assignee_id=99, commit_sha="feedface")
    ticket.assigned_port = 9333

    db = _make_db([
        _result_one(ticket),    # _get_ticket_or_404
        _result_many([]),       # no acceptance criteria -> criteria check skipped
    ])

    with (
        patch("app.usecases.tickets.workspace") as mock_ws,
        patch("app.usecases.tickets.agent_stats") as mock_stats,
        patch("app.usecases.tickets.audit") as mock_audit,
        patch("app.usecases.tickets.github_api") as mock_gh,
    ):
        mock_ws.release_port = MagicMock()
        mock_ws.cleanup_worktree = MagicMock()
        mock_stats.record_action = AsyncMock()
        mock_audit.record = AsyncMock()
        mock_gh.post_commit_status = AsyncMock()

        result = await svc.complete(db, "T-CMP", actor_id=1)

    assert result.status == "done"
    assert result.assigned_port is None
    mock_ws.release_port.assert_called_once_with(9333)
    mock_ws.cleanup_worktree.assert_called_once_with("T-CMP")
    mock_gh.post_commit_status.assert_awaited_once_with("feedface", "success", "Completed")


async def test_complete_unverified_criteria_raises_domain_error():
    from app.usecases import tickets as svc

    ticket = _make_mock_ticket(id="T-CMP2", status="approved", assignee_id=99, commit_sha="abc")
    criterion = MagicMock()
    criterion.passed = False
    criterion.commit_sha_verified = "abc"

    db = _make_db([
        _result_one(ticket),
        _result_many([criterion]),
    ])

    with pytest.raises(DomainError, match="unverified or stale"):
        await svc.complete(db, "T-CMP2", actor_id=1)


# ── reject ───────────────────────────────────────────────────────────────────

async def test_reject_normal_rejection_transitions_back_to_in_progress():
    from app.usecases import tickets as svc

    ticket = _make_mock_ticket(id="T-RJ2", status="in_review", rework_count=0, commit_sha="sha2")
    db = _make_db([_result_one(ticket)])

    with (
        patch("app.usecases.tickets.agent_stats") as mock_stats,
        patch("app.usecases.tickets.audit") as mock_audit,
        patch("app.usecases.tickets.github_api") as mock_gh,
    ):
        mock_stats.record_action = AsyncMock()
        mock_audit.record = AsyncMock()
        mock_gh.post_commit_status = AsyncMock()

        result = await svc.reject(db, "T-RJ2", actor_id=1, comment="needs work")

    assert result.status == "in_progress"
    assert result.rework_count == 1
    mock_gh.post_commit_status.assert_awaited_once_with("sha2", "failure", "Rejected – rework needed")


async def test_reject_third_rejection_auto_blocks_without_raising():
    """SCRUM-07x: reject() must swallow reject_rule's block-DomainError and
    still persist the rejection event/audit instead of propagating it."""
    from app.usecases import tickets as svc

    ticket = _make_mock_ticket(id="T-RJ", status="in_review", rework_count=2, commit_sha="sha1")
    db = _make_db([_result_one(ticket)])

    with (
        patch("app.usecases.tickets.agent_stats") as mock_stats,
        patch("app.usecases.tickets.audit") as mock_audit,
        patch("app.usecases.tickets.github_api") as mock_gh,
    ):
        mock_stats.record_action = AsyncMock()
        mock_audit.record = AsyncMock()
        mock_gh.post_commit_status = AsyncMock()

        result = await svc.reject(db, "T-RJ", actor_id=1, comment="still bad")

    assert result.status == "blocked"
    assert result.rework_count == 3
    db.commit.assert_awaited_once()
