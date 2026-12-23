"""
test_brief_tools.py - SCRUM-078 acceptance tests
TDD: write RED first, then implement until GREEN.
"""
import inspect

import httpx
import pytest
import respx

_API = "http://localhost:8000"


@pytest.mark.asyncio
async def test_brief_tools_registered():
    """wait_for_transition, verify_ticket y post_comment deben estar registradas en el MCP."""
    from server import mcp

    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    assert "wait_for_transition" in tool_names, "wait_for_transition no está registrada"
    assert "verify_ticket" in tool_names, "verify_ticket no está registrada"
    assert "post_comment" in tool_names, "post_comment no está registrada"


def test_no_actor_id_and_no_generic_status():
    """update_ticket_status fue eliminada; ninguna tool acepta actor_id."""
    import tools.coordination as c_mod
    import tools.tickets as t_mod

    assert not hasattr(t_mod, "update_ticket_status"), (
        "update_ticket_status debe ser eliminada de tools.tickets"
    )

    for mod in (t_mod, c_mod):
        for name, fn in inspect.getmembers(mod, inspect.isfunction):
            if name.startswith("_"):
                continue
            sig = inspect.signature(fn)
            assert "actor_id" not in sig.parameters, (
                f"{mod.__name__}.{name} todavía acepta actor_id"
            )


@pytest.mark.asyncio
@respx.mock
async def test_mutations_send_idempotency_key():
    """Cada función mutante envía el header Idempotency-Key generado automáticamente."""
    from tools.tickets import (
        claim_ticket,
        complete_ticket,
        create_ticket,
        post_comment,
        reject_ticket,
        submit_review_ticket,
    )

    dummy = {"id": "SCRUM-001", "status": "done"}

    respx.post(f"{_API}/tickets/SCRUM-001/claim").mock(
        return_value=httpx.Response(200, json=dummy)
    )
    respx.post(f"{_API}/tickets/SCRUM-001/submit_review").mock(
        return_value=httpx.Response(200, json=dummy)
    )
    respx.post(f"{_API}/tickets/SCRUM-001/complete").mock(
        return_value=httpx.Response(200, json=dummy)
    )
    respx.post(f"{_API}/tickets/SCRUM-001/reject").mock(
        return_value=httpx.Response(200, json=dummy)
    )
    respx.post(f"{_API}/tickets").mock(return_value=httpx.Response(201, json=dummy))
    respx.post(f"{_API}/tickets/SCRUM-001/comments").mock(
        return_value=httpx.Response(201, json=dummy)
    )

    await claim_ticket("SCRUM-001")
    assert respx.calls.last.request.headers.get("Idempotency-Key"), (
        "claim_ticket no envía Idempotency-Key"
    )

    await submit_review_ticket("SCRUM-001", commit_sha="abc123")
    assert respx.calls.last.request.headers.get("Idempotency-Key"), (
        "submit_review_ticket no envía Idempotency-Key"
    )

    await complete_ticket("SCRUM-001")
    assert respx.calls.last.request.headers.get("Idempotency-Key"), (
        "complete_ticket no envía Idempotency-Key"
    )

    await reject_ticket("SCRUM-001", comment="no aprobado")
    assert respx.calls.last.request.headers.get("Idempotency-Key"), (
        "reject_ticket no envía Idempotency-Key"
    )

    await create_ticket("SCRUM-099", ticket_type="story", title="Test")
    assert respx.calls.last.request.headers.get("Idempotency-Key"), (
        "create_ticket no envía Idempotency-Key"
    )

    await post_comment("SCRUM-001", comment="LGTM!")
    assert respx.calls.last.request.headers.get("Idempotency-Key"), (
        "post_comment no envía Idempotency-Key"
    )
