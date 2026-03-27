"""Tests for read-only query validation in common.py."""

import unittest

from mcp_server_azure.tools.common import _validate_read_only_query, _parse_table_name


class ReadOnlyValidationTests(unittest.TestCase):
    def test_allows_single_select(self):
        query = "SELECT TOP 10 * FROM dbo.Users;"
        self.assertEqual(
            _validate_read_only_query(query),
            "SELECT TOP 10 * FROM dbo.Users",
        )

    def test_allows_single_with_select(self):
        query = "WITH cte AS (SELECT 1 AS x) SELECT x FROM cte"
        self.assertEqual(_validate_read_only_query(query), query)

    def test_blocks_empty_query(self):
        with self.assertRaisesRegex(ValueError, "empty"):
            _validate_read_only_query("   ")

    def test_blocks_multi_statement(self):
        with self.assertRaisesRegex(ValueError, "single SQL statement"):
            _validate_read_only_query("SELECT 1; SELECT 2")

    def test_blocks_non_select_statement(self):
        with self.assertRaisesRegex(ValueError, "Only SELECT queries are allowed"):
            _validate_read_only_query("UPDATE dbo.Users SET name = 'x'")

    def test_blocks_ddl_and_dml_keywords(self):
        with self.assertRaisesRegex(ValueError, "Read-only query validation failed"):
            _validate_read_only_query("SELECT * INTO #tmp FROM dbo.Users")

    def test_ignores_keywords_inside_literals_and_comments(self):
        query = "SELECT 'delete from users' AS note -- drop table\n"
        self.assertEqual(
            _validate_read_only_query(query),
            "SELECT 'delete from users' AS note -- drop table",
        )

    def test_identifier_validation_rejects_invalid_names(self):
        with self.assertRaisesRegex(ValueError, "Invalid table"):
            _parse_table_name("dbo.Users;DROP")


if __name__ == "__main__":
    unittest.main()
