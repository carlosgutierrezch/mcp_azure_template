from mcp_server_azure.tools.common import _validate_read_only_query

def test_validate_query_with_simple_select_returns_query():
    query = "SELECT TOP 10 * FROM dbo.Users"
    
    result = _validate_read_only_query(query)

    assert result == 'SELECT TOP 10 * FROM dbo.Users'
    
if __name__ == "__main__":
    test_validate_query_with_simple_select_returns_query()
