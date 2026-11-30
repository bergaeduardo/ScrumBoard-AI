import os
import pytest
import respx
import httpx


@pytest.mark.asyncio
@respx.mock
async def test_auto_assign_tool_calls_api():
    from tools.coordination import auto_assign_ticket

    respx.post("http://localhost:8000/tickets/SCRUM-001/auto-assign").mock(
        return_value=httpx.Response(200, json={"agent_id": 42, "score": 0.85})
    )

    result = await auto_assign_ticket("SCRUM-001")
    assert result["agent_id"] == 42
    assert result["score"] == 0.85


@pytest.mark.asyncio
@respx.mock
async def test_conflict_report_returns_pairs():
    from tools.coordination import get_conflict_report

    mock_conflicts = [
        {"ticket_a": "SCRUM-001", "ticket_b": "SCRUM-002", "overlapping_paths": ["api/app/models.py"]},
    ]
    respx.get("http://localhost:8000/boards/1/conflicts").mock(
        return_value=httpx.Response(200, json=mock_conflicts)
    )

    result = await get_conflict_report(board_id=1)
    assert len(result) == 1
    assert result[0]["ticket_a"] == "SCRUM-001"
    assert result[0]["ticket_b"] == "SCRUM-002"
    assert "overlapping_paths" in result[0]


@pytest.mark.asyncio
async def test_server_now_has_15_tools():
    from server import mcp

    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    assert len(tools) == 15
    assert {"auto_assign_ticket", "get_conflict_report", "subscribe_to_board"}.issubset(tool_names)


@pytest.mark.asyncio
@respx.mock
async def test_missing_token_still_returns_mcp_error():
    """With missing AGENT_TOKEN, coordination tools return structured error, no crash."""
    import os
    from tools.coordination import auto_assign_ticket

    original = os.environ.pop("AGENT_TOKEN", None)
    try:
        respx.post("http://localhost:8000/tickets/SCRUM-001/auto-assign").mock(
            return_value=httpx.Response(401, json={"detail": "Unauthorized"})
        )
        result = await auto_assign_ticket("SCRUM-001")
        assert result.get("code") == "AUTH_ERROR"
    finally:
        if original is not None:
            os.environ["AGENT_TOKEN"] = original
