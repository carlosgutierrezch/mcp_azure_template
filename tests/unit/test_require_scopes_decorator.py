"""Tests for the require_scopes decorator."""

import json
from unittest.mock import patch, MagicMock

import pytest

from mcp.server.auth.provider import AccessToken
from mcp_server_azure.auth import require_scopes


def _make_access_token(scopes):
    return AccessToken(
        token="test-token",
        client_id="client-abc",
        scopes=scopes,
        expires_at=None,
    )


@require_scopes("query:read")
async def _dummy_tool(value: str = "ok") -> str:
    return value


@require_scopes("schema:read")
async def _another_tool() -> str:
    return "schema"


@pytest.mark.asyncio
async def test_no_token_allows_execution():
    """Stdio mode — no auth context, should pass through."""
    with patch("mcp_server_azure.auth.get_access_token", return_value=None):
        result = await _dummy_tool("hello")
    assert result == "hello"


@pytest.mark.asyncio
async def test_sufficient_scopes_allows_execution():
    token = _make_access_token(["query:read", "schema:read"])
    with patch("mcp_server_azure.auth.get_access_token", return_value=token):
        result = await _dummy_tool("works")
    assert result == "works"


@pytest.mark.asyncio
async def test_admin_scope_bypasses_all():
    token = _make_access_token(["admin"])
    with patch("mcp_server_azure.auth.get_access_token", return_value=token):
        result = await _dummy_tool("admin-ok")
    assert result == "admin-ok"


@pytest.mark.asyncio
async def test_insufficient_scopes_returns_forbidden():
    token = _make_access_token(["hr:read"])
    with patch("mcp_server_azure.auth.get_access_token", return_value=token):
        result = await _dummy_tool()
    parsed = json.loads(result)
    assert parsed["code"] == "FORBIDDEN"
    assert "query:read" in parsed["error"]


@pytest.mark.asyncio
async def test_empty_scopes_returns_forbidden():
    token = _make_access_token([])
    with patch("mcp_server_azure.auth.get_access_token", return_value=token):
        result = await _another_tool()
    parsed = json.loads(result)
    assert parsed["code"] == "FORBIDDEN"


@pytest.mark.asyncio
async def test_decorator_preserves_function_name():
    assert _dummy_tool.__name__ == "_dummy_tool"
    assert _another_tool.__name__ == "_another_tool"
