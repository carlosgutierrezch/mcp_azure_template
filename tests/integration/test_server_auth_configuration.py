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
        import importlib
        import mcp_server_azure.server as srv_mod

        original_transport = srv_mod._transport
        srv_mod._transport = "stdio"
        mcp = srv_mod._build_mcp()

        assert mcp.name == "mcp-sql-server"
        srv_mod._transport = original_transport


def test_http_transport_creates_server_with_auth():
    """When MCP_TRANSPORT=streamable-http, server should configure auth."""
    env = {
        "MCP_TRANSPORT": "streamable-http",
        "ENTRA_TENANT_ID": "956cd31d-b80d-48be-93a9-2a68c62bda55",
        "ENTRA_CLIENT_ID": "test-client-id-00000",
        "MCP_PORT": "9090",
        "MCP_PUBLIC_URL": "https://mcp.example.com",
    }
    with patch.dict(os.environ, env, clear=False):
        import mcp_server_azure.server as srv_mod

        original_transport = srv_mod._transport
        srv_mod._transport = "streamable-http"
        mcp = srv_mod._build_mcp()

        assert mcp.name == "mcp-sql-server"
        assert mcp.settings.port == 9090
        assert mcp.settings.host == "0.0.0.0"
        srv_mod._transport = original_transport


def test_http_transport_without_tenant_id_raises():
    """Missing ENTRA_TENANT_ID should raise when using HTTP transport."""
    env = {
        "MCP_TRANSPORT": "streamable-http",
        "ENTRA_CLIENT_ID": "test-client-id-00000",
    }
    with patch.dict(os.environ, env, clear=False):
        os.environ.pop("ENTRA_TENANT_ID", None)
        import mcp_server_azure.server as srv_mod

        original_transport = srv_mod._transport
        srv_mod._transport = "streamable-http"

        with pytest.raises(ValueError, match="ENTRA_TENANT_ID"):
            srv_mod._build_mcp()

        srv_mod._transport = original_transport
