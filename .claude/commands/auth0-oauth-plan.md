# Plan: Auth0 OAuth para MCP Server (feature/https)

## Context

El et_server actualmente corre en modo stdio sin autenticación. Se necesita exponerlo via HTTP con Auth0 como Authorization Server para que distintos usuarios tengan permisos diferenciados (scopes) sobre las herramientas disponibles.

**Auth0 Config:**
- Domain: `dev-4ebzqy6xotuns5ws.us.auth0.com`
- API Audience: `ilitia.com`

## Scopes

| Scope | Tools |
|-------|-------|
| `query:read` | execute_query |
| `schema:read` | get_tables, get_table_schema |
| `hr:read` | get_user_assignments |
| `admin` | Todos |

## Arquitectura

```
MCP Client → HTTPS + Bearer Token → MCP Server (streamable-http) → SQL Server
                                         │
                                         ├─ Valida JWT (firma, audience, issuer, expiry)
                                         ├─ Extrae scopes del token
                                         └─ Filtra acceso por tool

Auth0 (externo) ← El cliente se autentica aquí y recibe el JWT
```

**Patrón: Resource Server Only** — Auth0 maneja login/tokens, nosotros solo validamos JWTs.

## Archivos creados/modificados

### 1. `mcp_server_azure/auth.py` (NUEVO)
El módulo central de auth:

- **`Auth0TokenVerifier`**: Implementa el protocolo `TokenVerifier` del SDK MCP
  - Usa `PyJWKClient` para obtener las claves públicas de Auth0 (JWKS) con cache automático
  - Decodifica JWT con `jwt.decode()` verificando: firma RS256, audience (`ilitia.com`), issuer (`https://dev-4ebzqy6xotuns5ws.us.auth0.com/`)
  - Extrae scopes de claim `scope` (string) y/o `permissions` (array) — Auth0 usa ambos según el flujo
  - Retorna `AccessToken(token, client_id, scopes, expires_at)` o `None` si inválido

- **`require_scopes(*scopes)` decorator**: Para enforcement per-tool
  - Llama `get_access_token()` del SDK MCP
  - Si no hay token (modo stdio), permite ejecución (backward compatible)
  - Si hay token, verifica que tenga los scopes requeridos (o `admin`)
  - Si falta scope, retorna error JSON con código `FORBIDDEN`

### 2. `mcp_server_azure/server.py` (MODIFICADO)
- Llama `load_dotenv()` al inicio (antes de imports que lean env vars)
- Lee `MCP_TRANSPORT`, `AUTH0_DOMAIN`, `AUTH0_AUDIENCE` de env
- Si transport es `streamable-http`: crea `Auth0TokenVerifier` y `AuthSettings`, los pasa a `FastMCP(...)`
- Si transport es `stdio`: crea `FastMCP` sin auth (como antes)
- El SDK automáticamente expone `/.well-known/oauth-protected-resource` y wirea `BearerAuthBackend` + `RequireAuthMiddleware`

### 3. `mcp_server_azure/__main__.py` (MODIFICADO)
- Lee `MCP_TRANSPORT` de env (default: `stdio`)
- Pasa el transport a `mcp.run(transport=...)`

### 4. Los 4 archivos de tools (MODIFICADOS)
Agregar `@require_scopes(...)` decorator a cada función:
- `tools/execute_query.py` → `@require_scopes("query:read")`
- `tools/get_tables.py` → `@require_scopes("schema:read")`
- `tools/get_table_schema.py` → `@require_scopes("schema:read")`
- `tools/get_user_assignments.py` → `@require_scopes("hr:read")`

### 5. `.env.example` (MODIFICADO)
Variables de Auth0: `AUTH0_DOMAIN`, `AUTH0_AUDIENCE`, `MCP_TRANSPORT`, `MCP_PORT`

### 6. `pyproject.toml` (MODIFICADO)
Dependencias agregadas: `PyJWT[crypto]>=2.8.0`, `uvicorn>=0.30.0`

## Tests

- `tests/unit/test_auth0_token_verifier.py` — Token válido, expirado, audience incorrecta, issuer incorrecta, extracción de scopes/permissions
- `tests/unit/test_require_scopes_decorator.py` — Sin token (stdio), scopes suficientes, admin bypass, scopes insuficientes
- `tests/integration/test_server_auth_configuration.py` — Bootstrap con/sin auth, metadata endpoint

## Backward Compatibility

- `MCP_TRANSPORT=stdio` (default) → comportamiento idéntico al actual, sin auth
- `get_access_token()` retorna `None` en modo stdio → el decorator `require_scopes` es no-op
- Tests existentes siguen pasando sin modificación

## Verificación end-to-end

1. `MCP_TRANSPORT=stdio python -m mcp_server_azure` → funciona como antes
2. `MCP_TRANSPORT=streamable-http python -m mcp_server_azure` → arranca en HTTP
3. Request sin token → 401 con `WWW-Authenticate` header
4. Token con `scope: query:read` → `execute_query` funciona, `get_user_assignments` retorna FORBIDDEN
5. Token con `scope: admin` → todo funciona
6. `GET /.well-known/oauth-protected-resource` → retorna metadata con Auth0 URL y scopes soportados
