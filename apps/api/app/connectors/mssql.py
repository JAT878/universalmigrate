"""SQL Server connector — uses pymssql (sync, wrapped in asyncio.to_thread)."""
from __future__ import annotations

import asyncio
import time
from typing import Any, Dict, List, Optional, Tuple

from ..core.type_engine import mssql_to_universal
from ..core.urm import (
    ConversionWarning,
    URMCheckConstraint,
    URMColumn,
    URMForeignKey,
    URMIndex,
    URMSchema,
    URMTable,
)
from .base import BaseConnector


class MSSQLConnector(BaseConnector):
    ENGINE_TYPE = "MSSQL"

    def _connect_sync(self):  # type: ignore[return]
        import pymssql  # noqa: PLC0415

        return pymssql.connect(
            server=self._host,
            port=str(self._port),
            database=self._database,
            user=self._username,
            password=self._password,
            login_timeout=self._connect_timeout,
            as_dict=True,
        )

    async def test_connection(self) -> tuple[bool, Optional[float], Optional[str]]:
        t0 = time.monotonic()
        try:
            def _test():
                with self._connect_sync() as conn:
                    with conn.cursor() as cur:
                        cur.execute("SELECT 1 AS n")
                        cur.fetchone()

            await asyncio.to_thread(_test)
            return True, (time.monotonic() - t0) * 1000, None
        except Exception as exc:
            return False, None, self._sanitise_error(exc)

    async def introspect(self, schema: Optional[str] = None) -> URMSchema:
        def _introspect() -> List[URMTable]:
            with self._connect_sync() as conn:
                db_schema = schema or "dbo"
                tables = self._introspect_tables_sync(conn, db_schema)
                return tables

        tables = await asyncio.to_thread(_introspect)
        return URMSchema(engine_type="MSSQL", source_schema=schema or "dbo", tables=tables)

    # ------------------------------------------------------------------
    # Synchronous helpers (run via to_thread)
    # ------------------------------------------------------------------

    def _fetch(self, conn: Any, sql: str, params: Tuple = ()) -> List[Dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()

    def _introspect_tables_sync(self, conn: Any, schema: str) -> List[URMTable]:
        rows = self._fetch(
            conn,
            """
            SELECT TABLE_NAME
            FROM information_schema.TABLES
            WHERE TABLE_SCHEMA = %s AND TABLE_TYPE = 'BASE TABLE'
            ORDER BY TABLE_NAME
            """,
            (schema,),
        )
        return [self._introspect_table_sync(conn, schema, r["TABLE_NAME"]) for r in rows]

    def _introspect_table_sync(self, conn: Any, schema: str, table_name: str) -> URMTable:
        columns, _ = self._introspect_columns_sync(conn, schema, table_name)
        pk = self._introspect_pk_sync(conn, schema, table_name)
        fks = self._introspect_fks_sync(conn, schema, table_name)
        indexes = self._introspect_indexes_sync(conn, schema, table_name)
        checks = self._introspect_checks_sync(conn, schema, table_name)
        uniques = self._introspect_uniques_sync(conn, schema, table_name)

        pk_set = set(pk)
        for col in columns:
            if col.name in pk_set:
                col.is_primary_key = True

        return URMTable(
            name=table_name,
            db_schema=schema,
            columns=columns,
            primary_key=pk,
            unique_constraints=uniques,
            indexes=indexes,
            foreign_keys=fks,
            check_constraints=checks,
        )

    def _introspect_columns_sync(
        self, conn: Any, schema: str, table_name: str
    ) -> Tuple[List[URMColumn], List[ConversionWarning]]:
        rows = self._fetch(
            conn,
            """
            SELECT
                c.COLUMN_NAME, c.DATA_TYPE, c.CHARACTER_MAXIMUM_LENGTH,
                c.NUMERIC_PRECISION, c.NUMERIC_SCALE,
                c.IS_NULLABLE, c.COLUMN_DEFAULT,
                COLUMNPROPERTY(
                    OBJECT_ID(%s + '.' + %s), c.COLUMN_NAME, 'IsIdentity'
                ) AS is_identity
            FROM information_schema.COLUMNS c
            WHERE c.TABLE_SCHEMA = %s AND c.TABLE_NAME = %s
            ORDER BY c.ORDINAL_POSITION
            """,
            (schema, table_name, schema, table_name),
        )

        columns: List[URMColumn] = []
        all_warnings: List[ConversionWarning] = []

        for row in rows:
            type_str = row["DATA_TYPE"]
            # Handle MAX lengths
            if row["CHARACTER_MAXIMUM_LENGTH"] == -1:
                type_str = type_str + "(MAX)"

            ut, precision, scale, warnings = mssql_to_universal(type_str, column=row["COLUMN_NAME"])
            all_warnings.extend(warnings)

            length = row["CHARACTER_MAXIMUM_LENGTH"]
            if length == -1:
                length = None  # MAX

            col = URMColumn(
                name=row["COLUMN_NAME"],
                universal_type=ut,
                nullable=row["IS_NULLABLE"] == "YES",
                is_auto_increment=bool(row.get("is_identity")),
                length=length,
                precision=precision or row["NUMERIC_PRECISION"],
                scale=scale or row["NUMERIC_SCALE"],
            )
            columns.append(col)

        return columns, all_warnings

    def _introspect_pk_sync(self, conn: Any, schema: str, table_name: str) -> List[str]:
        rows = self._fetch(
            conn,
            """
            SELECT kcu.COLUMN_NAME
            FROM information_schema.TABLE_CONSTRAINTS tc
            JOIN information_schema.KEY_COLUMN_USAGE kcu
              ON kcu.CONSTRAINT_NAME = tc.CONSTRAINT_NAME
             AND kcu.TABLE_SCHEMA = tc.TABLE_SCHEMA
            WHERE tc.CONSTRAINT_TYPE = 'PRIMARY KEY'
              AND tc.TABLE_SCHEMA = %s AND tc.TABLE_NAME = %s
            ORDER BY kcu.ORDINAL_POSITION
            """,
            (schema, table_name),
        )
        return [r["COLUMN_NAME"] for r in rows]

    def _introspect_fks_sync(self, conn: Any, schema: str, table_name: str) -> List[URMForeignKey]:
        rows = self._fetch(
            conn,
            """
            SELECT
                fk.name AS fk_name,
                COL_NAME(fkc.parent_object_id, fkc.parent_column_id)   AS col,
                OBJECT_NAME(fk.referenced_object_id)                    AS ref_table,
                COL_NAME(fkc.referenced_object_id, fkc.referenced_column_id) AS ref_col,
                fk.delete_referential_action_desc AS del_rule,
                fk.update_referential_action_desc AS upd_rule
            FROM sys.foreign_keys fk
            JOIN sys.foreign_key_columns fkc ON fkc.constraint_object_id = fk.object_id
            WHERE OBJECT_SCHEMA_NAME(fk.parent_object_id) = %s
              AND OBJECT_NAME(fk.parent_object_id)        = %s
            ORDER BY fk.name, fkc.constraint_column_id
            """,
            (schema, table_name),
        )
        fk_map: Dict[str, Any] = {}
        for row in rows:
            n = row["fk_name"]
            if n not in fk_map:
                fk_map[n] = {
                    "name": n, "columns": [],
                    "ref_table": row["ref_table"], "ref_columns": [],
                    "on_delete": row["del_rule"], "on_update": row["upd_rule"],
                }
            fk_map[n]["columns"].append(row["col"])
            fk_map[n]["ref_columns"].append(row["ref_col"])
        return [URMForeignKey(**v) for v in fk_map.values()]

    def _introspect_indexes_sync(self, conn: Any, schema: str, table_name: str) -> List[URMIndex]:
        rows = self._fetch(
            conn,
            """
            SELECT
                i.name AS idx_name,
                i.is_unique,
                i.is_primary_key,
                i.type_desc AS method,
                COL_NAME(ic.object_id, ic.column_id) AS col_name
            FROM sys.indexes i
            JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id
            WHERE OBJECT_SCHEMA_NAME(i.object_id) = %s
              AND OBJECT_NAME(i.object_id) = %s
              AND i.name IS NOT NULL
            ORDER BY i.name, ic.key_ordinal
            """,
            (schema, table_name),
        )
        idx_map: Dict[str, Any] = {}
        for row in rows:
            n = row["idx_name"]
            if n not in idx_map:
                idx_map[n] = {
                    "name": n, "columns": [],
                    "is_unique": bool(row["is_unique"]),
                    "is_primary": bool(row["is_primary_key"]),
                    "method": row["method"],
                }
            if row["col_name"]:
                idx_map[n]["columns"].append(row["col_name"])
        return [URMIndex(**v) for v in idx_map.values()]

    def _introspect_checks_sync(
        self, conn: Any, schema: str, table_name: str
    ) -> List[URMCheckConstraint]:
        rows = self._fetch(
            conn,
            """
            SELECT cc.name AS chk_name, cc.definition AS expr
            FROM sys.check_constraints cc
            WHERE OBJECT_SCHEMA_NAME(cc.parent_object_id) = %s
              AND OBJECT_NAME(cc.parent_object_id) = %s
            """,
            (schema, table_name),
        )
        return [URMCheckConstraint(name=r["chk_name"], expression=r["expr"]) for r in rows]

    def _introspect_uniques_sync(self, conn: Any, schema: str, table_name: str) -> List[List[str]]:
        rows = self._fetch(
            conn,
            """
            SELECT kcu.CONSTRAINT_NAME, kcu.COLUMN_NAME
            FROM information_schema.TABLE_CONSTRAINTS tc
            JOIN information_schema.KEY_COLUMN_USAGE kcu
              ON kcu.CONSTRAINT_NAME = tc.CONSTRAINT_NAME
             AND kcu.TABLE_SCHEMA = tc.TABLE_SCHEMA
            WHERE tc.CONSTRAINT_TYPE = 'UNIQUE'
              AND tc.TABLE_SCHEMA = %s AND tc.TABLE_NAME = %s
            ORDER BY kcu.CONSTRAINT_NAME, kcu.ORDINAL_POSITION
            """,
            (schema, table_name),
        )
        groups: Dict[str, List[str]] = {}
        for row in rows:
            groups.setdefault(row["CONSTRAINT_NAME"], []).append(row["COLUMN_NAME"])
        return list(groups.values())
