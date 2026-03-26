# MCP ET Server — Deployment Guide

## Architecture

```
                        HTTPS (443)
  MCP Client ──────────────────────────► Caddy (Let's Encrypt TLS)
  (Claude Desktop,                              │
   OpenAI Agent,                                │ reverse proxy
   custom app)                                  ▼
                                        MCP Server (:8080)
                                        ┌─────────────────────┐
                                        │ EntraTokenVerifier   │◄── JWKS keys from
                                        │   JWT validation     │    login.microsoftonline.com
                                        │                      │
                                        │ @require_scopes()    │
                                        │   per-tool RBAC      │
                                        │                      │
                                        │ Tools:               │
                                        │  • execute_query     │──► Azure SQL
                                        │  • get_tables        │    (managed identity)
                                        │  • get_table_schema  │
                                        │  • get_user_assign.  │
                                        └─────────────────────┘
                                               Azure VM
                                        (Ubuntu 22.04, managed identity)
```

### Authentication Flow

1. Client acquires an Entra ID access token (interactive or M2M).
2. Client sends `Authorization: Bearer <token>` with every MCP request.
3. Caddy terminates TLS, forwards to MCP server on localhost:8080.
4. `EntraTokenVerifier` validates JWT signature (RS256/JWKS), audience, issuer, expiry.
5. Extracts the `roles` claim as the user's permissions.
6. Each tool checks roles via `@require_scopes()` decorator.
7. MCP server queries Azure SQL using the VM's managed identity (no passwords).

### Security Properties

- **No secrets on disk**: managed identity for SQL, JWKS public keys for JWT validation.
- **No passwords anywhere**: token-based auth end-to-end.
- **Read-only SQL**: `db_datareader` role + application-level query validation.
- **Hardened systemd**: `NoNewPrivileges`, `ProtectSystem=strict`, `ProtectHome=yes`.

---

## Prerequisites

| Tool | Version | Install |
|------|---------|---------|
| Azure CLI (`az`) | >= 2.50 | `curl -sL https://aka.ms/InstallAzureCLIDeb \| sudo bash` |
| `jq` | >= 1.6 | `sudo apt install jq` |
| SSH client | any | Built into macOS/Linux/Windows 10+ |

### Required Azure Permissions

- **Contributor** on the subscription (for VM, NSG, SQL firewall)
- **Application Administrator** or tenant setting allowing app registration
- Ability to create Entra ID security groups

### Existing Resources (must exist before running)

| Resource | Default Name |
|----------|-------------|
| Resource Group | `EnterpriseTrackerDev` |
| SQL Server | `sqlserver-et-dev.database.windows.net` |
| SQL Database | `sqldb-et-dev` |

---

## Automated Deployment

```bash
# 1. Login
az login

# 2. Run from the project root
chmod +x deploy/setup-azure.sh
./deploy/setup-azure.sh

# 3. Assign roles to users (see below)

# 4. Done! Server is at https://mcp-et.westeurope.cloudapp.azure.com/mcp/
```

### Customizing

```bash
./deploy/setup-azure.sh \
    --region eastus \
    --vm-name vm-mcp-prod \
    --vm-size Standard_B2s \
    --dns-label mcp-prod \
    --sql-server sqlserver-et-prod \
    --sql-database sqldb-et-prod
```

Run `./deploy/setup-azure.sh --help` for all options.

### What the Script Creates

| # | Resource | Purpose |
|---|----------|---------|
| 1 | App Registration | Defines 4 app roles for RBAC |
| 2 | Service Principal | Enterprise App for role assignments |
| 3 | Security Group | SQL admin access for VM + developers |
| 4 | Azure VM | Hosts the MCP server |
| 5 | NSG rules | Opens ports 80/443 |
| 6 | SQL firewall rule | Allows VM IP |
| 7 | Caddy config | Auto HTTPS reverse proxy |
| 8 | systemd service | Runs MCP server as a daemon |
| 9 | .env config | Server configuration (no secrets) |

The script is **idempotent** — safe to re-run. It checks for existing resources.

After completion, all IDs are saved to `deploy/deployment-info.json`.

---

## App Roles and RBAC

### Role Definitions

