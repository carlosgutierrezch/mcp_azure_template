from mcp_server_azure.tools.common import _parse_table_name


def test_parse_table_name_with_schema_returns_both():
    schema, table = _parse_table_name("hr.Employees")

    assert schema == "hr"
    assert table == "Employees"
