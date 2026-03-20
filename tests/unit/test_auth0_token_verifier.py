"""Tests for Auth0TokenVerifier."""

import time
from unittest.mock import patch, MagicMock

import pytest
import jwt

from mcp_server_azure.auth import Auth0TokenVerifier


DOMAIN = "test-tenant.us.auth0.com"
AUDIENCE = "https://api.example.com"
ISSUER = f"https://{DOMAIN}/"

# Generate a test RSA key pair for signing JWTs
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization

_private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_public_key = _private_key.public_key()


def _make_token(payload_overrides=None, key=None):
    """Helper to create a signed JWT."""
    payload = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": "auth0|user123",
        "azp": "client-abc",
        "exp": int(time.time()) + 3600,
        "iat": int(time.time()),
        "scope": "query:read schema:read",
    }
    if payload_overrides:
        payload.update(payload_overrides)
    return jwt.encode(payload, key or _private_key, algorithm="RS256")


@pytest.fixture
def verifier():
    v = Auth0TokenVerifier(DOMAIN, AUDIENCE)
    # Patch the JWKS client to return our test public key
    mock_signing_key = MagicMock()
    mock_signing_key.key = _public_key
    v.jwks_client = MagicMock()
    v.jwks_client.get_signing_key_from_jwt = MagicMock(return_value=mock_signing_key)
    return v


@pytest.mark.asyncio
async def test_valid_token_returns_access_token(verifier):
    token = _make_token()
    result = await verifier.verify_token(token)

    assert result is not None
    assert result.client_id == "client-abc"
    assert "query:read" in result.scopes
    assert "schema:read" in result.scopes
    assert result.token == token


@pytest.mark.asyncio
async def test_expired_token_returns_none(verifier):
    token = _make_token({"exp": int(time.time()) - 100})
    result = await verifier.verify_token(token)
    assert result is None


@pytest.mark.asyncio
async def test_wrong_audience_returns_none(verifier):
    token = _make_token({"aud": "wrong-audience"})
    result = await verifier.verify_token(token)
    assert result is None


@pytest.mark.asyncio
async def test_wrong_issuer_returns_none(verifier):
    token = _make_token({"iss": "https://wrong-issuer.com/"})
    result = await verifier.verify_token(token)
    assert result is None


@pytest.mark.asyncio
async def test_extracts_scopes_from_scope_string(verifier):
    token = _make_token({"scope": "admin hr:read"})
    result = await verifier.verify_token(token)

    assert result is not None
    assert "admin" in result.scopes
    assert "hr:read" in result.scopes


@pytest.mark.asyncio
async def test_extracts_scopes_from_permissions_array(verifier):
    token = _make_token({"scope": "", "permissions": ["query:read", "admin"]})
    result = await verifier.verify_token(token)

    assert result is not None
    assert "query:read" in result.scopes
    assert "admin" in result.scopes


@pytest.mark.asyncio
async def test_merges_scope_and_permissions(verifier):
    token = _make_token({
        "scope": "query:read",
        "permissions": ["schema:read", "query:read"],
    })
    result = await verifier.verify_token(token)

    assert result is not None
    assert "query:read" in result.scopes
    assert "schema:read" in result.scopes
    # No duplicates
    assert len([s for s in result.scopes if s == "query:read"]) == 1


@pytest.mark.asyncio
async def test_falls_back_to_sub_if_no_azp(verifier):
    token = _make_token({"azp": None, "sub": "auth0|user456"})
    # Remove azp key entirely
    payload = jwt.decode(token, options={"verify_signature": False})
    payload.pop("azp", None)
    token = jwt.encode(payload, _private_key, algorithm="RS256")

    result = await verifier.verify_token(token)
    assert result is not None
    assert result.client_id == "auth0|user456"


@pytest.mark.asyncio
async def test_invalid_signature_returns_none(verifier):
    # Make JWKS client raise an exception (simulating wrong key)
    verifier.jwks_client.get_signing_key_from_jwt.side_effect = Exception("bad key")
    token = _make_token()
    result = await verifier.verify_token(token)
    assert result is None
