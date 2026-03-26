"""Allow running the MCP server with `python -m mcp_server_azure`."""

from .server import mcp, _transport

mcp.run(transport=_transport)
