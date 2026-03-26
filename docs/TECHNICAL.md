# MCP ET Server — Technical Documentation

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Module Map](#2-module-map)
3. [Module Deep Dive](#3-module-deep-dive)
4. [How Modules Connect](#4-how-modules-connect)
5. [Authentication & Authorization Flow](#5-authentication--authorization-flow)
6. [Current Limitation: Token in JSON](#6-current-limitation-token-in-json)
7. [Proposed: Table-Level Access Control](#7-proposed-table-level-access-control)
8. [Implementation Plan](#8-implementation-plan)

---

## 1. Project Overview

```
mcp_server_azure/
  __init__.py            # Package marker
  __main__.py            # Entry point: python -m mcp_server_azure
  server.py              # Bootstraps FastMCP + Entra ID auth
  auth.py                # JWT verification + @require_scopes decorator
  connection_engine.py   # SQLAlchemy engine (local or Azure SQL)
  tools/
    __init__.py          # Dynamic tool registry
    common.py            # SQL validation, execution, formatting
    execute_query.py     # Tool: run arbitrary SELECT queries
    get_tables.py        # Tool: list all tables
    get_table_schema.py  # Tool: show columns of a table
    get_user_assignments.py  # Tool: HR dedication data
```

**94 tests**, all passing. 7 external dependencies. 4 RBAC roles.

---

## 2. Module Map

```
                    __main__.py
                        |
                        | imports mcp, _transport
                        v
                    server.py
                    _build_mcp()
                   /            \
                  /              \
           auth.py          tools/__init__.py
       EntraTokenVerifier    register_all_tools()
       require_scopes()           |
              ^                   | dynamically imports
              |                   v
              |         +---------+---------+---------+
              |         |         |         |         |
              +-----> execute  get_     get_table  get_user
                      _query   tables   _schema    _assignments
                         \       |         |         /
                          \      |         |        /
                           v     v         v       v
                          tools/common.py
                          SQL validation + execution
                                  |
                                  v
                          connection_engine.py
                          SQLAlchemy + managed identity
                                  |
                                  v
                           Azure SQL Database
```

---

## 3. Module Deep Dive

### 3.1 `__main__.py` (5 lines)

The entry point. Just imports the built `mcp` instance and `_transport` from
`server.py` and calls `mcp.run()`. Ensures both modules agree on the transport.

```
python -m mcp_server_azure  →  __main__.py  →  server.mcp.run(transport=_transport)
```

### 3.2 `server.py` (61 lines)

The bootstrap module. Reads `MCP_TRANSPORT` from `.env` at import time. Builds
the FastMCP instance via `_build_mcp()`:

- **stdio mode**: Creates a plain `FastMCP("mcp-sql-server")`. No auth.
- **streamable-http mode**: Creates `EntraTokenVerifier`, `AuthSettings`, and
  passes both to `FastMCP`. The MCP SDK then wraps every HTTP request with:
  1. `BearerAuthBackend` — extracts and validates the JWT
  2. `AuthContextMiddleware` — stores the token in a context variable
  3. `RequireAuthMiddleware` — checks `required_scopes` (empty = any valid token)

After building, it dynamically imports `tools` and calls `register_all_tools(mcp)`.

### 3.3 `auth.py` (116 lines)

Two components:

**`EntraTokenVerifier`** — Implements the MCP SDK `TokenVerifier` protocol.
- Downloads JWKS public keys from `login.microsoftonline.com/{tenant}/discovery/v2.0/keys`
- Validates RS256 signature, audience (client_id), issuer (v1 or v2), and expiry
- Extracts `roles` claim from the JWT as the user's scopes
- Returns `AccessToken(token, client_id, scopes, expires_at)` or `None`

**`require_scopes(*required_scopes)`** — Decorator for per-tool authorization.
- No token (stdio mode) → allow through
- Token has `admin` → allow through
- Token has at least one of `required_scopes` → allow through
- Otherwise → return `{"error": "...", "code": "FORBIDDEN"}`

### 3.4 `connection_engine.py` (116 lines)

Singleton SQLAlchemy engine factory.

- **Local mode** (`LOCAL_DB=true`): Windows auth, `Trusted_Connection=yes`, no encryption.
  For development against a local SQL Server clone.
- **Azure mode** (`LOCAL_DB=false`): Uses `DefaultAzureCredential` to get an Azure SQL
  access token. Injects the token via SQLAlchemy's `do_connect` event on every new
  DBAPI connection. The token refreshes automatically (managed identity on the VM).

Connection pooling: `pool_pre_ping=True`, `pool_recycle=2700s` (45 min).

### 3.5 `tools/__init__.py` (13 lines)

Maintains a list of tool module names:
```python
TOOL_MODULES = ["execute_query", "get_tables", "get_table_schema", "get_user_assignments"]
```

`register_all_tools(mcp)` imports each module and calls `module.register(mcp)`.
Each tool module exposes a `register(mcp)` function that does `mcp.tool()(handler)`.

### 3.6 `tools/common.py` (256 lines)

The shared brain. Four layers:

| Layer | Functions | Purpose |
|-------|-----------|---------|
| Validation | `_validate_read_only_query`, `_validate_identifier`, `_parse_table_name` | SQL injection prevention, read-only enforcement |
| Sanitization | `_remove_sql_comments_and_literals` | Strips comments/strings before keyword checks |
| Execution | `_execute_and_fetch`, `_execute_and_fetch_limited` | Batched fetching with truncation and timeout |
| Formatting | `_format_query_result`, `_error_response` | JSON output standardization |

Blocked keywords: `INSERT, UPDATE, DELETE, MERGE, DROP, ALTER, CREATE, TRUNCATE, EXEC, EXECUTE, GRANT, REVOKE, DENY, INTO`

### 3.7 Tool Modules

| Tool | File | Scope | What it does |
|------|------|-------|-------------|
| `execute_query` | 55 lines | `query.read` | Validates and runs arbitrary SELECT/WITH queries |
| `get_tables` | 45 lines | `schema.read` | Lists all `BASE TABLE` from `INFORMATION_SCHEMA.TABLES` |
| `get_table_schema` | 55 lines | `schema.read` | Lists columns from `INFORMATION_SCHEMA.COLUMNS` for a table |
| `get_user_assignments` | 75 lines | `hr.read` | Joins `Users` + `ProjectTeam` + `Projects` for dedication data |

---

## 4. How Modules Connect

### Request lifecycle (HTTP mode)

```
1. Client sends POST /mcp/ with Authorization: Bearer <JWT>
         |
2. Caddy terminates TLS, forwards to localhost:8080
         |
3. MCP SDK middleware:
   a. BearerAuthBackend.authenticate()
      → calls EntraTokenVerifier.verify_token(jwt)
      → downloads JWKS, validates RS256 signature
      → returns AccessToken(scopes=["query.read", "schema.read"])
   b. AuthContextMiddleware stores token in contextvars
   c. RequireAuthMiddleware checks required_scopes=[] (passes any valid token)
         |
4. FastMCP routes the JSON-RPC method to the tool handler
         |
5. Tool handler (e.g., execute_query):
   a. @require_scopes("query.read") checks token.scopes
   b. _validate_read_only_query(query) blocks dangerous SQL
   c. get_azure_engine() returns singleton SQLAlchemy engine
   d. Engine injects fresh Azure token via do_connect event
   e. _execute_and_fetch_limited() runs query with batching
   f. _format_query_result() serializes to JSON
         |
6. FastMCP returns JSON-RPC response to client
```

### Request lifecycle (stdio mode)

```
1. MCP client spawns: python -m mcp_server_azure
         |
2. Communication via stdin/stdout (JSON-RPC)
         |
3. No auth middleware (no HTTP = no Bearer token)
         |
4. @require_scopes sees token=None → allows through
         |
5. Tool executes normally against LOCAL_DB
```

---

## 5. Authentication & Authorization Flow

### Current state

```
                    Entra ID
                   /         \
                  /           \
          issues JWT      publishes JWKS
          with roles      public keys
                |               |
                v               v
           MCP Client     MCP Server
           sends token    validates token
                |               |
                v               v
          Authorization: Bearer <jwt>
                        |
                  ┌─────┴──────┐
                  | Middleware  |
                  | validates   |
                  | JWT         |
                  └─────┬──────┘
                        |
                  ┌─────┴──────┐
                  | @require_  |
                  | scopes()   |
                  | checks     |
                  | roles      |
                  └─────┬──────┘
                        |
            ┌───────────┼───────────┐
            |           |           |
        query.read  schema.read  hr.read
            |           |           |
        execute_    get_tables   get_user_
        query       get_table_   assignments
                    schema
```

### Two authorization layers

| Layer | Where | What it checks |
|-------|-------|----------------|
| **Transport** | MCP SDK middleware | Token is valid (signature, audience, issuer, expiry) |
| **Tool** | `@require_scopes` decorator | Token has the right role for this specific tool |

---

## 6. Current Limitation: Token in JSON

Right now, the `mcp_servers.json` has a hardcoded Bearer token:

```json
{
  "headers": {
    "Authorization": "Bearer eyJ0eXAi..."
  }
}
```

**Problems:**
1. Token expires in 60-90 minutes — then the agent stops working
2. Anyone who copies the JSON file gets the same access level
3. No per-user identity — the M2M token represents the app, not a person

**Solutions (from simplest to most robust):**

### Solution A: Token refresh script

A wrapper that refreshes the token before launching the agent:

```python
# refresh_and_run.py
import msal, json, subprocess

app = msal.ConfidentialClientApplication(
    CLIENT_ID, authority=AUTHORITY, client_credential=SECRET
)
token = app.acquire_token_for_client(scopes=[f"{CLIENT_ID}/.default"])

# Update mcp_servers.json with fresh token
config = json.load(open("config/mcp_servers.json"))
config[0]["headers"]["Authorization"] = f"Bearer {token['access_token']}"
json.dump(config, open("config/mcp_servers.json", "w"), indent=2)

# Launch the agent
subprocess.run(["python", "-m", "agent.openai_agent_loop"])
```

### Solution B: Per-user tokens via device code

Each user runs a login script once, gets their own token with their own roles.
The token is cached and refreshed automatically by MSAL:

```python
# login.py
import msal, json

app = msal.PublicClientApplication(CLIENT_ID, authority=AUTHORITY)
accounts = app.get_accounts()
if accounts:
    result = app.acquire_token_silent([f"{CLIENT_ID}/.default"], account=accounts[0])
else:
    flow = app.initiate_device_flow(scopes=[f"{CLIENT_ID}/.default"])
    print(flow["message"])
    result = app.acquire_token_by_device_flow(flow)

# Write to mcp_servers.json
# ...
```

### Solution C: Token injection in mcp_config.py (recommended)

Modify the agent's `mcp_config.py` to acquire tokens dynamically instead of
reading them from the JSON file:

```python
# In mcp_config.py
import msal

def _get_fresh_token():
    app = msal.ConfidentialClientApplication(...)
    result = app.acquire_token_for_client(scopes=[...])
    return result["access_token"]

def load_mcp_servers(timeout=30):
    # ... existing code ...
    if transport == "streamable-http":
        params["headers"] = {"Authorization": f"Bearer {_get_fresh_token()}"}
```

---

## 7. Proposed: Table-Level Access Control

### The ask

> "If someone isn't on a select list, they should only see certain tables"

### Design

Add a **table policy** layer between the role check and SQL execution. Each role
maps to a whitelist of allowed table patterns:

```python
# New file: mcp_server_azure/table_policy.py

TABLE_POLICIES = {
    # role → list of allowed table patterns (schema.table)
    "query.read": [
        "dbo.Projects",
        "dbo.Clients",
        "dbo.Contracts",
        "dbo.ProjectTeam",
    ],
    "schema.read": [
        "*",  # Can see all table schemas (metadata only, no data)
    ],
    "hr.read": [
        "dbo.Users",
        "dbo.ProjectTeam",
        "dbo.Addresses",
    ],
    "finance.read": [
        "dbo.Invoices",
        "dbo.InvoiceLines",
        "dbo.Contracts",
    ],
    "admin": [
        "*",  # Full access
    ],
}
```

### How it plugs in

```
                   @require_scopes("query.read")
                            |
                            v
                   _validate_read_only_query(sql)
                            |
                            v
              ┌─────────────────────────────┐
              |  NEW: _enforce_table_policy  |
              |                             |
              |  1. Extract table names     |
              |     from the SQL query      |
              |  2. Get user's roles from   |
              |     the access token        |
              |  3. Build allowed tables    |
              |     from TABLE_POLICIES     |
              |  4. Check every referenced  |
              |     table is in the allowed |
              |     set                     |
              |  5. FORBIDDEN if not        |
              └─────────────┬───────────────┘
                            |
                            v
                   _execute_and_fetch_limited()
```

### Affected tools

| Tool | Table policy applies? | Why |
|------|----------------------|-----|
| `execute_query` | YES | User writes arbitrary SQL — must check referenced tables |
| `get_tables` | YES | Filter the list to only show allowed tables |
| `get_table_schema` | YES | Only show schema for allowed tables |
| `get_user_assignments` | NO | Hardcoded query — already gated by `hr.read` role |

### Example: what each user sees

**Carlos (admin):**
```
get_tables → 47 tables (all)
execute_query("SELECT * FROM Users") → OK
execute_query("SELECT * FROM Invoices") → OK
```

**German (query.read + schema.read):**
```
get_tables → 4 tables (Projects, Clients, Contracts, ProjectTeam)
execute_query("SELECT * FROM Projects") → OK
execute_query("SELECT * FROM Users") → FORBIDDEN: table 'Users' not allowed
get_table_schema("Invoices") → FORBIDDEN: table 'Invoices' not allowed
```

---

## 8. Implementation Plan

### Phase 1: Token refresh (remove hardcoded token)

| Change | File | Effort |
|--------|------|--------|
| Add MSAL token acquisition | `agent-openai-sdk/agent/mcp_config.py` | Small |
| Move credentials to `.env` | `agent-openai-sdk/.env` | Small |
| Remove token from JSON | `agent-openai-sdk/config/mcp_servers.json` | Small |

### Phase 2: Table-level access control

| Change | File | Effort |
|--------|------|--------|
| Create table policy config | `mcp_server_azure/table_policy.py` | New file |
| Add SQL table extractor | `mcp_server_azure/tools/common.py` | Medium |
| Enforce policy in `execute_query` | `mcp_server_azure/tools/execute_query.py` | Small |
| Filter tables in `get_tables` | `mcp_server_azure/tools/get_tables.py` | Small |
| Filter schema in `get_table_schema` | `mcp_server_azure/tools/get_table_schema.py` | Small |
| Tests for table policy | `tests/unit/test_table_policy.py` | Medium |

### Phase 3: More granular roles (optional)

Add new roles like `finance.read`, `projects.read` and corresponding table policies.
New tools scoped to specific domains (e.g., `get_project_summary` with `projects.read`).

---

Want me to implement Phase 1 (token refresh) or Phase 2 (table-level access control)?
