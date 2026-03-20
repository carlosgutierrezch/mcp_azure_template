import json
import logging
from sqlalchemy import text
from ..auth import require_scopes
from .common import _error_response, get_azure_engine

logger = logging.getLogger(__name__)

@require_scopes("schema:read")
async def get_tables() -> str:
    """
    Get list of all tables in the ET database.
    
    Returns:
        JSON string with list of tables including schema, name, and full name
    """
    try:
        engine = await get_azure_engine()
        
        query = text("""
            SELECT TABLE_SCHEMA, TABLE_NAME, TABLE_TYPE
            FROM INFORMATION_SCHEMA.TABLES 
            WHERE TABLE_TYPE = 'BASE TABLE'
            ORDER BY TABLE_SCHEMA, TABLE_NAME
        """)
        
        with engine.connect() as connection:
            result = connection.execute(query)
            tables = [
                {
                    "schema": row.TABLE_SCHEMA,
                    "name": row.TABLE_NAME,
                    "full_name": f"{row.TABLE_SCHEMA}.{row.TABLE_NAME}"
                }
                for row in result.fetchall()
            ]
        
        return json.dumps({"tables": tables, "count": len(tables)}, indent=2)
        
    except Exception:
        logger.exception("get_tables failed")
        return _error_response("Failed to get tables", code="GET_TABLES_ERROR")

def register(mcp) -> None:
    mcp.tool()(get_tables)
