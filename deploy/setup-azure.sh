#!/usr/bin/env bash
# =============================================================================
# setup-azure.sh — Automated deployment of MCP ET Server on Azure
# =============================================================================
#
# This script provisions ALL Azure infrastructure needed to run the MCP SQL
# Server with Entra ID JWT authentication over HTTPS.
#
# What it creates:
#   1. Entra ID App Registration with 4 app roles (query.read, schema.read, hr.read, admin)
#   2. Service Principal (Enterprise Application) for role assignments
#   3. Security Group for SQL Server Entra ID admin access
#   4. Azure VM (Ubuntu 22.04) with system-assigned managed identity
#   5. NSG rules for ports 80/443
#   6. SQL Server firewall rule for the VM IP
#   7. Caddy reverse proxy with automatic Let's Encrypt TLS
#   8. systemd service for the MCP server
#   9. SQL database user for the VM's managed identity
#
# Prerequisites:
#   - Azure CLI (az) >= 2.50, logged in with sufficient permissions
#   - jq >= 1.6 for JSON parsing
#   - Existing Azure SQL Server and Database
#
# Usage:
#   chmod +x deploy/setup-azure.sh
#   ./deploy/setup-azure.sh                          # Use all defaults
#   ./deploy/setup-azure.sh --region eastus           # Override region
#   ./deploy/setup-azure.sh --vm-size Standard_B2s    # Bigger VM
#
# Idempotency:
#   Safe to re-run. Each step checks if the resource already exists before
#   creating it. Configurations are overwritten (Caddy, systemd, .env).
#
# =============================================================================

set -euo pipefail

# ─── Color helpers ───────────────────────────────────────────────────────────

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

log()   { echo -e "${CYAN}[INFO]${NC}  $*"; }
ok()    { echo -e "${GREEN}[OK]${NC}    $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
fail()  { echo -e "${RED}[FAIL]${NC}  $*"; exit 1; }
step()  { echo -e "\n${CYAN}━━━ Step $1: $2 ━━━${NC}"; }

# ─── Default parameters ─────────────────────────────────────────────────────

TENANT_ID="956cd31d-b80d-48be-93a9-2a68c62bda55"
SUBSCRIPTION="be4a2bab-8fbd-490a-8ce5-bc6a448ff90a"
RESOURCE_GROUP="EnterpriseTrackerDev"
REGION="westeurope"
VM_NAME="vm-mcp-et"
VM_SIZE="Standard_B1s"
VM_ADMIN="mcpadmin"
DNS_LABEL="mcp-et"
SQL_SERVER="sqlserver-et-dev"
SQL_DATABASE="sqldb-et-dev"
APP_NAME="MCP ET Server"
SQL_ADMIN_GROUP="SQL Admins ET Dev"
MCP_PORT="8080"

# App role UUIDs (fixed — used for consistent role assignment)
ROLE_QUERY_READ="4386b8a2-3e9d-4927-a8b7-a824d9ba41f1"
ROLE_SCHEMA_READ="9077bfa0-c726-4ab1-b18a-64903ebc6d64"
ROLE_HR_READ="d53ce58f-d25c-4a91-a55a-9ee1f080666e"
ROLE_ADMIN="f3f99c94-0818-4ad0-88c4-08982e55cce4"

# ─── Parse command-line arguments ────────────────────────────────────────────

while [[ $# -gt 0 ]]; do
    case $1 in
        --tenant-id)       TENANT_ID="$2";       shift 2 ;;
        --subscription)    SUBSCRIPTION="$2";     shift 2 ;;
        --resource-group)  RESOURCE_GROUP="$2";   shift 2 ;;
        --region)          REGION="$2";           shift 2 ;;
        --vm-name)         VM_NAME="$2";          shift 2 ;;
        --vm-size)         VM_SIZE="$2";          shift 2 ;;
        --vm-admin)        VM_ADMIN="$2";         shift 2 ;;
        --dns-label)       DNS_LABEL="$2";        shift 2 ;;
        --sql-server)      SQL_SERVER="$2";       shift 2 ;;
        --sql-database)    SQL_DATABASE="$2";     shift 2 ;;
        --app-name)        APP_NAME="$2";         shift 2 ;;
        --mcp-port)        MCP_PORT="$2";         shift 2 ;;
        --help)
            echo "Usage: $0 [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --tenant-id ID        Entra ID tenant     (default: $TENANT_ID)"
            echo "  --subscription ID     Azure subscription  (default: $SUBSCRIPTION)"
            echo "  --resource-group RG   Resource group       (default: $RESOURCE_GROUP)"
            echo "  --region REGION       Azure region         (default: $REGION)"
            echo "  --vm-name NAME        VM name              (default: $VM_NAME)"
            echo "  --vm-size SKU         VM size              (default: $VM_SIZE)"
            echo "  --vm-admin USER       VM SSH user          (default: $VM_ADMIN)"
            echo "  --dns-label LABEL     DNS prefix           (default: $DNS_LABEL)"
            echo "  --sql-server NAME     SQL server (short)   (default: $SQL_SERVER)"
            echo "  --sql-database NAME   SQL database         (default: $SQL_DATABASE)"
            echo "  --app-name NAME       App registration     (default: $APP_NAME)"
            echo "  --mcp-port PORT       MCP server port      (default: $MCP_PORT)"
            exit 0
            ;;
        *) fail "Unknown option: $1. Use --help for usage." ;;
    esac
