"""
Table-level access control policies.

Maps JWT roles to sets of allowed tables (as ``schema.table`` strings).
The wildcard ``"*"`` means unrestricted access to all tables.
"""

from __future__ import annotations

import logging
from typing import Optional

from .tools.common import _extract_table_references, _error_response

logger = logging.getLogger(__name__)

# ── Policy definition ────────────────────────────────────────────────
# Each key is a JWT role (from AccessToken.scopes).
# Each value is a list of "schema.table" patterns the role may access.
# "*" means unrestricted.

TABLE_POLICIES: dict[str, list[str]] = {
    "admin": ["*"],
    "query.read": [
        "dbo.Projects",
        "dbo.Clients",
        "dbo.Contracts",
        "dbo.ProjectTeam",
    ],
    # schema.read is intentionally absent — it only gates metadata tools
    # (get_tables, get_table_schema) via @require_scopes, not data access.
    # Including it here with "*" would bypass table policy for execute_query.
    "hr.read": [
        "dbo.Users",
        "dbo.ProjectTeam",
        "dbo.Addresses",
    ],
}


def get_allowed_tables(scopes: Optional[list[str]]) -> Optional[set[str]]:
    """Compute the union of allowed tables for the given scopes.

    Returns:
        ``None`` — if *scopes* is ``None`` (stdio mode) or any role
        grants ``"*"`` → no restriction.
        ``set[str]`` — lowercased ``schema.table`` strings the user may access.
    """
    if scopes is None:
        return None  # stdio mode: unrestricted

    allowed: set[str] = set()
    for scope in scopes:
        tables = TABLE_POLICIES.get(scope, [])
        if "*" in tables:
            return None  # wildcard: unrestricted
        allowed.update(t.lower() for t in tables)

    return allowed


def enforce_table_policy(sql: str, scopes: Optional[list[str]]) -> Optional[str]:
    """Check that every table referenced in *sql* is allowed by *scopes*.

    Returns:
        ``None`` — access is permitted.
        ``str``  — JSON error string (code ``TABLE_ACCESS_DENIED``) if denied.
    """
    allowed = get_allowed_tables(scopes)
    if allowed is None:
        return None  # unrestricted

    referenced = _extract_table_references(sql)
    denied = referenced - allowed
    if denied:
        sorted_denied = sorted(denied)
        return _error_response(
            f"Access denied to table(s): {', '.join(sorted_denied)}",
            code="TABLE_ACCESS_DENIED",
        )
    return None
