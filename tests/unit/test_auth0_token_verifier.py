"""Tests for EntraTokenVerifier."""

import time
from unittest.mock import patch, MagicMock

import pytest
import jwt

from mcp_server_azure.auth import EntraTokenVerifier


TENANT_ID = "956cd31d-b80d-48be-93a9-2a68c62bda55"
CLIENT_ID = "test-client-id-00000"
ISSUER_V2 = f"https://login.microsoftonline.com/{TENANT_ID}/v2.0"
ISSUER_V1 = f"https://sts.windows.net/{TENANT_ID}/"

# Generate a test RSA key pair for signing JWTs
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization

_private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_public_key = _private_key.public_key()


def _make_token(payload_overrides=None, key=None):
    """Helper to create a signed JWT."""
    payload = {
        "iss": ISSUER_V2,
        "aud": CLIENT_ID,
        "sub": "user-object-id-123",
        "azp": "client-app-id-456",
        "exp": int(time.time()) + 3600,
        "iat": int(time.time()),
        "roles": ["query.read", "schema.read"],
    }
    if payload_overrides:
        payload.update(payload_overrides)
    return jwt.encode(payload, key or _private_key, algorithm="RS256")


@pytest.fixture
def verifier():
    v = EntraTokenVerifier(TENANT_ID, CLIENT_ID)
    # Patch the JWKS client to return our test public key
    mock_signing_key = MagicMock()
    mock_signing_key.key = _public_key
    v.jwks_client = MagicMock()
    v.jwks_client.get_signing_key_from_jwt = MagicMock(return_value=mock_signing_key)
    return v


async def test_valid_token_returns_access_token(verifier):
    token = _make_token()
    result = await verifier.verify_token(token)

    assert result is not None
    assert result.client_id == "client-app-id-456"
    assert "query.read" in result.scopes
    assert "schema.read" in result.scopes
    assert result.token == token


async def test_expired_token_returns_none(verifier):
    token = _make_token({"exp": int(time.time()) - 100})
    result = await verifier.verify_token(token)
    assert result is None


async def test_wrong_audience_returns_none(verifier):
    token = _make_token({"aud": "wrong-audience"})
    result = await verifier.verify_token(token)
    assert result is None


async def test_wrong_issuer_returns_none(verifier):
    token = _make_token({"iss": "https://wrong-issuer.com/"})
    result = await verifier.verify_token(token)
    assert result is None


async def test_extracts_roles_from_roles_claim(verifier):
    token = _make_token({"roles": ["admin", "hr.read"]})
    result = await verifier.verify_token(token)

    assert result is not None
    assert "admin" in result.scopes
    assert "hr.read" in result.scopes


async def test_empty_roles_returns_empty_scopes(verifier):
    token = _make_token({"roles": []})
    result = await verifier.verify_token(token)

    assert result is not None
    assert result.scopes == []


async def test_no_roles_claim_returns_empty_scopes(verifier):
    payload = {
        "iss": ISSUER_V2,
        "aud": CLIENT_ID,
        "sub": "user-object-id-123",
        "azp": "client-app-id-456",
        "exp": int(time.time()) + 3600,
        "iat": int(time.time()),
    }
    token = jwt.encode(payload, _private_key, algorithm="RS256")
    result = await verifier.verify_token(token)

    assert result is not None
    assert result.scopes == []


async def test_falls_back_to_sub_if_no_azp(verifier):
    payload = {
        "iss": ISSUER_V2,
        "aud": CLIENT_ID,
        "sub": "user-object-id-789",
        "exp": int(time.time()) + 3600,
        "iat": int(time.time()),
        "roles": ["query.read"],
    }
    token = jwt.encode(payload, _private_key, algorithm="RS256")
    result = await verifier.verify_token(token)

    assert result is not None
    assert result.client_id == "user-object-id-789"


async def test_v1_issuer_also_accepted(verifier):
    token = _make_token({"iss": ISSUER_V1})
    result = await verifier.verify_token(token)

    assert result is not None
    assert "query.read" in result.scopes


async def test_invalid_signature_returns_none(verifier):
    # Make JWKS client raise an exception (simulating wrong key)
    verifier.jwks_client.get_signing_key_from_jwt.side_effect = Exception("bad key")
    token = _make_token()
    result = await verifier.verify_token(token)
    assert result is None