done

# Derived values
FQDN="${DNS_LABEL}.${REGION}.cloudapp.azure.com"
SQL_FQDN="${SQL_SERVER}.database.windows.net"
PUBLIC_URL="https://${FQDN}"
NSG_NAME="nsg-${VM_NAME}"
PIP_NAME="pip-${VM_NAME}"

# ─── Preflight checks ───────────────────────────────────────────────────────

step "0" "Preflight checks"

command -v az  >/dev/null 2>&1 || fail "Azure CLI (az) not found. Install: https://aka.ms/InstallAzureCLI"
command -v jq  >/dev/null 2>&1 || fail "jq not found. Install: https://stedolan.github.io/jq/"

log "Checking Azure CLI login..."
CURRENT_SUB=$(az account show --query id -o tsv 2>/dev/null) || fail "Not logged in. Run: az login"
if [[ "$CURRENT_SUB" != "$SUBSCRIPTION" ]]; then
    log "Switching to subscription $SUBSCRIPTION..."
    az account set --subscription "$SUBSCRIPTION"
fi
ok "Logged in to subscription: $(az account show --query name -o tsv)"

log "Checking resource group $RESOURCE_GROUP..."
az group show --name "$RESOURCE_GROUP" --query name -o tsv >/dev/null 2>&1 || {
    log "Creating resource group $RESOURCE_GROUP in $REGION..."
    az group create --name "$RESOURCE_GROUP" --location "$REGION" -o none
}
ok "Resource group: $RESOURCE_GROUP"

# ─── Step 1: Entra ID App Registration ──────────────────────────────────────

step "1" "Create Entra ID App Registration"

# Check if app already exists
APP_ID=$(az ad app list --display-name "$APP_NAME" --query "[0].appId" -o tsv 2>/dev/null || true)

if [[ -n "$APP_ID" && "$APP_ID" != "None" ]]; then
    ok "App registration already exists: $APP_ID"
else
    log "Creating app registration: $APP_NAME"

    # Write app roles manifest
    APP_ROLES_JSON=$(cat <<-ROLES
[
  {"allowedMemberTypes":["User","Application"],"description":"Execute read-only SQL queries","displayName":"Query Reader","id":"$ROLE_QUERY_READ","isEnabled":true,"value":"query.read"},
  {"allowedMemberTypes":["User","Application"],"description":"View table schemas and metadata","displayName":"Schema Reader","id":"$ROLE_SCHEMA_READ","isEnabled":true,"value":"schema.read"},
  {"allowedMemberTypes":["User","Application"],"description":"View HR and user assignment data","displayName":"HR Reader","id":"$ROLE_HR_READ","isEnabled":true,"value":"hr.read"},
  {"allowedMemberTypes":["User","Application"],"description":"Full admin access to all tools","displayName":"Admin","id":"$ROLE_ADMIN","isEnabled":true,"value":"admin"}
]
ROLES
)

    # Create the app registration with roles
    APP_ROLES_FILE=$(mktemp)
    echo "$APP_ROLES_JSON" > "$APP_ROLES_FILE"

    APP_ID=$(az ad app create \
        --display-name "$APP_NAME" \
        --sign-in-audience "AzureADMyOrg" \
        --app-roles "@${APP_ROLES_FILE}" \
        --enable-id-token-issuance true \
        --enable-access-token-issuance true \
        --query appId -o tsv)
    rm -f "$APP_ROLES_FILE"

    ok "App registration created: $APP_ID"
