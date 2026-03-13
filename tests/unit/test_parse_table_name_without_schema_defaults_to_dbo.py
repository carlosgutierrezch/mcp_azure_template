from mcp_server_azure.tools.common import _parse_table_name


def test_parse_table_name_without_schema_defaults_to_dbo():
    schema, table = _parse_table_name("Users")

    assert schema == "dbo"
    assert table == "Users"
