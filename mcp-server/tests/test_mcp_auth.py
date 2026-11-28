import pytest
import respx
import httpx


@pytest.mark.asyncio
@respx.mock
async def test_agent_token_forwarded_as_bearer(monkeypatch):
    monkeypatch.setenv("AGENT_TOKEN", "test-secret-token")

    from tools.duplicates import find_duplicates

    route = respx.post("http://localhost:8000/tickets/find-duplicates").mock(
        return_value=httpx.Response(200, json=[])
    )

    await find_duplicates("any title")

    assert route.called
    assert route.calls[0].request.headers["Authorization"] == "Bearer test-secret-token"


@pytest.mark.asyncio
async def test_missing_token_returns_mcp_error(monkeypatch):
    monkeypatch.delenv("AGENT_TOKEN", raising=False)

    from tools.duplicates import find_duplicates

    result = await find_duplicates("any title")

    assert isinstance(result, dict)
    assert "error" in result
    assert result["code"] == "AUTH_ERROR"


@pytest.mark.asyncio
@respx.mock
async def test_find_duplicates_returns_top3(monkeypatch):
    monkeypatch.setenv("AGENT_TOKEN", "test-token")

    from tools.duplicates import find_duplicates

    mock_results = [
        {"id": "SCRUM-001", "title": "Fix login bug", "cosine_similarity": 0.93},
        {"id": "SCRUM-002", "title": "Login page error", "cosine_similarity": 0.90},
        {"id": "SCRUM-003", "title": "Auth failure on login", "cosine_similarity": 0.87},
    ]
    respx.post("http://localhost:8000/tickets/find-duplicates").mock(
        return_value=httpx.Response(200, json=mock_results)
    )

    result = await find_duplicates("Login bug fix")

    assert len(result) == 3
    assert all("cosine_similarity" in r for r in result)
    assert all(r["cosine_similarity"] >= 0.85 for r in result)


@pytest.mark.asyncio
@respx.mock
async def test_find_duplicates_empty_below_threshold(monkeypatch):
    monkeypatch.setenv("AGENT_TOKEN", "test-token")

    from tools.duplicates import find_duplicates

    mock_results = [
        {"id": "SCRUM-010", "title": "Unrelated feature A", "cosine_similarity": 0.72},
        {"id": "SCRUM-011", "title": "Unrelated feature B", "cosine_similarity": 0.80},
    ]
    respx.post("http://localhost:8000/tickets/find-duplicates").mock(
        return_value=httpx.Response(200, json=mock_results)
    )

    result = await find_duplicates("Some new ticket")

    assert result == []