fi

APP_OBJECT_ID=$(az ad app show --id "$APP_ID" --query id -o tsv)

# ─── Step 2: Configure app registration ─────────────────────────────────────

step "2" "Configure app registration (URI, token version, public client)"

# Set Application ID URI
log "Setting Application ID URI..."
az ad app update --id "$APP_ID" \
    --identifier-uris "api://${APP_ID}" 2>/dev/null || true

# Enable public client flows (device code, native redirect)
log "Enabling public client flows..."
az ad app update --id "$APP_ID" \
    --is-fallback-public-client true \
    --public-client-redirect-uris \
        "https://login.microsoftonline.com/common/oauth2/nativeclient" \
        "http://localhost" 2>/dev/null || true

# Set accessTokenAcceptedVersion to 2 (v2.0 tokens)
log "Setting token version to v2.0..."
az rest --method PATCH \
    --uri "https://graph.microsoft.com/v1.0/applications/${APP_OBJECT_ID}" \
    --headers "Content-Type=application/json" \
    --body '{"api":{"requestedAccessTokenVersion":2}}' 2>/dev/null || true

ok "App configured: URI=api://${APP_ID}, tokenVersion=2, publicClient=true"

# ─── Step 3: Create Service Principal ────────────────────────────────────────

step "3" "Create Service Principal (Enterprise Application)"

SP_ID=$(az ad sp show --id "$APP_ID" --query id -o tsv 2>/dev/null || true)

if [[ -n "$SP_ID" && "$SP_ID" != "None" ]]; then
    ok "Service principal already exists: $SP_ID"
else
    SP_ID=$(az ad sp create --id "$APP_ID" --query id -o tsv)
    ok "Service principal created: $SP_ID"
fi

# ─── Step 4: Create SQL Admin Security Group ────────────────────────────────

step "4" "Create SQL admin security group"

GROUP_ID=$(az ad group list --display-name "$SQL_ADMIN_GROUP" --query "[0].id" -o tsv 2>/dev/null || true)

if [[ -n "$GROUP_ID" && "$GROUP_ID" != "None" ]]; then
    ok "Group already exists: $GROUP_ID"
else
    GROUP_ID=$(az ad group create \
        --display-name "$SQL_ADMIN_GROUP" \
        --mail-nickname "$(echo "$SQL_ADMIN_GROUP" | tr ' ' '-' | tr '[:upper:]' '[:lower:]')" \
        --query id -o tsv)
    ok "Group created: $GROUP_ID"
fi

# ─── Step 5: Set group as SQL Server Entra admin ────────────────────────────

step "5" "Set security group as SQL Server Entra ID admin"

CURRENT_ADMIN=$(az sql server ad-admin list \
    --resource-group "$RESOURCE_GROUP" \
    --server "$SQL_SERVER" \
    --query "[0].sid" -o tsv 2>/dev/null || true)

if [[ "$CURRENT_ADMIN" == "$GROUP_ID" ]]; then
    ok "SQL admin already set to group"
else
    az sql server ad-admin create \
        --resource-group "$RESOURCE_GROUP" \
        --server "$SQL_SERVER" \
        --display-name "$SQL_ADMIN_GROUP" \
        --object-id "$GROUP_ID" -o none
    ok "SQL Server Entra admin set to: $SQL_ADMIN_GROUP"
fi

# ─── Step 6: Create Azure VM ────────────────────────────────────────────────

step "6" "Create Azure VM ($VM_NAME, $VM_SIZE, $REGION)"

VM_EXISTS=$(az vm show --name "$VM_NAME" --resource-group "$RESOURCE_GROUP" --query id -o tsv 2>/dev/null || true)

if [[ -n "$VM_EXISTS" ]]; then
    ok "VM already exists: $VM_NAME"
    VM_IP=$(az vm list-ip-addresses --name "$VM_NAME" --resource-group "$RESOURCE_GROUP" \
        --query "[0].virtualMachine.network.publicIpAddresses[0].ipAddress" -o tsv)
    VM_IDENTITY=$(az vm show --name "$VM_NAME" --resource-group "$RESOURCE_GROUP" \
        --query "identity.principalId" -o tsv)
