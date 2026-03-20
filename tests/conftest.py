"""Shared test fixtures — mock the DB connection engine before any tool import."""

import sys
from unittest.mock import MagicMock, AsyncMock

# Mock the connection engine so tests never hit a real database.
# This must happen before any mcp_server_azure.tools module is imported,
# because common.py imports connection_engine at module load time.
mock_conn_module = MagicMock()
mock_conn_module.get_azure_engine = AsyncMock()
sys.modules["mcp_server_azure.connection_engine"] = mock_conn_module
# Also mock the bare name for backwards compat with any legacy path
sys.modules["connection_engine"] = mock_conn_module

# Ensure dotenv doesn't interfere in test runs
import os
os.environ.setdefault("MCP_TRANSPORT", "stdio")
