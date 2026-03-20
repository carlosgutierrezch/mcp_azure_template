import importlib.util
import pathlib
import sys
import types
import unittest
from unittest.mock import patch


def _load_tools_init_module():
    repo_root = pathlib.Path(__file__).resolve().parents[1]
    init_path = repo_root / "mcp_server_azure" / "tools" / "__init__.py"

    module_name = "et_tools_init_under_test"
    if module_name in sys.modules:
        return sys.modules[module_name]

    spec = importlib.util.spec_from_file_location(module_name, init_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to load {init_path}")

    module = importlib.util.module_from_spec(spec)
    module.__package__ = "fake_tools_package"
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


TOOLS_INIT = _load_tools_init_module()


class ToolRegistrationTests(unittest.TestCase):
    def test_expected_tool_list(self):
        self.assertEqual(
            TOOLS_INIT.TOOL_MODULES,
            ["execute_query", "get_tables", "get_table_schema", "get_user_assignments"],
        )

    def test_register_all_tools_calls_each_module_register(self):
        fake_modules = {}
        for module_name in TOOLS_INIT.TOOL_MODULES:
            module = types.SimpleNamespace(register=lambda mcp, n=module_name: mcp.append(n))
            fake_modules[module_name] = module

        mcp_calls = []

        def _fake_import(name):
            suffix = name.split(".")[-1]
            return fake_modules[suffix]

        with patch.object(TOOLS_INIT.importlib, "import_module", side_effect=_fake_import):
            TOOLS_INIT.register_all_tools(mcp_calls)

        self.assertEqual(mcp_calls, TOOLS_INIT.TOOL_MODULES)


if __name__ == "__main__":
    unittest.main()
