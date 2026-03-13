from mcp_server_azure.tools.common import _build_qualified_table_name


def test_build_qualified_name_with_schema_returns_qualified():
    schema, table, qualified = _build_qualified_table_name("hr.Employees")

    assert schema == "hr"
    assert table == "Employees"
    assert qualified == "[hr].[Employees]"
