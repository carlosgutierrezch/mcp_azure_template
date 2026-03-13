"""
Clone Azure SQL database into local SQL Server for safe testing.

Source auth:
- Azure AD access token (DefaultAzureCredential)

Destination auth:
- Windows Integrated Auth against local SQL Server
"""
import os
import struct
import sys
from datetime import datetime, timezone
from typing import Any

import pyodbc
from azure.identity import DefaultAzureCredential

SQL_COPT_SS_ACCESS_TOKEN = 1256
CHUNK_SIZE = 1000


class CloneError(Exception):
    pass


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def env_flag(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def q_ident(name: str) -> str:
    return f"[{name.replace(']', ']]')}]"


def q_literal(text_value: str) -> str:
    return text_value.replace("'", "''")


def log(msg: str) -> None:
    print(f"[{utc_now_iso()}] {msg}", file=sys.stderr)


def close_quietly(resource: Any) -> None:
    if resource is None:
        return
    try:
        resource.close()
    except Exception:
        pass


def normalize_sql_type(col: dict[str, Any]) -> str:
    data_type = str(col["DATA_TYPE"]).lower()
    max_length = col.get("MAX_LENGTH")
    precision = col.get("NUMERIC_PRECISION")
    scale = col.get("NUMERIC_SCALE")

    if data_type in {"timestamp", "rowversion"}:
        return "VARBINARY(8)"

    if data_type in {"nvarchar", "nchar"}:
        if max_length in (-1, None):
            return f"{data_type.upper()}(MAX)"
        return f"{data_type.upper()}({int(max_length) // 2})"

    if data_type in {"varchar", "char", "varbinary", "binary"}:
        if max_length in (-1, None):
            return f"{data_type.upper()}(MAX)"
        return f"{data_type.upper()}({int(max_length)})"

    if data_type in {"decimal", "numeric"}:
        p = int(precision) if precision is not None else 18
        s = int(scale) if scale is not None else 0
        return f"{data_type.upper()}({p},{s})"

    if data_type in {"datetime2", "time", "datetimeoffset"}:
        dt_precision = col.get("DATETIME_PRECISION")
        if dt_precision is not None:
            return f"{data_type.upper()}({int(dt_precision)})"

    return data_type.upper()


def _format_identity_value(raw_value: Any, default: int) -> str:
    if raw_value is None:
        return str(default)
    try:
        return str(int(raw_value))
    except Exception:
        return str(raw_value)


def build_create_table_sql(schema: str, table: str, columns: list[dict[str, Any]]) -> str:
    col_defs = []
    for col in columns:
        col_name = q_ident(str(col["COLUMN_NAME"]))
        sql_type = normalize_sql_type(col)
        nullable = "NULL" if col["IS_NULLABLE"] else "NOT NULL"
        identity = ""
        if col["IS_IDENTITY"]:
            seed = _format_identity_value(col.get("IDENTITY_SEED"), 1)
            increment = _format_identity_value(col.get("IDENTITY_INCREMENT"), 1)
            identity = f" IDENTITY({seed},{increment})"
        default = f" DEFAULT {col['COLUMN_DEFAULT']}" if col.get("COLUMN_DEFAULT") else ""
        collation = f" COLLATE {col['COLLATION_NAME']}" if col.get("COLLATION_NAME") else ""
        rowguid = " ROWGUIDCOL" if col["IS_ROWGUIDCOL"] else ""

        col_defs.append(f"{col_name} {sql_type}{collation}{identity}{rowguid} {nullable}{default}")

    cols_sql = ",\n    ".join(col_defs)
    return f"CREATE TABLE {q_ident(schema)}.{q_ident(table)} (\n    {cols_sql}\n)"


def get_source_connection(server_name: str, database_name: str) -> pyodbc.Connection:
    credential = DefaultAzureCredential(exclude_interactive_browser_credential=False)
    token = credential.get_token("https://database.windows.net/.default")
    token_bytes = token.token.encode("utf-16-le")
    token_struct = struct.pack(f"<I{len(token_bytes)}s", len(token_bytes), token_bytes)

    conn_str = (
        "DRIVER={ODBC Driver 17 for SQL Server};"
        f"SERVER={server_name};"
        f"DATABASE={database_name};"
        "Encrypt=yes;"
        "TrustServerCertificate=no;"
        "Connection Timeout=30;"
    )
    return pyodbc.connect(conn_str, attrs_before={SQL_COPT_SS_ACCESS_TOKEN: token_struct})


def get_destination_connection(local_server: str, db_name: str) -> pyodbc.Connection:
    conn_str = (
        "DRIVER={ODBC Driver 17 for SQL Server};"
        f"SERVER={local_server};"
        f"DATABASE={db_name};"
        "Trusted_Connection=yes;"
        "Encrypt=no;"
        "TrustServerCertificate=yes;"
        "Connection Timeout=30;"
    )
    return pyodbc.connect(conn_str)


def get_destination_master_connection(local_server: str) -> pyodbc.Connection:
    conn_str = (
        "DRIVER={ODBC Driver 17 for SQL Server};"
        f"SERVER={local_server};"
        "DATABASE=master;"
        "Trusted_Connection=yes;"
        "Encrypt=no;"
        "TrustServerCertificate=yes;"
        "Connection Timeout=30;"
    )
    return pyodbc.connect(conn_str)


def fetch_tables(cur: pyodbc.Cursor) -> list[tuple[str, str]]:
    cur.execute(
        """
        SELECT TABLE_SCHEMA, TABLE_NAME
        FROM INFORMATION_SCHEMA.TABLES
        WHERE TABLE_TYPE = 'BASE TABLE'
        ORDER BY TABLE_SCHEMA, TABLE_NAME
        """
    )
    return [(r.TABLE_SCHEMA, r.TABLE_NAME) for r in cur.fetchall()]


def fetch_columns(cur: pyodbc.Cursor, schema: str, table: str) -> list[dict[str, Any]]:
    cur.execute(
        """
        SELECT
            c.name AS COLUMN_NAME,
            t.name AS DATA_TYPE,
            c.max_length AS MAX_LENGTH,
            c.precision AS NUMERIC_PRECISION,
            c.scale AS NUMERIC_SCALE,
            c.is_nullable AS IS_NULLABLE,
            c.is_identity AS IS_IDENTITY,
            c.is_computed AS IS_COMPUTED,
            c.is_sparse AS IS_SPARSE,
            c.is_rowguidcol AS IS_ROWGUIDCOL,
            t.is_user_defined AS IS_USER_DEFINED,
            dc.definition AS COLUMN_DEFAULT,
            cc.definition AS COMPUTED_DEFINITION,
            c.column_id AS ORDINAL_POSITION,
            c.collation_name AS COLLATION_NAME,
            c.is_xml_document AS IS_XML_DOCUMENT,
            c.generated_always_type AS GENERATED_ALWAYS_TYPE,
            c.encryption_type AS ENCRYPTION_TYPE,
            c.is_filestream AS IS_FILESTREAM,
            c.is_hidden AS IS_HIDDEN,
            c.graph_type AS GRAPH_TYPE,
            c.is_masked AS IS_MASKED,
            ic.seed_value AS IDENTITY_SEED,
            ic.increment_value AS IDENTITY_INCREMENT
        FROM sys.columns c
        INNER JOIN sys.tables tb ON c.object_id = tb.object_id
        INNER JOIN sys.schemas s ON tb.schema_id = s.schema_id
        INNER JOIN sys.types t ON c.user_type_id = t.user_type_id
        LEFT JOIN sys.default_constraints dc ON c.default_object_id = dc.object_id
        LEFT JOIN sys.computed_columns cc ON c.object_id = cc.object_id AND c.column_id = cc.column_id
        LEFT JOIN sys.identity_columns ic ON c.object_id = ic.object_id AND c.column_id = ic.column_id
        WHERE s.name = ? AND tb.name = ?
        ORDER BY c.column_id
        """,
        schema,
        table,
    )

    return [
        {
            "COLUMN_NAME": r.COLUMN_NAME,
            "DATA_TYPE": r.DATA_TYPE,
            "MAX_LENGTH": r.MAX_LENGTH,
            "NUMERIC_PRECISION": r.NUMERIC_PRECISION,
            "NUMERIC_SCALE": r.NUMERIC_SCALE,
            "IS_NULLABLE": bool(r.IS_NULLABLE),
            "IS_IDENTITY": bool(r.IS_IDENTITY),
            "IS_COMPUTED": bool(r.IS_COMPUTED),
            "IS_SPARSE": bool(r.IS_SPARSE),
            "IS_ROWGUIDCOL": bool(r.IS_ROWGUIDCOL),
            "IS_USER_DEFINED": bool(r.IS_USER_DEFINED),
            "COLUMN_DEFAULT": r.COLUMN_DEFAULT,
            "COMPUTED_DEFINITION": r.COMPUTED_DEFINITION,
            "DATETIME_PRECISION": None,
            "COLLATION_NAME": r.COLLATION_NAME,
            "IS_XML_DOCUMENT": bool(r.IS_XML_DOCUMENT),
            "GENERATED_ALWAYS_TYPE": int(r.GENERATED_ALWAYS_TYPE or 0),
            "ENCRYPTION_TYPE": int(r.ENCRYPTION_TYPE or 0),
            "IS_FILESTREAM": bool(r.IS_FILESTREAM),
            "IS_HIDDEN": bool(r.IS_HIDDEN),
            "GRAPH_TYPE": int(r.GRAPH_TYPE or 0),
            "IS_MASKED": bool(r.IS_MASKED),
            "IDENTITY_SEED": r.IDENTITY_SEED,
            "IDENTITY_INCREMENT": r.IDENTITY_INCREMENT,
        }
        for r in cur.fetchall()
    ]


def detect_unsupported_features(columns: list[dict[str, Any]]) -> list[str]:
    unsupported: list[str] = []
    for col in columns:
        col_name = str(col["COLUMN_NAME"])
        if col["IS_COMPUTED"]:
            unsupported.append(f"computed column: {col_name}")
        if col["IS_SPARSE"]:
            unsupported.append(f"sparse column: {col_name}")
        if col["IS_USER_DEFINED"]:
            unsupported.append(f"user-defined type column: {col_name}")
        if col["IS_XML_DOCUMENT"]:
            unsupported.append(f"xml document column: {col_name}")
        if col["GENERATED_ALWAYS_TYPE"]:
            unsupported.append(f"generated always column: {col_name}")
        if col["ENCRYPTION_TYPE"]:
            unsupported.append(f"encrypted column: {col_name}")
        if col["IS_FILESTREAM"]:
            unsupported.append(f"filestream column: {col_name}")
        if col["IS_HIDDEN"]:
            unsupported.append(f"hidden column: {col_name}")
        if col["GRAPH_TYPE"]:
            unsupported.append(f"graph column: {col_name}")
    return unsupported


def fetch_primary_key(cur: pyodbc.Cursor, schema: str, table: str) -> tuple[str, list[str]] | None:
    cur.execute(
        """
        SELECT
            kc.name AS CONSTRAINT_NAME,
            c.name AS COLUMN_NAME,
            ic.key_ordinal AS KEY_ORDINAL
        FROM sys.key_constraints kc
        INNER JOIN sys.tables tb ON kc.parent_object_id = tb.object_id
        INNER JOIN sys.schemas s ON tb.schema_id = s.schema_id
        INNER JOIN sys.index_columns ic ON ic.object_id = kc.parent_object_id AND ic.index_id = kc.unique_index_id
        INNER JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
        WHERE kc.type = 'PK'
          AND s.name = ?
          AND tb.name = ?
        ORDER BY ic.key_ordinal
        """,
        schema,
        table,
    )
    rows = cur.fetchall()
    if not rows:
        return None

    constraint_name = rows[0].CONSTRAINT_NAME
    columns = [r.COLUMN_NAME for r in rows]
    return constraint_name, columns


def fetch_indexes(cur: pyodbc.Cursor, schema: str, table: str) -> list[dict[str, Any]]:
    cur.execute(
        """
        SELECT
            i.name AS INDEX_NAME,
            i.is_unique AS IS_UNIQUE,
            i.type_desc AS TYPE_DESC,
            ic.key_ordinal AS KEY_ORDINAL,
            ic.is_descending_key AS IS_DESC,
            ic.is_included_column AS IS_INCLUDED,
            c.name AS COLUMN_NAME
        FROM sys.indexes i
        INNER JOIN sys.tables tb ON i.object_id = tb.object_id
        INNER JOIN sys.schemas s ON tb.schema_id = s.schema_id
        INNER JOIN sys.index_columns ic ON i.object_id = ic.object_id AND i.index_id = ic.index_id
        INNER JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
        WHERE s.name = ?
          AND tb.name = ?
          AND i.is_primary_key = 0
          AND i.is_unique_constraint = 0
          AND i.name IS NOT NULL
          AND i.type_desc IN ('CLUSTERED', 'NONCLUSTERED')
        ORDER BY i.name, ic.key_ordinal, c.column_id
        """,
        schema,
        table,
    )

    grouped: dict[str, dict[str, Any]] = {}
    for r in cur.fetchall():
        idx = grouped.setdefault(
            r.INDEX_NAME,
            {
                "name": r.INDEX_NAME,
                "is_unique": bool(r.IS_UNIQUE),
                "type_desc": r.TYPE_DESC,
                "key_columns": [],
                "include_columns": [],
            },
        )

        if bool(r.IS_INCLUDED):
            idx["include_columns"].append(r.COLUMN_NAME)
        else:
            order = "DESC" if bool(r.IS_DESC) else "ASC"
            idx["key_columns"].append((r.COLUMN_NAME, order))

    return list(grouped.values())


def fetch_foreign_keys(cur: pyodbc.Cursor) -> list[dict[str, Any]]:
    cur.execute(
        """
        SELECT
            fk.name AS FK_NAME,
            ps.name AS PARENT_SCHEMA,
            pt.name AS PARENT_TABLE,
            pc.name AS PARENT_COLUMN,
            rs.name AS REF_SCHEMA,
            rt.name AS REF_TABLE,
            rc.name AS REF_COLUMN,
            fkc.constraint_column_id AS COL_ORDINAL,
            fk.delete_referential_action_desc AS ON_DELETE_ACTION,
            fk.update_referential_action_desc AS ON_UPDATE_ACTION
        FROM sys.foreign_keys fk
        INNER JOIN sys.foreign_key_columns fkc ON fk.object_id = fkc.constraint_object_id
        INNER JOIN sys.tables pt ON fk.parent_object_id = pt.object_id
        INNER JOIN sys.schemas ps ON pt.schema_id = ps.schema_id
        INNER JOIN sys.columns pc ON pc.object_id = fkc.parent_object_id AND pc.column_id = fkc.parent_column_id
        INNER JOIN sys.tables rt ON fk.referenced_object_id = rt.object_id
        INNER JOIN sys.schemas rs ON rt.schema_id = rs.schema_id
        INNER JOIN sys.columns rc ON rc.object_id = fkc.referenced_object_id AND rc.column_id = fkc.referenced_column_id
        ORDER BY fk.name, fkc.constraint_column_id
        """
    )

    grouped: dict[str, dict[str, Any]] = {}
    for r in cur.fetchall():
        fk = grouped.setdefault(
            r.FK_NAME,
            {
                "name": r.FK_NAME,
                "parent_schema": r.PARENT_SCHEMA,
                "parent_table": r.PARENT_TABLE,
                "ref_schema": r.REF_SCHEMA,
                "ref_table": r.REF_TABLE,
                "on_delete": r.ON_DELETE_ACTION,
                "on_update": r.ON_UPDATE_ACTION,
                "parent_columns": [],
                "ref_columns": [],
            },
        )
        fk["parent_columns"].append(r.PARENT_COLUMN)
        fk["ref_columns"].append(r.REF_COLUMN)

    return list(grouped.values())


def fetch_destination_foreign_keys(cur: pyodbc.Cursor) -> list[tuple[str, str, str]]:
    cur.execute(
        """
        SELECT
            s.name AS TABLE_SCHEMA,
            t.name AS TABLE_NAME,
            fk.name AS FK_NAME
        FROM sys.foreign_keys fk
        INNER JOIN sys.tables t ON fk.parent_object_id = t.object_id
        INNER JOIN sys.schemas s ON t.schema_id = s.schema_id
        ORDER BY s.name, t.name, fk.name
        """
    )
    return [(r.TABLE_SCHEMA, r.TABLE_NAME, r.FK_NAME) for r in cur.fetchall()]


def fetch_destination_tables(cur: pyodbc.Cursor) -> list[tuple[str, str]]:
    cur.execute(
        """
        SELECT s.name AS TABLE_SCHEMA, t.name AS TABLE_NAME
        FROM sys.tables t
        INNER JOIN sys.schemas s ON t.schema_id = s.schema_id
        ORDER BY s.name, t.name
        """
    )
    return [(r.TABLE_SCHEMA, r.TABLE_NAME) for r in cur.fetchall()]


def drop_all_destination_tables(cur: pyodbc.Cursor) -> tuple[int, int]:
    dropped_fks = 0
    dropped_tables = 0

    for schema, table, fk_name in fetch_destination_foreign_keys(cur):
        cur.execute(
            f"ALTER TABLE {q_ident(schema)}.{q_ident(table)} DROP CONSTRAINT {q_ident(fk_name)}"
        )
        dropped_fks += 1

    for schema, table in fetch_destination_tables(cur):
        cur.execute(f"DROP TABLE {q_ident(schema)}.{q_ident(table)}")
        dropped_tables += 1

    return dropped_fks, dropped_tables


def main() -> int:
    server_name = os.getenv("AZURE_SQL_SERVER")
    database_name = os.getenv("AZURE_SQL_DATABASE")
    local_server = os.getenv("LOCAL_SQL_SERVER", "localhost")
    local_db_name = os.getenv("LOCAL_CLONE_DB_NAME", f"{database_name}_clone_local")

    allow_drop = env_flag("CLONE_ALLOW_DROP", default=False)
    dry_run = env_flag("CLONE_DRY_RUN", default=False)
    allow_partial_schema = env_flag("CLONE_ALLOW_PARTIAL_SCHEMA", default=False)

    if not server_name or not database_name:
        log("Missing AZURE_SQL_SERVER/AZURE_SQL_DATABASE env vars")
        return 1

    if "clone" not in local_db_name.lower():
        log("Safety guard failed: LOCAL_CLONE_DB_NAME must contain 'clone'")
        return 1

    log(f"Source: {server_name}/{database_name}")
    log(f"Destination: {local_server}/{local_db_name}")
    log(f"Options: allow_drop={allow_drop}, dry_run={dry_run}, allow_partial_schema={allow_partial_schema}")

    src_conn = None
    src_cur = None
    dst_master = None
    dstm_cur = None
    dst_conn = None
    dst_cur = None

    try:
        src_conn = get_source_connection(server_name, database_name)
        src_cur = src_conn.cursor()

        dst_master = get_destination_master_connection(local_server)
        dst_master.autocommit = True
        dstm_cur = dst_master.cursor()

        if not dry_run:
            dstm_cur.execute(
                f"IF DB_ID(N'{q_literal(local_db_name)}') IS NULL CREATE DATABASE {q_ident(local_db_name)}"
            )

        close_quietly(dstm_cur)
        dstm_cur = None
        close_quietly(dst_master)
        dst_master = None

        dst_conn = get_destination_connection(local_server, local_db_name)
        dst_cur = dst_conn.cursor()

        dst_cur.execute("SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE = 'BASE TABLE'")
        existing_table_count = int(dst_cur.fetchone()[0])
        if existing_table_count > 0 and not allow_drop:
            log(
                "Destination already has tables. Set CLONE_ALLOW_DROP=true to allow destructive refresh."
            )
            return 1
        if existing_table_count > 0 and allow_drop and not dry_run:
            log(f"Destination has {existing_table_count} tables. Dropping existing schema before clone...")
            dropped_fks, dropped_tables = drop_all_destination_tables(dst_cur)
            dst_conn.commit()
            log(f"Dropped {dropped_fks} foreign keys and {dropped_tables} tables")

        tables = fetch_tables(src_cur)
        foreign_keys = fetch_foreign_keys(src_cur)
        log(f"Found {len(tables)} tables and {len(foreign_keys)} foreign keys")

        copied_tables = 0
        failed_tables: list[str] = []
        warnings: list[str] = []

        for schema, table in tables:
            table_fqn = f"{schema}.{table}"
            try:
                columns = fetch_columns(src_cur, schema, table)
                if not columns:
                    warnings.append(f"{table_fqn}: no columns")
                    continue

                unsupported = detect_unsupported_features(columns)
                if unsupported and not allow_partial_schema:
                    raise CloneError(
                        f"Unsupported features in {table_fqn}: {', '.join(unsupported)}. "
                        "Set CLONE_ALLOW_PARTIAL_SCHEMA=true to skip strict fidelity checks."
                    )
                if unsupported:
                    warnings.append(
                        f"{table_fqn}: unsupported features copied partially -> {', '.join(unsupported)}"
                    )

                pk = fetch_primary_key(src_cur, schema, table)
                indexes = fetch_indexes(src_cur, schema, table)

                if dry_run:
                    log(f"DRY-RUN {table_fqn}: would recreate table + copy data + recreate PK/indexes")
                    copied_tables += 1
                    continue

                dst_cur.execute(
                    f"IF SCHEMA_ID(N'{q_literal(schema)}') IS NULL EXEC('CREATE SCHEMA {q_ident(schema)}')"
                )
                dst_cur.execute(
                    f"IF OBJECT_ID(N'{q_literal(schema)}.{q_literal(table)}', N'U') IS NOT NULL DROP TABLE {q_ident(schema)}.{q_ident(table)}"
                )
                dst_cur.execute(build_create_table_sql(schema, table, columns))

                column_names = [str(c["COLUMN_NAME"]) for c in columns]
                quoted_cols = ", ".join(q_ident(c) for c in column_names)
                placeholders = ", ".join("?" for _ in column_names)

                src_cur.execute(f"SELECT {quoted_cols} FROM {q_ident(schema)}.{q_ident(table)}")
                insert_sql = (
                    f"INSERT INTO {q_ident(schema)}.{q_ident(table)} ({quoted_cols}) VALUES ({placeholders})"
                )

                row_count = 0
                dst_cur.fast_executemany = True
                while True:
                    batch = src_cur.fetchmany(CHUNK_SIZE)
                    if not batch:
                        break
                    dst_cur.executemany(insert_sql, batch)
                    row_count += len(batch)

                if pk:
                    pk_name, pk_cols = pk
                    pk_cols_sql = ", ".join(q_ident(c) for c in pk_cols)
                    dst_cur.execute(
                        f"ALTER TABLE {q_ident(schema)}.{q_ident(table)} "
                        f"ADD CONSTRAINT {q_ident(pk_name)} PRIMARY KEY ({pk_cols_sql})"
                    )

                for idx in indexes:
                    if not idx["key_columns"]:
                        continue
                    uniqueness = "UNIQUE " if idx["is_unique"] else ""
                    idx_type = "CLUSTERED" if str(idx["type_desc"]).upper() == "CLUSTERED" else "NONCLUSTERED"
                    key_cols_sql = ", ".join(f"{q_ident(c)} {o}" for c, o in idx["key_columns"])
                    include_sql = ""
                    if idx["include_columns"]:
                        include_sql = " INCLUDE (" + ", ".join(q_ident(c) for c in idx["include_columns"]) + ")"

                    dst_cur.execute(
                        f"CREATE {uniqueness}{idx_type} INDEX {q_ident(idx['name'])} "
                        f"ON {q_ident(schema)}.{q_ident(table)} ({key_cols_sql}){include_sql}"
                    )

                dst_conn.commit()
                copied_tables += 1
                log(f"Copied {table_fqn}: {row_count} rows")
            except Exception as e:
                dst_conn.rollback()
                failed_tables.append(table_fqn)
                log(f"FAILED {table_fqn}: {e}")

        # Recreate FKs after all tables are loaded.
        fk_failures = 0
        if not dry_run:
            for fk in foreign_keys:
                try:
                    parent_cols = ", ".join(q_ident(c) for c in fk["parent_columns"])
                    ref_cols = ", ".join(q_ident(c) for c in fk["ref_columns"])
                    on_delete = f" ON DELETE {fk['on_delete']}" if fk["on_delete"] != "NO_ACTION" else ""
                    on_update = f" ON UPDATE {fk['on_update']}" if fk["on_update"] != "NO_ACTION" else ""

                    dst_cur.execute(
                        f"ALTER TABLE {q_ident(fk['parent_schema'])}.{q_ident(fk['parent_table'])} WITH CHECK "
                        f"ADD CONSTRAINT {q_ident(fk['name'])} FOREIGN KEY ({parent_cols}) "
                        f"REFERENCES {q_ident(fk['ref_schema'])}.{q_ident(fk['ref_table'])} ({ref_cols})"
                        f"{on_delete}{on_update}"
                    )
                    dst_cur.execute(
                        f"ALTER TABLE {q_ident(fk['parent_schema'])}.{q_ident(fk['parent_table'])} "
                        f"CHECK CONSTRAINT {q_ident(fk['name'])}"
                    )
                    dst_conn.commit()
                except Exception as e:
                    fk_failures += 1
                    warnings.append(f"FK {fk['name']} not recreated: {e}")
                    dst_conn.rollback()

        log(
            f"Done. Copied: {copied_tables}/{len(tables)}; Failed tables: {len(failed_tables)}; "
            f"FK failures: {fk_failures if not dry_run else 0}"
        )
        if warnings:
            log("Warnings:")
            for w in warnings:
                log(f"- {w}")

        if failed_tables:
            log("Failed tables: " + ", ".join(failed_tables))
            return 2
        return 0
    finally:
        close_quietly(src_cur)
        close_quietly(src_conn)
        close_quietly(dstm_cur)
        close_quietly(dst_master)
        close_quietly(dst_cur)
        close_quietly(dst_conn)


if __name__ == "__main__":
    raise SystemExit(main())