else
    log "Creating VM (this takes 1-2 minutes)..."
    VM_OUTPUT=$(az vm create \
        --resource-group "$RESOURCE_GROUP" \
        --name "$VM_NAME" \
        --image Ubuntu2204 \
        --size "$VM_SIZE" \
        --admin-username "$VM_ADMIN" \
        --generate-ssh-keys \
        --public-ip-address "$PIP_NAME" \
        --public-ip-address-dns-name "$DNS_LABEL" \
        --nsg "$NSG_NAME" \
        --assign-identity \
        -o json)
    VM_IP=$(echo "$VM_OUTPUT" | jq -r '.publicIpAddress')
    VM_IDENTITY=$(echo "$VM_OUTPUT" | jq -r '.identity.systemAssignedIdentity')
    ok "VM created: $VM_NAME ($VM_IP)"
fi

log "VM public IP: $VM_IP"
log "VM FQDN: $FQDN"
log "VM managed identity: $VM_IDENTITY"

# ─── Step 7: Open ports 80 and 443 ──────────────────────────────────────────

step "7" "Configure NSG rules (ports 80, 443)"

for PORT_INFO in "80:1010:AllowHTTP" "443:1020:AllowHTTPS"; do
    IFS=: read -r PORT PRIORITY RULE_NAME <<< "$PORT_INFO"
    EXISTING=$(az network nsg rule show --resource-group "$RESOURCE_GROUP" \
        --nsg-name "$NSG_NAME" --name "$RULE_NAME" --query name -o tsv 2>/dev/null || true)
    if [[ -n "$EXISTING" ]]; then
        ok "NSG rule $RULE_NAME already exists"
    else
        az network nsg rule create \
            --resource-group "$RESOURCE_GROUP" \
            --nsg-name "$NSG_NAME" \
            --name "$RULE_NAME" \
            --priority "$PRIORITY" \
            --destination-port-ranges "$PORT" \
            --access Allow \
            --protocol Tcp \
            --direction Inbound -o none
        ok "NSG rule created: $RULE_NAME (port $PORT)"
    fi
done

# ─── Step 8: SQL Server firewall ────────────────────────────────────────────

step "8" "Configure SQL Server firewall for VM IP"

az sql server firewall-rule create \
    --resource-group "$RESOURCE_GROUP" \
    --server "$SQL_SERVER" \
    --name "allow-${VM_NAME}" \
    --start-ip-address "$VM_IP" \
    --end-ip-address "$VM_IP" -o none 2>/dev/null || true
ok "Firewall rule set for $VM_IP"

# ─── Step 9: Add VM identity to SQL admin group ─────────────────────────────

step "9" "Add VM managed identity to SQL admin group"

IS_MEMBER=$(az ad group member check \
    --group "$GROUP_ID" \
    --member-id "$VM_IDENTITY" \
    --query value -o tsv 2>/dev/null || echo "false")

if [[ "$IS_MEMBER" == "true" ]]; then
    ok "VM identity already in group"
else
    az ad group member add --group "$GROUP_ID" --member-id "$VM_IDENTITY" 2>/dev/null || true
    ok "VM identity added to SQL admin group"
fi

# ─── Step 10: Install system dependencies on VM ─────────────────────────────

step "10" "Install system dependencies on VM"

log "Installing Python, ODBC, Caddy, Azure CLI (this takes 3-5 minutes)..."
az vm run-command invoke \
    --resource-group "$RESOURCE_GROUP" \
    --name "$VM_NAME" \
    --command-id RunShellScript \
    --scripts '
#!/bin/bash
set -euo pipefail

# Python 3 and build tools
sudo apt-get update -y
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
    python3 python3-venv python3-pip git curl apt-transport-https gnupg2

# ODBC Driver 17 for SQL Server
curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | \
    sudo gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg 2>/dev/null || true
echo "deb [arch=amd64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] \
    https://packages.microsoft.com/ubuntu/22.04/prod jammy main" | \
    sudo tee /etc/apt/sources.list.d/mssql-release.list
sudo apt-get update -y
sudo ACCEPT_EULA=Y apt-get install -y msodbcsql17 unixodbc-dev

# Caddy web server (automatic HTTPS)
sudo apt-get install -y debian-keyring debian-archive-keyring
curl -1sLf "https://dl.cloudsmith.io/public/caddy/stable/gpg.key" | \
    sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg 2>/dev/null || true
