"""Tests for table_policy module — get_allowed_tables and enforce_table_policy."""

import json

from mcp_server_azure.table_policy import (
    TABLE_POLICIES,
    enforce_table_policy,
    get_allowed_tables,
)


# ── get_allowed_tables ───────────────────────────────────────────────

def test_none_scopes_returns_none():
    """stdio mode — no restriction."""
    assert get_allowed_tables(None) is None


def test_admin_scope_returns_none():
    """Admin has wildcard — no restriction."""
    assert get_allowed_tables(["admin"]) is None


def test_single_role_returns_allowed_tables():
    result = get_allowed_tables(["query.read"])
    expected = {t.lower() for t in TABLE_POLICIES["query.read"]}
    assert result == expected


def test_multiple_roles_returns_union():
    result = get_allowed_tables(["query.read", "hr.read"])
    expected = {t.lower() for t in TABLE_POLICIES["query.read"]}
    expected |= {t.lower() for t in TABLE_POLICIES["hr.read"]}
    assert result == expected


def test_unknown_role_returns_empty_set():
    result = get_allowed_tables(["unknown.role"])
    assert result == set()


def test_empty_scopes_returns_empty_set():
    result = get_allowed_tables([])
    assert result == set()


def test_schema_read_not_in_policy_returns_empty():
    """schema.read is not in TABLE_POLICIES — returns empty set (metadata-only role)."""
    result = get_allowed_tables(["schema.read"])
    assert result == set()


def test_schema_read_does_not_grant_data_access():
    """schema.read combined with query.read should NOT add wildcard."""
    result = get_allowed_tables(["query.read", "schema.read"])
    expected = {t.lower() for t in TABLE_POLICIES["query.read"]}
    assert result == expected


# ── enforce_table_policy ─────────────────────────────────────────────

def test_enforce_allows_permitted_table():
    result = enforce_table_policy(
        "SELECT * FROM dbo.Projects", ["query.read"]
    )
    assert result is None


def test_enforce_denies_unpermitted_table():
    result = enforce_table_policy(
        "SELECT * FROM secret.Salaries", ["query.read"]
    )
    parsed = json.loads(result)
    assert parsed["code"] == "TABLE_ACCESS_DENIED"
    assert "secret.salaries" in parsed["error"]


def test_enforce_admin_allows_any_table():
    result = enforce_table_policy(
        "SELECT * FROM secret.Anything", ["admin"]
    )
    assert result is None


def test_enforce_stdio_mode_allows_all():
    result = enforce_table_policy(
        "SELECT * FROM secret.Salaries", None
    )
    assert result is None


def test_enforce_mixed_allowed_and_denied():
    sql = "SELECT * FROM dbo.Projects JOIN secret.Salaries ON 1=1"
    result = enforce_table_policy(sql, ["query.read"])
    parsed = json.loads(result)
    assert parsed["code"] == "TABLE_ACCESS_DENIED"
    assert "secret.salaries" in parsed["error"]


def test_enforce_case_insensitive():
    result = enforce_table_policy(
        "SELECT * FROM DBO.PROJECTS", ["query.read"]
    )
    assert result is None


def test_enforce_multiple_roles_union():
    """hr.read allows dbo.Users, query.read does not — combined should allow."""
    result = enforce_table_policy(
        "SELECT * FROM dbo.Users", ["query.read", "hr.read"]
    )
    assert result is None


def test_enforce_unknown_role_denies_everything():
    result = enforce_table_policy(
        "SELECT * FROM dbo.Projects", ["unknown.role"]
    )
    parsed = json.loads(result)
    assert parsed["code"] == "TABLE_ACCESS_DENIED"
