from mcp_server_azure.server import mcp


def test_et_server_bootstrap_creates_mcp_with_correct_name():
    """Integración: mcp_server_azure.py crea FastMCP y registra tools al importar."""
    assert mcp.name == "mcp-sql-server"
