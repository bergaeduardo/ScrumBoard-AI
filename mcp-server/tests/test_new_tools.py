import pytest
import respx
import httpx


_API = "http://localhost:8000"


@pytest.mark.asyncio
async def test_new_tools_registered():
    from server import mcp

    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    assert "create_ticket" in tool_names
    assert "wait_for_transition" in tool_names
    assert "verify_ticket" in tool_names
    assert "post_comment" in tool_names
    assert "get_sprint_summary" in tool_names
    assert "update_ticket_status" not in tool_names


@pytest.mark.asyncio
@respx.mock
async def test_create_ticket_tool():
    from tools.tickets import create_ticket

    created = {
        "id": "SCRUM-099",
        "title": "New test ticket",
        "status": "todo",
        "type": "story",
        "sprint_id": None,
    }
    respx.post(f"{_API}/tickets").mock(return_value=httpx.Response(201, json=created))

    result = await create_ticket(
        ticket_id="SCRUM-099",
        ticket_type="story",
        title="New test ticket",
        estimate="M",
    )
    assert result["id"] == "SCRUM-099"
    assert result["title"] == "New test ticket"
    assert result["status"] == "todo"


@pytest.mark.asyncio
@respx.mock
async def test_wait_for_transition_tool():
    from tools.tickets import wait_for_transition

    respx.get(f"{_API}/tickets/SCRUM-010").mock(
        return_value=httpx.Response(200, json={"id": "SCRUM-010", "status": "done"})
    )

    result = await wait_for_transition(ticket_id="SCRUM-010", target_status="done", timeout_s=1)
    assert result["status"] == "done"


@pytest.mark.asyncio
@respx.mock
async def test_get_sprint_summary_tool():
    from tools.sprints import get_sprint_summary

    summary = {
        "sprint_id": 7,
        "goal": "Phase 4 delivery",
        "status": "active",
        "total": 10,
        "done": 4,
        "in_progress": 3,
        "in_review": 1,
        "todo": 2,
        "blocked": 0,
    }
    respx.get(f"{_API}/sprints/7/summary").mock(return_value=httpx.Response(200, json=summary))

    result = await get_sprint_summary(sprint_id=7)
    assert result["sprint_id"] == 7
    assert result["total"] == 10
    assert result["done"] == 4
    assert result["in_progress"] == 3
