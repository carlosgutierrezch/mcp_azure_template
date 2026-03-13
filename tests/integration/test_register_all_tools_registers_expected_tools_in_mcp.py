from mcp_server_azure.tools import TOOL_MODULES, register_all_tools


def test_register_all_tools_registers_expected_tools_in_mcp():
    """Integración: register_all_tools carga cada módulo real y registra en FastMCP."""
    from mcp.server.fastmcp import FastMCP

    mcp = FastMCP("test-server")
    register_all_tools(mcp)

    registered = list(mcp._tool_manager._tools.keys())
    assert "execute_query" in registered
    assert "get_tables" in registered
    assert "get_table_schema" in registered
    assert len(registered) == len(TOOL_MODULES)