| Role | Value | Protected Tools | UUID |
|------|-------|-----------------|------|
| Query Reader | `query.read` | `execute_query` | `4386b8a2-3e9d-4927-a8b7-a824d9ba41f1` |
| Schema Reader | `schema.read` | `get_tables`, `get_table_schema` | `9077bfa0-c726-4ab1-b18a-64903ebc6d64` |
| HR Reader | `hr.read` | `get_user_assignments` | `d53ce58f-d25c-4a91-a55a-9ee1f080666e` |
| Admin | `admin` | All tools (bypasses checks) | `f3f99c94-0818-4ad0-88c4-08982e55cce4` |

### Role Combinations for Common Personas

| Persona | Roles | Access |
|---------|-------|--------|
| Developer | `schema.read` | Browse tables and columns |
| Analyst | `query.read`, `schema.read` | Schema + run queries |
| HR Manager | `hr.read`, `schema.read` | HR data + schema |
| Manager (Boss demo) | `query.read`, `schema.read` | Schema + queries, **NO** HR data |
| Admin | `admin` | Everything |

### Assigning Roles to Users

**Via Azure Portal:**
1. Entra ID > Enterprise Applications > "MCP ET Server"
2. Users and groups > Add user/group
3. Select user, select role(s), click Assign

**Via Azure CLI:**
```bash
# Get IDs
CLIENT_ID="<from deployment-info.json>"
SP_ID=$(az ad sp show --id "$CLIENT_ID" --query id -o tsv)
USER_ID=$(az ad user show --id "user@ilitia.com" --query id -o tsv)

# Assign query.read
az rest --method POST \
    --uri "https://graph.microsoft.com/v1.0/servicePrincipals/${SP_ID}/appRoleAssignedTo" \
    --headers "Content-Type=application/json" \
    --body "{\"principalId\":\"${USER_ID}\",\"resourceId\":\"${SP_ID}\",\"appRoleId\":\"4386b8a2-3e9d-4927-a8b7-a824d9ba41f1\"}"

# Assign schema.read
az rest --method POST \
    --uri "https://graph.microsoft.com/v1.0/servicePrincipals/${SP_ID}/appRoleAssignedTo" \
    --headers "Content-Type=application/json" \
    --body "{\"principalId\":\"${USER_ID}\",\"resourceId\":\"${SP_ID}\",\"appRoleId\":\"9077bfa0-c726-4ab1-b18a-64903ebc6d64\"}"
```

### Demo Scenario

**You (carlos@ilitia.com):** `admin` role — full access to all tools.

**Boss:** `query.read` + `schema.read` — can query data and see schemas, but when
calling `get_user_assignments`, gets:
```json
{"error": "Insufficient permissions. Required: hr.read", "code": "FORBIDDEN"}
```

---

## Connecting MCP Clients

### OpenAI Agents SDK (agent-openai-sdk)

Update `config/mcp_servers.json`:
```json
[
  {
    "name": "sql-server",
    "transport": "streamable-http",
    "url": "https://mcp-et.westeurope.cloudapp.azure.com/mcp/",
    "headers": {
      "Authorization": "Bearer <ACCESS_TOKEN>"
    }
  }
]
```

The `mcp_config.py` must support both transports:
```python
from agents.mcp import MCPServerStdio, MCPServerStreamableHttp

# transport == "streamable-http" → MCPServerStreamableHttp(params={"url": ..., "headers": ...})
# transport == "stdio" (default) → MCPServerStdio(params={"command": ..., "args": ...})
```

### Claude Desktop

Add to your Claude Desktop MCP configuration:
```json
{
  "mcpServers": {
    "enterprise-tracker": {
      "type": "streamable-http",
      "url": "https://mcp-et.westeurope.cloudapp.azure.com/mcp/",
      "headers": {
        "Authorization": "Bearer <ACCESS_TOKEN>"
      }
    }
  }
}
```

### Local Development (stdio, no auth)

For local development against a local SQL Server clone:
```json
[
  {
    "name": "sql-server",
    "command": "python",
    "args": ["-m", "mcp_server_azure"],
    "cwd": "/path/to/et_server"
  }
]
```

With `.env`:
```
LOCAL_DB=true
AZURE_SQL_SERVER=localhost
AZURE_SQL_DATABASE=sqldb-et-dev_clone_local
MCP_TRANSPORT=stdio
```

---

## Token Management

### M2M Token (Client Credentials — for testing/automation)

