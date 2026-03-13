# MCP Server Azure

Standalone MCP server for read-only SQL queries against SQL Server (local) or Azure SQL databases.

## Structure

```text
mcp_server_azure/
  README.md
  LICENSE
  pyproject.toml
  requirements.txt
  .env.example
  mcp_server_azure/             # installable Python package
    __init__.py
    __main__.py                 # enables: python -m mcp_server_azure
    server.py                   # MCP bootstrap (FastMCP + tool registration)
    connection_engine.py        # SQLAlchemy engine + auth (local / Azure AD)
    clone_to_local_sql.py       # optional: clone Azure DB to local SQL Server
    tools/
      __init__.py
      common.py                 # shared validators, query helpers
      execute_query.py
      get_tables.py
      get_table_schema.py
  tests/
    unit/
    integration/
```

## Install

```bash
# Clone the repo
git clone <repo-url> mcp_server_azure
cd mcp_server_azure

# Create virtual environment
python -m venv .venv

# Activate (Windows PowerShell)
.\.venv\Scripts\activate

# Activate (bash / macOS / Linux)
source .venv/bin/activate

# Install in editable mode
pip install -e .

# Or install dependencies directly
pip install -r requirements.txt
```

## Configuration

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

### Local SQL Server

```
LOCAL_DB=true
AZURE_SQL_SERVER=localhost
AZURE_SQL_DATABASE=your_database_name
```

### Azure SQL

```
LOCAL_DB=false
AZURE_SQL_SERVER=your-server.database.windows.net
AZURE_SQL_DATABASE=your_database_name
```

## Run

```bash
python -m mcp_server_azure
```

## MCP Client Configuration

Example `mcp.json` for any MCP client (Claude Desktop, Rowboat, etc.):

```json
{
  "type": "stdio",
  "command": "python",
  "args": ["-m", "mcp_server_azure"],
  "env": {
    "LOCAL_DB": "true",
    "AZURE_SQL_SERVER": "localhost",
    "AZURE_SQL_DATABASE": "your_database_name"
  }
}
```

> Adjust `command` to point at your venv Python if needed (e.g., `.venv/Scripts/python.exe`).

## Tools

| Tool | Description |
|---|---|
| `get_tables` | List all tables in the database |
| `get_table_schema` | Get column info for a table (e.g., `"dbo.Users"`) |
| `execute_query` | Execute a read-only SELECT query |

## Query Security

- Single statement only (no batches).
- Only `SELECT` or `WITH ... SELECT`.
- Blocks write/DDL keywords (`INSERT`, `UPDATE`, `DELETE`, `CREATE`, `DROP`, etc.).
- Automatic row limiting (default 1000).
- Query timeout enforcement (default 30s).

## Tests

```bash
# Run all tests
python -m pytest tests/ -v

# Or with unittest
python -m unittest discover -s tests -p "test_*.py" -v
```

## Database Cloning (optional)

Clone Azure SQL to local SQL Server for offline development:

```bash
python -m mcp_server_azure.clone_to_local_sql
```

Flags via env vars: `CLONE_ALLOW_DROP`, `CLONE_DRY_RUN`, `CLONE_ALLOW_PARTIAL_SCHEMA`.

## License

MIT
