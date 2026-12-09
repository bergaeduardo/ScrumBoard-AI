import pytest
import respx
import httpx


@pytest.mark.asyncio
async def test_server_starts_and_lists_tools():
    from server import mcp

    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    assert len(tools) == 17
    assert {
        "list_boards",
        "list_tickets",
        "claim_ticket",
        "submit_review_ticket",
        "complete_ticket",
        "reject_ticket",
    }.issubset(tool_names)


@pytest.mark.asyncio
@respx.mock
async def test_list_tickets_filtered_by_status():
    from tools.tickets import list_tickets

    mock_tickets = [
        {"id": "SCRUM-001", "status": "in_progress", "assignee_id": 2},
        {"id": "SCRUM-002", "status": "in_progress", "assignee_id": 3},
    ]
    respx.get("http://localhost:8000/boards/1/tickets").mock(
        return_value=httpx.Response(200, json=mock_tickets)
    )

    result = await list_tickets(board_id=1, status="in_progress")

    assert len(result) == 2
    assert all(t["status"] == "in_progress" for t in result)


@pytest.mark.asyncio
@respx.mock
async def test_claim_ticket_calls_api():
    from tools.tickets import claim_ticket

    ticket_id = "SCRUM-005"
    updated_ticket = {"id": ticket_id, "status": "in_progress"}

    claim_route = respx.post(f"http://localhost:8000/tickets/{ticket_id}/claim").mock(
        return_value=httpx.Response(200, json=updated_ticket)
    )

    result = await claim_ticket(ticket_id)

    assert claim_route.called
    assert result["id"] == ticket_id


@pytest.mark.asyncio
@respx.mock
async def test_complete_blocked_by_review_gate():
    from tools.tickets import complete_ticket

    ticket_id = "SCRUM-007"

    respx.post(f"http://localhost:8000/tickets/{ticket_id}/transition").mock(
        return_value=httpx.Response(403, json={"detail": "Review gate not passed"})
    )

    with pytest.raises(httpx.HTTPStatusError):
        await complete_ticket(ticket_id)
