"""Integration tests for server auth configuration."""

import os
from unittest.mock import patch

import pytest


def test_stdio_transport_creates_server_without_auth():
    """When MCP_TRANSPORT=stdio, server should work without auth config."""
    env = {
        "MCP_TRANSPORT": "stdio",
    }
    with patch.dict(os.environ, env, clear=False):
        # Re-import to pick up the env changes — use fresh module
        import importlib
        import mcp_server_azure.server as srv_mod

        # Force rebuild
        original_transport = srv_mod._transport
        srv_mod._transport = "stdio"
        mcp = srv_mod._build_mcp()

        assert mcp.name == "mcp-sql-server"
        # Restore
        srv_mod._transport = original_transport


def test_http_transport_creates_server_with_auth():
    """When MCP_TRANSPORT=streamable-http, server should configure auth."""
    env = {
        "MCP_TRANSPORT": "streamable-http",
        "AUTH0_DOMAIN": "test-tenant.us.auth0.com",
        "AUTH0_AUDIENCE": "https://api.example.com",
        "MCP_PORT": "9090",
    }
    with patch.dict(os.environ, env, clear=False):
        import mcp_server_azure.server as srv_mod

        original_transport = srv_mod._transport
        srv_mod._transport = "streamable-http"
        mcp = srv_mod._build_mcp()

        assert mcp.name == "mcp-sql-server"
        assert mcp.settings.port == 9090
        assert mcp.settings.host == "0.0.0.0"
        # Restore
        srv_mod._transport = original_transport


def test_http_transport_without_auth0_domain_raises():
    """Missing AUTH0_DOMAIN should raise when using HTTP transport."""
    env = {
        "MCP_TRANSPORT": "streamable-http",
        "AUTH0_AUDIENCE": "https://api.example.com",
    }
    # Remove AUTH0_DOMAIN if present
    with patch.dict(os.environ, env, clear=False):
        os.environ.pop("AUTH0_DOMAIN", None)
        import mcp_server_azure.server as srv_mod

        original_transport = srv_mod._transport
        srv_mod._transport = "streamable-http"

        with pytest.raises(KeyError):
            srv_mod._build_mcp()

        srv_mod._transport = original_transport
