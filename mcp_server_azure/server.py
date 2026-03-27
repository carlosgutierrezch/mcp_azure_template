"""
MCP Server Azure entrypoint.

Single-file bootstrap:
- creates FastMCP server
- registers tools package
- supports stdio (default) and streamable-http transports
- configures Entra ID JWT validation when running over HTTP

Usage:
    python -m mcp_server_azure
"""

import importlib
import os

from dotenv import load_dotenv

load_dotenv()

from mcp.server.fastmcp import FastMCP

_transport = os.getenv("MCP_TRANSPORT", "stdio")


def _build_mcp() -> FastMCP:
    """Build FastMCP instance with optional auth for HTTP transport."""
    if _transport == "streamable-http":
        from mcp.server.auth.settings import AuthSettings
        from .auth import EntraTokenVerifier

        tenant_id = os.environ.get("ENTRA_TENANT_ID")
        client_id = os.environ.get("ENTRA_CLIENT_ID")
        if not tenant_id or not client_id:
            missing = [v for v in ("ENTRA_TENANT_ID", "ENTRA_CLIENT_ID")
                       if not os.environ.get(v)]
            raise ValueError(
                f"HTTP transport requires environment variable(s): {', '.join(missing)}"
            )
        port = int(os.getenv("MCP_PORT", "8080"))
        public_url = os.getenv("MCP_PUBLIC_URL", f"https://localhost:{port}")

        token_verifier = EntraTokenVerifier(tenant_id, client_id)
        auth_settings = AuthSettings(
            issuer_url=f"https://login.microsoftonline.com/{tenant_id}/v2.0",
            resource_server_url=public_url,
            required_scopes=[],
        )

        return FastMCP(
            "mcp-sql-server",
            auth=auth_settings,
            token_verifier=token_verifier,
            host="0.0.0.0",
            port=port,
        )

    return FastMCP("mcp-sql-server")


mcp = _build_mcp()

_tools_module = importlib.import_module(f"{__package__}.tools")
_tools_module.register_all_tools(mcp)

if __name__ == "__main__":
    mcp.run(transport=_transport)
