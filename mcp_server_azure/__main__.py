"""Allow running the MCP server with `python -m mcp_server_azure`."""

from .server import mcp

mcp.run(transport="stdio")
