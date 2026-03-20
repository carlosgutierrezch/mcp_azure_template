"""Allow running the MCP server with `python -m mcp_server_azure`."""

import os

from dotenv import load_dotenv

load_dotenv()

from .server import mcp

_transport = os.getenv("MCP_TRANSPORT", "stdio")
mcp.run(transport=_transport)
