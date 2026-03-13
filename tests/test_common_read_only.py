import importlib.util
import pathlib
import sys
import types
import unittest


def _load_common_module():
    repo_root = pathlib.Path(__file__).resolve().parents[1]
    common_path = repo_root / "mcp_server_azure" / "tools" / "common.py"

    fake_connection_module = types.ModuleType("connection_engine")

    async def _fake_get_engine():
        raise RuntimeError("Engine should not be used in validator unit tests")

    fake_connection_module.get_azure_engine = _fake_get_engine
    sys.modules["connection_engine"] = fake_connection_module

    module_name = "et_common_under_test"
    if module_name in sys.modules:
        return sys.modules[module_name]

    spec = importlib.util.spec_from_file_location(module_name, common_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to load {common_path}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


COMMON = _load_common_module()


class ReadOnlyValidationTests(unittest.TestCase):
    def test_allows_single_select(self):
        query = "SELECT TOP 10 * FROM dbo.Users;"
        self.assertEqual(
            COMMON._validate_read_only_query(query),
            "SELECT TOP 10 * FROM dbo.Users",
        )

    def test_allows_single_with_select(self):
        query = "WITH cte AS (SELECT 1 AS x) SELECT x FROM cte"
        self.assertEqual(COMMON._validate_read_only_query(query), query)

    def test_blocks_empty_query(self):
        with self.assertRaisesRegex(ValueError, "empty"):
            COMMON._validate_read_only_query("   ")

    def test_blocks_multi_statement(self):
        with self.assertRaisesRegex(ValueError, "single SQL statement"):
            COMMON._validate_read_only_query("SELECT 1; SELECT 2")

    def test_blocks_non_select_statement(self):
        with self.assertRaisesRegex(ValueError, "Only SELECT queries are allowed"):
            COMMON._validate_read_only_query("UPDATE dbo.Users SET name = 'x'")

    def test_blocks_ddl_and_dml_keywords(self):
        with self.assertRaisesRegex(ValueError, "Read-only query validation failed"):
            COMMON._validate_read_only_query("SELECT * INTO #tmp FROM dbo.Users")

    def test_ignores_keywords_inside_literals_and_comments(self):
        query = "SELECT 'delete from users' AS note -- drop table\n"
        self.assertEqual(
            COMMON._validate_read_only_query(query),
            "SELECT 'delete from users' AS note -- drop table",
        )

    def test_identifier_validation_rejects_invalid_names(self):
        with self.assertRaisesRegex(ValueError, "Invalid table"):
            COMMON._parse_table_name("dbo.Users;DROP")


if __name__ == "__main__":
    unittest.main()