```bash
# Create a client secret (one-time)
az ad app credential reset --id <CLIENT_ID> --display-name "test-secret" --years 1

# Get a token
curl -s -X POST \
    "https://login.microsoftonline.com/956cd31d-b80d-48be-93a9-2a68c62bda55/oauth2/v2.0/token" \
    -d "client_id=<CLIENT_ID>" \
    -d "client_secret=<SECRET>" \
    -d "scope=<CLIENT_ID>/.default" \
    -d "grant_type=client_credentials" | jq -r '.access_token'
```

### Interactive Token (Device Code — for users)

```python
from msal import PublicClientApplication

app = PublicClientApplication(
    "<CLIENT_ID>",
    authority="https://login.microsoftonline.com/956cd31d-b80d-48be-93a9-2a68c62bda55"
)
flow = app.initiate_device_flow(scopes=["<CLIENT_ID>/.default"])
print(flow["message"])  # "Go to https://microsoft.com/devicelogin and enter code ..."
result = app.acquire_token_by_device_flow(flow)
token = result["access_token"]
```

**Note:** Interactive login requires admin consent in the tenant. If your tenant
blocks user consent, ask your Global Admin to approve the app.

### Token Inspection

```bash
# Decode a JWT (no validation, just read claims)
echo "$TOKEN" | cut -d. -f2 | base64 -d 2>/dev/null | jq .
```

Expected claims:
```json
{
  "aud": "<CLIENT_ID>",
  "iss": "https://login.microsoftonline.com/956cd31d-.../v2.0",
  "roles": ["query.read", "schema.read"],
  "exp": 1774454718
}
```

Tokens expire in **60-90 minutes**. For M2M, request a new one. For interactive,
use MSAL's token cache for automatic refresh.

---

## Operations

### SSH Access

```bash
ssh mcpadmin@mcp-et.westeurope.cloudapp.azure.com
```

### Service Management

```bash
sudo systemctl status mcp-et       # Check status
sudo systemctl restart mcp-et      # Restart
sudo journalctl -u mcp-et -f       # Follow logs
sudo journalctl -u mcp-et --since "1 hour ago"
```

### Updating Code

```bash
# From your local machine: re-run the deploy script
./deploy/setup-azure.sh

# Or manually:
scp -r mcp_server_azure/ mcpadmin@mcp-et.westeurope.cloudapp.azure.com:/opt/mcp-et/mcp_server_azure/
ssh mcpadmin@mcp-et.westeurope.cloudapp.azure.com 'sudo systemctl restart mcp-et'
```

### Caddy / TLS

Caddy auto-provisions and renews Let's Encrypt certificates. No manual action needed.

```bash
# Check cert expiry
openssl s_client -connect mcp-et.westeurope.cloudapp.azure.com:443 \
    -servername mcp-et.westeurope.cloudapp.azure.com </dev/null 2>/dev/null | \
    openssl x509 -noout -dates
```

---

## Troubleshooting

### 401 Unauthorized

1. **No token**: Add `Authorization: Bearer <token>` header.
2. **Expired token**: Check `exp` claim. Get a new one.
3. **Wrong audience**: `aud` must match the App Client ID (not Object ID).
4. **Wrong issuer**: Must be `login.microsoftonline.com/{tenant}/v2.0` or `sts.windows.net/{tenant}/`.

### 403 Forbidden (FORBIDDEN code in response body)

The token is valid but missing the required role. Check:
```bash
echo "$TOKEN" | cut -d. -f2 | base64 -d 2>/dev/null | jq '.roles'
```
Assign the missing role via Enterprise Applications > Users and groups.

### MCP Server Won't Start

```bash
ssh mcpadmin@mcp-et.westeurope.cloudapp.azure.com
sudo journalctl -u mcp-et -n 50 --no-pager
cat /opt/mcp-et/.env                    # Check config
/opt/mcp-et/.venv/bin/python -c "import mcp; print(mcp.__version__)"  # Check deps
sudo ss -tlnp | grep 8080              # Check port conflict
```

### SQL Connection Fails

```bash
ssh mcpadmin@mcp-et.westeurope.cloudapp.azure.com
az login --identity --allow-no-subscriptions
az account get-access-token --resource https://database.windows.net/  # Test MI token

# Check firewall
az sql server firewall-rule list --server sqlserver-et-dev \
    --resource-group EnterpriseTrackerDev -o table
```

### Admin Consent Required

If your tenant blocks user consent for apps:
1. The user will see "Admin approval required" during login.
2. Ask your Global Admin to go to: Entra ID > Enterprise Applications > "MCP ET Server" > Permissions > Grant admin consent.
3. Or use the admin consent workflow (automatic notification to admins).
