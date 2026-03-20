"""
Auth0 JWT verification for MCP Server.

Implements the TokenVerifier protocol from the MCP SDK to validate
Auth0-issued JWTs. Also provides a `require_scopes` decorator for
per-tool authorization enforcement.

Pattern: Resource Server Only — Auth0 handles login/tokens,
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


class Auth0TokenVerifier:
    """Verifies Auth0-issued JWTs using JWKS public keys.

    Implements the MCP SDK ``TokenVerifier`` protocol.
    """

    def __init__(self, domain: str, audience: str):
        self.domain = domain
        self.audience = audience
        self.issuer = f"https://{domain}/"
        self.jwks_url = f"https://{domain}/.well-known/jwks.json"
        self.jwks_client = PyJWKClient(self.jwks_url, cache_keys=True)

    async def verify_token(self, token: str) -> AccessToken | None:
        """Verify a bearer token and return access info if valid."""
        try:
            signing_key = self.jwks_client.get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
            )

            # Auth0 puts scopes in "scope" (space-separated string)
            # and/or "permissions" (array) depending on the flow.
            scopes: list[str] = []
            if "scope" in payload:
                scopes = payload["scope"].split()
            if "permissions" in payload:
                scopes = list(set(scopes) | set(payload["permissions"]))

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
