from fastmcp import FastMCP
from tools.agents import get_agent_stats as _get_agent_stats
from tools.boards import list_boards as _list_boards
from tools.coordination import (
    auto_assign_ticket as _auto_assign_ticket,
    get_conflict_report as _get_conflict_report,
    subscribe_to_board as _subscribe_to_board,
)
from tools.sprints import get_sprint_summary as _get_sprint_summary, generate_sprint_report as _generate_sprint_report
from tools.tickets import (
    list_tickets as _list_tickets,
    claim_ticket as _claim_ticket,
    submit_review_ticket as _submit_review_ticket,
    complete_ticket as _complete_ticket,
    reject_ticket as _reject_ticket,
    create_ticket as _create_ticket,
    search_tickets as _search_tickets,
    verify_ticket as _verify_ticket,
    get_ticket as _get_ticket,
    wait_for_transition as _wait_for_transition,
    post_comment as _post_comment,
)

mcp = FastMCP("ScrumBoard-AI")


@mcp.tool()
async def list_boards() -> list[dict]:
    return await _list_boards()


@mcp.tool()
async def list_tickets(board_id: int, status: str | None = None) -> list[dict]:
    return await _list_tickets(board_id, status)


@mcp.tool()
async def claim_ticket(ticket_id: str) -> dict:
    return await _claim_ticket(ticket_id)


@mcp.tool()
async def submit_review_ticket(ticket_id: str, commit_sha: str) -> dict:
    return await _submit_review_ticket(ticket_id, commit_sha)


@mcp.tool()
async def complete_ticket(ticket_id: str) -> dict:
    return await _complete_ticket(ticket_id)


@mcp.tool()
async def reject_ticket(ticket_id: str, comment: str) -> dict:
    return await _reject_ticket(ticket_id, comment)


@mcp.tool()
async def create_ticket(
    ticket_id: str,
    ticket_type: str,
    title: str,
    sprint_id: int | None = None,
    body: str | None = None,
    estimate: str | None = None,
) -> dict:
    return await _create_ticket(ticket_id, ticket_type, title, sprint_id, body, estimate)


@mcp.tool()
async def search_tickets(query: str, top_n: int = 5) -> list[dict]:
    return await _search_tickets(query, top_n)


@mcp.tool()
async def verify_ticket(ticket_id: str) -> dict:
    return await _verify_ticket(ticket_id)


@mcp.tool()
async def get_ticket(ticket_id: str) -> dict:
    return await _get_ticket(ticket_id)


@mcp.tool()
async def wait_for_transition(
    ticket_id: str, target_status: str, timeout_s: int = 60
) -> dict:
    return await _wait_for_transition(ticket_id, target_status, timeout_s)


@mcp.tool()
async def post_comment(ticket_id: str, comment: str) -> dict:
    return await _post_comment(ticket_id, comment)


@mcp.tool()
async def get_agent_stats(agent_id: int) -> dict:
    return await _get_agent_stats(agent_id)


@mcp.tool()
async def get_sprint_summary(sprint_id: int) -> dict:
    return await _get_sprint_summary(sprint_id)


@mcp.tool()
async def generate_sprint_report(sprint_id: int) -> dict:
    return await _generate_sprint_report(sprint_id)


@mcp.tool()
async def auto_assign_ticket(ticket_id: str) -> dict:
    return await _auto_assign_ticket(ticket_id)


@mcp.tool()
async def get_conflict_report(board_id: int) -> list[dict]:
    return await _get_conflict_report(board_id)


@mcp.tool()
async def subscribe_to_board(board_id: int) -> dict:
    return await _subscribe_to_board(board_id)


if __name__ == "__main__":
    mcp.run()
