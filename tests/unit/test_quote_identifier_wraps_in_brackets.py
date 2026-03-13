from mcp_server_azure.tools.common import _quote_identifier


def test_quote_identifier_wraps_in_brackets():
    assert _quote_identifier("Users") == "[Users]"
    assert _quote_identifier("dbo") == "[dbo]"
