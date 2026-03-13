"""
MCP Server Azure entrypoint.

Single-file bootstrap:
- creates FastMCP server
- registers tools package
- runs stdio transport

Usage:
    python -m mcp_server_azure
"""
import importlib

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("mcp-sql-server")

_tools_module = importlib.import_module(f"{__package__}.tools")
_tools_module.register_all_tools(mcp)

if __name__ == "__main__":
    mcp.run(transport="stdio")
