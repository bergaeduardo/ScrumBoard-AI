from app.domain.state_machine import DomainError, StateMachine, TicketStatus


def review_gate(ticket, actor_id) -> None:
    if actor_id == ticket.assignee_id:
        raise DomainError("Self-approval not allowed")


def reject_rule(ticket) -> None:
    ticket.rework_count = (ticket.rework_count or 0) + 1
    if ticket.rework_count >= 3:
        StateMachine().transition(ticket, TicketStatus.blocked, actor_id=None)
        raise DomainError("Max rejections reached, ticket blocked")
