from enum import Enum


class DomainError(Exception):
    pass


class CyclicDependencyError(Exception):
    pass


class TicketStatus(str, Enum):
    todo = "todo"
    in_progress = "in_progress"
    in_review = "in_review"
    approved = "approved"
    done = "done"
    blocked = "blocked"
    cancelled = "cancelled"


VALID_TRANSITIONS: dict[TicketStatus, list[TicketStatus]] = {
    # SCRUM-104: un humano puede desbloquear (blocked->todo) y cancelar un ticket
    # desde todo/in_progress/blocked, no solo desde in_review.
    TicketStatus.todo: [TicketStatus.in_progress, TicketStatus.cancelled],
    TicketStatus.in_progress: [TicketStatus.in_review, TicketStatus.todo, TicketStatus.cancelled],
    TicketStatus.in_review: [TicketStatus.approved, TicketStatus.done, TicketStatus.blocked, TicketStatus.in_progress, TicketStatus.cancelled],
    TicketStatus.approved: [TicketStatus.done],
    TicketStatus.done: [],
    TicketStatus.blocked: [TicketStatus.in_progress, TicketStatus.todo, TicketStatus.cancelled],
    TicketStatus.cancelled: [],
}


class StateMachine:
    def transition(self, ticket, new_status: TicketStatus, actor_id) -> None:
        current = TicketStatus(ticket.status)
        if new_status not in VALID_TRANSITIONS[current]:
            raise DomainError(f"Invalid transition: {current.value} → {new_status.value}")
        ticket.status = new_status.value
