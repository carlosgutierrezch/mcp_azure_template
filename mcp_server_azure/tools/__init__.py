import importlib

TOOL_MODULES = [
    "execute_query",
    "get_tables",
    "get_table_schema",
    "get_user_assignments",
]

def register_all_tools(mcp) -> None:
    for module_name in TOOL_MODULES:
        module = importlib.import_module(f"{__package__}.{module_name}")
        module.register(mcp)
