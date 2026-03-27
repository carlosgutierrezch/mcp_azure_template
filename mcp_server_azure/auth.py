"""
Microsoft Entra ID JWT verification for MCP Server.

Implements the TokenVerifier protocol from the MCP SDK to validate
Entra ID-issued JWTs. Also provides a `require_scopes` decorator for
per-tool authorization enforcement.

Pattern: Resource Server Only — Entra ID handles login/tokens,
we only validate JWTs.
"""

import functools
import json
import logging
import os
import time

import jwt
from jwt import PyJWKClient

from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.middleware.auth_context import get_access_token

logger = logging.getLogger(__name__)


class EntraTokenVerifier:
    """Verifies Entra ID-issued JWTs using JWKS public keys.

    Implements the MCP SDK ``TokenVerifier`` protocol.
    """

    def __init__(self, tenant_id: str, client_id: str):
        self.tenant_id = tenant_id
        self.client_id = client_id
        # Accept both v1.0 and v2.0 issuer formats from Entra ID.
        self.valid_issuers = [
            f"https://login.microsoftonline.com/{tenant_id}/v2.0",
            f"https://sts.windows.net/{tenant_id}/",
        ]
        self.jwks_url = (
            f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys"
        )
        self.jwks_client = PyJWKClient(self.jwks_url, cache_keys=True)

    async def verify_token(self, token: str) -> AccessToken | None:
        """Verify a bearer token and return access info if valid."""
        try:
            signing_key = self.jwks_client.get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self.client_id,
                issuer=self.valid_issuers,
            )

            # Entra ID puts roles in the "roles" claim (array of strings)
            # when the user has been assigned App Roles via the Enterprise App.
            raw_roles = payload.get("roles", [])
            if not isinstance(raw_roles, list):
                logger.warning("Token 'roles' claim is not a list: %s", type(raw_roles).__name__)
                raw_roles = []
            scopes: list[str] = [r for r in raw_roles if isinstance(r, str)]

            client_id = payload.get("azp") or payload.get("sub", "unknown")
            expires_at = payload.get("exp")

            return AccessToken(
                token=token,
                client_id=client_id,
                scopes=scopes,
                expires_at=expires_at,
            )
        except jwt.ExpiredSignatureError:
            logger.warning("Token expired")
            return None
        except jwt.InvalidAudienceError:
            logger.warning("Invalid audience")
            return None
        except jwt.InvalidIssuerError:
            logger.warning("Invalid issuer")
            return None
        except Exception:
            logger.exception("Token verification failed")
            return None


def require_scopes(*required_scopes: str):
    """Decorator that enforces scope-based access control on MCP tools.

    - If no token is present (stdio mode), allows execution (backward compatible).
    - If a token is present, checks that it has at least one of the required
      scopes OR the ``admin`` scope.
    - Returns a JSON error with code ``FORBIDDEN`` if scopes are insufficient.
    """

    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            token = get_access_token()
            if token is None:
                # No auth context (stdio mode) — allow through
                return await func(*args, **kwargs)

            token_scopes = set(token.scopes)
            if "admin" in token_scopes:
                return await func(*args, **kwargs)

            if not token_scopes.intersection(required_scopes):
                return json.dumps({
                    "error": f"Insufficient permissions. Required: {', '.join(required_scopes)}",
                    "code": "FORBIDDEN",
                })

            return await func(*args, **kwargs)

        return wrapper

    return decorator
