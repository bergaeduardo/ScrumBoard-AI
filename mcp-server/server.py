from fastmcp import FastMCP
from tools.boards import list_boards as _list_boards
from tools.tickets import (
    list_tickets as _list_tickets,
    claim_ticket as _claim_ticket,
    submit_review_ticket as _submit_review_ticket,
    complete_ticket as _complete_ticket,
    reject_ticket as _reject_ticket,
)

mcp = FastMCP("ScrumBoard-AI")


@mcp.tool()
async def list_boards() -> list[dict]:
    return await _list_boards()


@mcp.tool()
async def list_tickets(board_id: int, status: str | None = None) -> list[dict]:
    return await _list_tickets(board_id, status)


@mcp.tool()
async def claim_ticket(ticket_id: str, actor_id: int) -> dict:
    return await _claim_ticket(ticket_id, actor_id)


@mcp.tool()
async def submit_review_ticket(ticket_id: str, actor_id: int, commit_sha: str) -> dict:
    return await _submit_review_ticket(ticket_id, actor_id, commit_sha)


@mcp.tool()
async def complete_ticket(ticket_id: str, actor_id: int) -> dict:
    return await _complete_ticket(ticket_id, actor_id)


@mcp.tool()
async def reject_ticket(ticket_id: str, actor_id: int, comment: str) -> dict:
    return await _reject_ticket(ticket_id, actor_id, comment)


if __name__ == "__main__":
    mcp.run()