curl -1sLf "https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt" | \
    sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt-get update -y
sudo apt-get install -y caddy

# Azure CLI (for managed identity token acquisition)
curl -sL https://aka.ms/InstallAzureCLIDeb | sudo bash

# Create app directory
sudo mkdir -p /opt/mcp-et
sudo chown '"$VM_ADMIN"':'"$VM_ADMIN"' /opt/mcp-et
' -o none
ok "System dependencies installed"

# ─── Step 11: Deploy application code ───────────────────────────────────────

step "11" "Deploy application code to VM"

log "Packaging and uploading code..."
TARBALL=$(mktemp --suffix=.tar.gz)
tar czf "$TARBALL" \
    --exclude='.virtual' \
    --exclude='.git' \
    --exclude='__pycache__' \
    --exclude='.pytest_cache' \
    --exclude='*.pyc' \
    --exclude='.env' \
    --exclude='.claude' \
    --exclude='deploy' \
    -C "$(dirname "$0")/.." .

scp -o StrictHostKeyChecking=no "$TARBALL" \
    "${VM_ADMIN}@${FQDN}:/home/${VM_ADMIN}/mcp-et-server.tar.gz"
rm -f "$TARBALL"

az vm run-command invoke \
    --resource-group "$RESOURCE_GROUP" \
    --name "$VM_NAME" \
    --command-id RunShellScript \
    --scripts '
#!/bin/bash
set -euo pipefail
cd /opt/mcp-et
tar xzf /home/'"$VM_ADMIN"'/mcp-et-server.tar.gz
rm -f /home/'"$VM_ADMIN"'/mcp-et-server.tar.gz
python3 -m venv /opt/mcp-et/.venv
/opt/mcp-et/.venv/bin/pip install --upgrade pip -q
/opt/mcp-et/.venv/bin/pip install -e /opt/mcp-et -q
' -o none
ok "Application code deployed and installed"

# ─── Step 12: Write .env file ───────────────────────────────────────────────

step "12" "Write .env configuration"

az vm run-command invoke \
    --resource-group "$RESOURCE_GROUP" \
    --name "$VM_NAME" \
    --command-id RunShellScript \
    --scripts '
cat > /opt/mcp-et/.env <<ENVFILE
# ── Connection ──
LOCAL_DB=false
AZURE_SQL_SERVER='"$SQL_FQDN"'
AZURE_SQL_DATABASE='"$SQL_DATABASE"'

# ── Transport & Auth ──
MCP_TRANSPORT=streamable-http
MCP_PORT='"$MCP_PORT"'
MCP_PUBLIC_URL='"$PUBLIC_URL"'
ENTRA_TENANT_ID='"$TENANT_ID"'
ENTRA_CLIENT_ID='"$APP_ID"'
ENVFILE
chmod 600 /opt/mcp-et/.env
chown '"$VM_ADMIN"':'"$VM_ADMIN"' /opt/mcp-et/.env
' -o none
ok ".env written (no secrets — uses managed identity)"

# ─── Step 13: Configure Caddy ───────────────────────────────────────────────

step "13" "Configure Caddy reverse proxy (auto HTTPS)"

az vm run-command invoke \
    --resource-group "$RESOURCE_GROUP" \
    --name "$VM_NAME" \
    --command-id RunShellScript \
    --scripts '
cat > /etc/caddy/Caddyfile <<CADDYFILE
# MCP ET Server — auto-provisioned Let'"'"'s Encrypt TLS
'"$FQDN"' {
    reverse_proxy localhost:'"$MCP_PORT"'
}
CADDYFILE
systemctl restart caddy
systemctl enable caddy
' -o none
ok "Caddy configured: $FQDN → localhost:$MCP_PORT"

# ─── Step 14: Create systemd service ────────────────────────────────────────

step "14" "Create systemd service"

az vm run-command invoke \
    --resource-group "$RESOURCE_GROUP" \
    --name "$VM_NAME" \
    --command-id RunShellScript \
    --scripts '
cat > /etc/systemd/system/mcp-et.service <<SERVICE
[Unit]
Description=MCP ET Server (Entra ID authenticated)
After=network.target

[Service]
Type=simple
User='"$VM_ADMIN"'
WorkingDirectory=/opt/mcp-et
Environment=PATH=/opt/mcp-et/.venv/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=/opt/mcp-et/.venv/bin/python -m mcp_server_azure
Restart=on-failure
RestartSec=5

