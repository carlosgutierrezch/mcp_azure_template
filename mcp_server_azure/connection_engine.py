import asyncio
import logging
import os
import struct
import urllib.parse
from typing import Optional

from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine

# Load environment variables
load_dotenv()

logger = logging.getLogger(__name__)

# Database configuration
LOCAL_DB = os.getenv("LOCAL_DB", "false").lower() == "true"
SERVER_NAME = os.getenv("AZURE_SQL_SERVER")
DATABASE_NAME = os.getenv("AZURE_SQL_DATABASE")

SQL_COPT_SS_ACCESS_TOKEN = 1256
AZURE_POOL_RECYCLE_SECONDS = int(os.getenv("AZURE_POOL_RECYCLE_SECONDS", "2700"))

# Global engine instance (singleton pattern)
_engine: Optional[Engine] = None
_engine_lock = asyncio.Lock()


def _build_odbc_conn_str(conn_params: dict[str, str]) -> str:
    return urllib.parse.quote_plus(";".join([f"{key}={value}" for key, value in conn_params.items()]))


async def get_azure_engine() -> Engine:
    """Create or return existing SQLAlchemy engine (singleton pattern).

    Uses an asyncio lock to prevent duplicate engine creation
    when multiple coroutines race on first access.
    """
    global _engine

    if _engine is not None:
        return _engine

    async with _engine_lock:
        if _engine is not None:
            return _engine

        try:
            _engine = _create_local_engine() if LOCAL_DB else _create_azure_engine()
            return _engine
        except Exception as e:
            connection_type = "local SQL Server" if LOCAL_DB else "Azure SQL Database"
            raise RuntimeError(f"Failed to create {connection_type} engine") from e


def _create_local_engine() -> Engine:
    """Create a SQLAlchemy engine for local SQL Server using Windows authentication."""
    if not SERVER_NAME or not DATABASE_NAME:
        raise ValueError("Missing local SQL configuration: AZURE_SQL_SERVER/AZURE_SQL_DATABASE")

    conn_str = _build_odbc_conn_str(
        {
            "DRIVER": "{ODBC Driver 17 for SQL Server}",
            "SERVER": SERVER_NAME,
            "DATABASE": DATABASE_NAME,
            "Trusted_Connection": "yes",
            "Encrypt": "no",
            "Connection Timeout": "30",
        }
    )

    engine = create_engine(
        f"mssql+pyodbc:///?odbc_connect={conn_str}",
        pool_pre_ping=True,
    )
    logger.info("Connected to local SQL Server: %s/%s", SERVER_NAME, DATABASE_NAME)
    return engine


def _create_azure_engine() -> Engine:
    """Create SQLAlchemy engine for Azure SQL with token refreshed on each new DBAPI connection."""
    if not SERVER_NAME or not DATABASE_NAME:
        raise ValueError("Missing Azure SQL configuration: AZURE_SQL_SERVER/AZURE_SQL_DATABASE")

    logger.info("Attempting Azure SQL engine initialization: %s/%s", SERVER_NAME, DATABASE_NAME)
    credential = DefaultAzureCredential(exclude_interactive_browser_credential=False)

    conn_str = _build_odbc_conn_str(
        {
            "DRIVER": "{ODBC Driver 17 for SQL Server}",
            "SERVER": SERVER_NAME,
            "DATABASE": DATABASE_NAME,
            "Encrypt": "yes",
            "TrustServerCertificate": "no",
            "Connection Timeout": "30",
        }
    )

    engine = create_engine(
        f"mssql+pyodbc:///?odbc_connect={conn_str}",
        pool_pre_ping=True,
        pool_recycle=AZURE_POOL_RECYCLE_SECONDS,
    )

    @event.listens_for(engine, "do_connect")
    def _inject_access_token(dialect, conn_rec, cargs, cparams):  # noqa: ANN001
        token = credential.get_token("https://database.windows.net/.default")
        token_bytes = token.token.encode("utf-16-le")
        token_struct = struct.pack(f"<I{len(token_bytes)}s", len(token_bytes), token_bytes)
        attrs_before = dict(cparams.get("attrs_before", {}))
        attrs_before[SQL_COPT_SS_ACCESS_TOKEN] = token_struct
        cparams["attrs_before"] = attrs_before

    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))

    logger.info("Connected to Azure SQL Database: %s/%s", SERVER_NAME, DATABASE_NAME)
    return engine
