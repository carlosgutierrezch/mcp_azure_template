from mcp_server_azure.tools.common import _build_qualified_table_name


def test_build_qualified_name_without_schema_returns_dbo_qualified():
    schema, table, qualified = _build_qualified_table_name("Users")

    assert schema == "dbo"
    assert table == "Users"
    assert qualified == "[dbo].[Users]"