# Hardening
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths=/opt/mcp-et

[Install]
WantedBy=multi-user.target
SERVICE
systemctl daemon-reload
systemctl enable mcp-et
systemctl restart mcp-et
sleep 2
systemctl is-active mcp-et
' -o none
ok "systemd service created and started"

# ─── Step 15: Verify endpoint ───────────────────────────────────────────────

step "15" "Verify HTTPS endpoint"

log "Waiting for Caddy TLS provisioning (up to 30s)..."
for i in $(seq 1 6); do
    HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" \
        -X POST "$PUBLIC_URL/mcp/" \
        -H "Content-Type: application/json" \
        -H "Accept: application/json, text/event-stream" \
        -d '{"jsonrpc":"2.0","method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{}},"id":1}' \
        2>/dev/null || echo "000")
    if [[ "$HTTP_CODE" == "401" ]]; then
        ok "Endpoint responding: $PUBLIC_URL/mcp/ → 401 (auth required, as expected)"
        break
    fi
    log "Got $HTTP_CODE, retrying in 5s..."
    sleep 5
done

if [[ "$HTTP_CODE" != "401" ]]; then
    warn "Endpoint returned $HTTP_CODE. Check: ssh $VM_ADMIN@$FQDN 'journalctl -u mcp-et -n 20'"
fi

# ─── Summary ─────────────────────────────────────────────────────────────────

echo ""
echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${GREEN}  Deployment Complete${NC}"
echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""
echo "  MCP Server URL:      $PUBLIC_URL/mcp/"
echo "  App (client) ID:     $APP_ID"
echo "  App Object ID:       $APP_OBJECT_ID"
echo "  Service Principal:   $SP_ID"
echo "  Tenant ID:           $TENANT_ID"
echo "  VM Name:             $VM_NAME"
echo "  VM IP:               $VM_IP"
echo "  VM FQDN:             $FQDN"
echo "  VM Identity:         $VM_IDENTITY"
echo "  SQL Server:          $SQL_FQDN"
echo "  SQL Database:        $SQL_DATABASE"
echo "  SQL Admin Group:     $SQL_ADMIN_GROUP ($GROUP_ID)"
echo ""
echo "  Next steps:"
echo "  1. Assign roles to users (see deploy/DEPLOYMENT.md):"
echo "     - Admin:   appRoleId=$ROLE_ADMIN"
echo "     - Query:   appRoleId=$ROLE_QUERY_READ"
echo "     - Schema:  appRoleId=$ROLE_SCHEMA_READ"
echo "     - HR:      appRoleId=$ROLE_HR_READ"
echo ""
echo "  2. If admin consent is required in your tenant, ask your"
echo "     Global Admin to approve the app in the Entra portal."
echo ""
echo "  3. Test with curl:"
echo "     curl -X POST $PUBLIC_URL/mcp/ \\"
echo "       -H 'Authorization: Bearer <TOKEN>' \\"
echo "       -H 'Content-Type: application/json' \\"
echo "       -H 'Accept: application/json, text/event-stream' \\"
echo "       -d '{\"jsonrpc\":\"2.0\",\"method\":\"tools/list\",\"id\":1}'"
echo ""

# Save deployment info to JSON for reference
cat > "$(dirname "$0")/deployment-info.json" <<DEPLOY_INFO
{
  "timestamp": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "mcpServerUrl": "$PUBLIC_URL/mcp/",
  "appClientId": "$APP_ID",
  "appObjectId": "$APP_OBJECT_ID",
  "servicePrincipalId": "$SP_ID",
  "tenantId": "$TENANT_ID",
  "vmName": "$VM_NAME",
  "vmIp": "$VM_IP",
  "vmFqdn": "$FQDN",
  "vmIdentityPrincipalId": "$VM_IDENTITY",
  "sqlServer": "$SQL_FQDN",
  "sqlDatabase": "$SQL_DATABASE",
  "sqlAdminGroupId": "$GROUP_ID",
  "roles": {
    "query.read": "$ROLE_QUERY_READ",
    "schema.read": "$ROLE_SCHEMA_READ",
    "hr.read": "$ROLE_HR_READ",
    "admin": "$ROLE_ADMIN"
  }
}
DEPLOY_INFO
ok "Deployment info saved to deploy/deployment-info.json"
