"""Pure domain tests — no DB required."""
import pytest

from app.domain.dag import validate_dag
from app.domain.rules import reject_rule, review_gate
from app.domain.state_machine import (
    CyclicDependencyError,
    DomainError,
    StateMachine,
    TicketStatus,
)


class SimpleTicket:
    def __init__(self, status="todo", assignee_id=None, rework_count=0):
        self.status = status
        self.assignee_id = assignee_id
        self.rework_count = rework_count


# ---------------------------------------------------------------------------
# AC-1: Valid and invalid transitions
# ---------------------------------------------------------------------------

VALID_PATHS = [
    ("todo", "in_progress"),
    ("in_progress", "in_review"),
    ("in_progress", "todo"),
    ("in_review", "done"),
    ("in_review", "blocked"),
    ("in_review", "in_progress"),
    ("blocked", "in_progress"),
]


@pytest.mark.parametrize("from_status,to_status", VALID_PATHS)
def test_valid_and_invalid_transitions(from_status, to_status):
    sm = StateMachine()
    ticket = SimpleTicket(status=from_status)
    sm.transition(ticket, TicketStatus(to_status), actor_id="any")
    assert ticket.status == to_status


def test_invalid_transition_raises_domain_error():
    sm = StateMachine()
    ticket = SimpleTicket(status="todo")
    with pytest.raises(DomainError, match="todo → done"):
        sm.transition(ticket, TicketStatus.done, actor_id="any")


# ---------------------------------------------------------------------------
# AC-2: Review gate rejects self-approval
# ---------------------------------------------------------------------------

def test_review_gate_rejects_self_approval():
    ticket = SimpleTicket(assignee_id="user1")
    with pytest.raises(DomainError, match="Self-approval not allowed"):
        review_gate(ticket, actor_id="user1")


def test_review_gate_allows_different_actor():
    ticket = SimpleTicket(assignee_id="user1")
    review_gate(ticket, actor_id="user2")  # should not raise


# ---------------------------------------------------------------------------
# AC-3: Third reject increments rework_count to 3 and blocks ticket
# ---------------------------------------------------------------------------

def test_third_reject_blocks_ticket():
    ticket = SimpleTicket(status="in_review", rework_count=2)
    with pytest.raises(DomainError, match="Max rejections reached"):
        reject_rule(ticket)
    assert ticket.rework_count == 3
    assert ticket.status == TicketStatus.blocked.value


def test_second_reject_does_not_block():
    ticket = SimpleTicket(status="in_review", rework_count=1)
    reject_rule(ticket)
    assert ticket.rework_count == 2
    assert ticket.status == "in_review"


# ---------------------------------------------------------------------------
# AC-4: DAG validator raises CyclicDependencyError for cycles
# ---------------------------------------------------------------------------

def test_dag_rejects_cycle():
    # A → B → C → A forms a cycle
    all_tickets = {
        "A": {"depends_on": ["B"]},
        "B": {"depends_on": ["C"]},
        "C": {"depends_on": []},
    }
    with pytest.raises(CyclicDependencyError):
        validate_dag("C", ["A"], all_tickets)


def test_dag_accepts_valid_graph():
    all_tickets = {
        "A": {"depends_on": []},
        "B": {"depends_on": ["A"]},
    }
    validate_dag("C", ["B"], all_tickets)  # C → B → A, no cycle
