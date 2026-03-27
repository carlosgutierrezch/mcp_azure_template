"""Tests for _extract_table_references in common.py."""

from mcp_server_azure.tools.common import _extract_table_references


def test_simple_select_from_single_table():
    assert _extract_table_references("SELECT * FROM Users") == {"dbo.users"}


def test_schema_qualified_table():
    assert _extract_table_references("SELECT * FROM hr.Employees") == {"hr.employees"}


def test_multiple_tables_with_join():
    sql = "SELECT * FROM Users u JOIN Projects p ON u.Id = p.OwnerId"
    assert _extract_table_references(sql) == {"dbo.users", "dbo.projects"}


def test_left_join():
    sql = "SELECT * FROM Users LEFT JOIN ProjectTeam ON Users.Id = ProjectTeam.UserId"
    assert _extract_table_references(sql) == {"dbo.users", "dbo.projectteam"}


def test_multiple_join_types():
    sql = (
        "SELECT * FROM A "
        "INNER JOIN B ON A.id = B.id "
        "LEFT OUTER JOIN C ON B.id = C.id "
        "CROSS JOIN D"
    )
    assert _extract_table_references(sql) == {"dbo.a", "dbo.b", "dbo.c", "dbo.d"}


def test_table_with_as_alias():
    assert _extract_table_references("SELECT * FROM Users AS u") == {"dbo.users"}


def test_table_with_bare_alias():
    assert _extract_table_references("SELECT * FROM Users u") == {"dbo.users"}


def test_schema_qualified_with_alias():
    assert _extract_table_references("SELECT * FROM dbo.Users AS u") == {"dbo.users"}


def test_cte_names_excluded():
    sql = "WITH cte AS (SELECT 1 AS x) SELECT x FROM cte"
    assert _extract_table_references(sql) == set()


def test_cte_with_real_table_inside():
    sql = "WITH cte AS (SELECT * FROM Users) SELECT * FROM cte"
    assert _extract_table_references(sql) == {"dbo.users"}


def test_multiple_ctes():
    sql = (
        "WITH a AS (SELECT * FROM T1), "
        "b AS (SELECT * FROM T2) "
        "SELECT * FROM a JOIN b ON a.id = b.id"
    )
    assert _extract_table_references(sql) == {"dbo.t1", "dbo.t2"}


def test_subquery_tables_included():
    sql = "SELECT * FROM (SELECT * FROM Users) AS sub"
    assert _extract_table_references(sql) == {"dbo.users"}


def test_case_insensitive():
    assert _extract_table_references("SELECT * FROM DBO.USERS") == {"dbo.users"}


def test_mixed_schema_and_unqualified():
    sql = "SELECT * FROM dbo.Users JOIN Projects ON dbo.Users.Id = Projects.OwnerId"
    assert _extract_table_references(sql) == {"dbo.users", "dbo.projects"}


def test_no_from_clause():
    assert _extract_table_references("SELECT 1") == set()


def test_comments_ignored():
    sql = "SELECT * FROM Users -- FROM SecretTable"
    assert _extract_table_references(sql) == {"dbo.users"}


def test_string_literals_ignored():
    sql = "SELECT * FROM Users WHERE name = 'FROM Secrets'"
    assert _extract_table_references(sql) == {"dbo.users"}
