"""PostgreSQL connector — uses asyncpg for introspection."""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from ..core.type_engine import pg_to_universal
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


class PostgresConnector(BaseConnector):
    ENGINE_TYPE = "POSTGRES"

    # ------------------------------------------------------------------
    # Connection helpers
    # ------------------------------------------------------------------

    def _dsn(self) -> str:
        return (
            f"postgresql://{self._username}:{self._password}"
            f"@{self._host}:{self._port}/{self._database}"
        )

    async def _connect(self):  # type: ignore[return]
        """Return an asyncpg Connection.  Import deferred to avoid hard dep in tests."""
        import asyncpg  # noqa: PLC0415

        ssl_map = {
            "disable": False,
            "allow": "prefer",
            "prefer": "prefer",
            "require": True,
            "verify-ca": True,
            "verify-full": True,
        }
        return await asyncpg.connect(
            host=self._host,
            port=self._port,
            database=self._database,
            user=self._username,
            password=self._password,
            ssl=ssl_map.get(self._ssl_mode, "prefer"),
            command_timeout=self._connect_timeout,
            timeout=self._connect_timeout,
        )

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    async def test_connection(self) -> tuple[bool, Optional[float], Optional[str]]:
        t0 = time.monotonic()
        conn = None
        try:
            conn = await self._connect()
            await conn.fetchval("SELECT 1")
            return True, (time.monotonic() - t0) * 1000, None
        except Exception as exc:
            return False, None, self._sanitise_error(exc)
        finally:
            if conn:
                await conn.close()

    async def introspect(self, schema: Optional[str] = None) -> URMSchema:
        conn = await self._connect()
        try:
            schema_name = schema or "public"
            tables = await self._introspect_tables(conn, schema_name)
            return URMSchema(engine_type="POSTGRES", source_schema=schema_name, tables=tables)
        finally:
            await conn.close()

    # ------------------------------------------------------------------
    # Private introspection helpers
    # ------------------------------------------------------------------

    async def _introspect_tables(self, conn: Any, schema: str) -> List[URMTable]:
        rows = await conn.fetch(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = $1
              AND table_type = 'BASE TABLE'
            ORDER BY table_name
            """,
            schema,
        )
        tables = []
        for row in rows:
            t = await self._introspect_table(conn, schema, row["table_name"])
            tables.append(t)
        return tables

    async def _introspect_table(self, conn: Any, schema: str, table_name: str) -> URMTable:
        columns, all_warnings = await self._introspect_columns(conn, schema, table_name)
        pk = await self._introspect_pk(conn, schema, table_name)
        fks = await self._introspect_fks(conn, schema, table_name)
        indexes = await self._introspect_indexes(conn, schema, table_name)
        checks = await self._introspect_checks(conn, schema, table_name)
        uniques = await self._introspect_uniques(conn, schema, table_name)

        # Mark PK columns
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

    async def _introspect_columns(
        self, conn: Any, schema: str, table_name: str
    ) -> tuple[List[URMColumn], List[ConversionWarning]]:
        rows = await conn.fetch(
            """
            SELECT
                c.column_name,
                c.data_type,
                c.udt_name,
                c.character_maximum_length,
                c.numeric_precision,
                c.numeric_scale,
                c.is_nullable,
                c.column_default,
                c.is_identity,
                pg_get_serial_sequence($1 || '.' || $2, c.column_name) AS serial_seq
            FROM information_schema.columns c
            WHERE c.table_schema = $3
              AND c.table_name  = $2
            ORDER BY c.ordinal_position
            """,
            f"{schema}.{table_name}",
            table_name,
            schema,
        )

        columns: List[URMColumn] = []
        all_warnings: List[ConversionWarning] = []

        for row in rows:
            raw_type = row["udt_name"] or row["data_type"]
            # Handle arrays: udt_name starts with '_'
            if raw_type.startswith("_"):
                raw_type_str = raw_type[1:] + "[]"
            else:
                raw_type_str = row["data_type"].lower()

            ut, precision, scale, warnings = pg_to_universal(
                raw_type_str, column=row["column_name"]
            )
            all_warnings.extend(warnings)

            is_auto = (
                row["is_identity"] == "YES"
                or (row["serial_seq"] is not None)
                or (row["column_default"] and "nextval" in str(row["column_default"]))
            )

            col = URMColumn(
                name=row["column_name"],
                universal_type=ut,
                nullable=row["is_nullable"] == "YES",
                is_auto_increment=is_auto,
                length=row["character_maximum_length"],
                precision=precision or row["numeric_precision"],
                scale=scale or row["numeric_scale"],
            )
            columns.append(col)

        return columns, all_warnings

    async def _introspect_pk(self, conn: Any, schema: str, table_name: str) -> List[str]:
        rows = await conn.fetch(
            """
            SELECT kcu.column_name
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu
              ON kcu.constraint_name = tc.constraint_name
             AND kcu.table_schema = tc.table_schema
            WHERE tc.constraint_type = 'PRIMARY KEY'
              AND tc.table_schema = $1
              AND tc.table_name   = $2
            ORDER BY kcu.ordinal_position
            """,
            schema,
            table_name,
        )
        return [r["column_name"] for r in rows]

    async def _introspect_fks(
        self, conn: Any, schema: str, table_name: str
    ) -> List[URMForeignKey]:
        rows = await conn.fetch(
            """
            SELECT
                tc.constraint_name,
                kcu.column_name,
                ccu.table_name  AS ref_table,
                ccu.column_name AS ref_column,
                rc.delete_rule,
                rc.update_rule
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu
              ON kcu.constraint_name = tc.constraint_name
             AND kcu.table_schema    = tc.table_schema
            JOIN information_schema.constraint_column_usage ccu
              ON ccu.constraint_name = tc.constraint_name
             AND ccu.table_schema    = tc.table_schema
            JOIN information_schema.referential_constraints rc
              ON rc.constraint_name  = tc.constraint_name
             AND rc.constraint_schema = tc.table_schema
            WHERE tc.constraint_type = 'FOREIGN KEY'
              AND tc.table_schema = $1
              AND tc.table_name   = $2
            ORDER BY tc.constraint_name, kcu.ordinal_position
            """,
            schema,
            table_name,
        )
        # Group by constraint_name
        fk_map: Dict[str, Any] = {}
        for row in rows:
            cn = row["constraint_name"]
            if cn not in fk_map:
                fk_map[cn] = {
                    "name": cn,
                    "columns": [],
                    "ref_table": row["ref_table"],
                    "ref_columns": [],
                    "on_delete": row["delete_rule"],
                    "on_update": row["update_rule"],
                }
            fk_map[cn]["columns"].append(row["column_name"])
            fk_map[cn]["ref_columns"].append(row["ref_column"])

        return [URMForeignKey(**v) for v in fk_map.values()]

    async def _introspect_indexes(
        self, conn: Any, schema: str, table_name: str
    ) -> List[URMIndex]:
        rows = await conn.fetch(
            """
            SELECT
                i.relname AS index_name,
                ix.indisunique,
                ix.indisprimary,
                am.amname AS method,
                array_agg(a.attname ORDER BY x.ordinality) AS columns
            FROM pg_index ix
            JOIN pg_class t   ON t.oid = ix.indrelid
            JOIN pg_class i   ON i.oid = ix.indexrelid
            JOIN pg_namespace n ON n.oid = t.relnamespace
            JOIN pg_am am     ON am.oid = i.relam
            CROSS JOIN LATERAL unnest(ix.indkey) WITH ORDINALITY AS x(attnum, ordinality)
            JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = x.attnum
            WHERE n.nspname = $1 AND t.relname = $2
            GROUP BY i.relname, ix.indisunique, ix.indisprimary, am.amname
            ORDER BY i.relname
            """,
            schema,
            table_name,
        )
        return [
            URMIndex(
                name=r["index_name"],
                columns=list(r["columns"]),
                is_unique=r["indisunique"],
                is_primary=r["indisprimary"],
                method=r["method"],
            )
            for r in rows
        ]

    async def _introspect_checks(
        self, conn: Any, schema: str, table_name: str
    ) -> List[URMCheckConstraint]:
        rows = await conn.fetch(
            """
            SELECT cc.constraint_name, cc.check_clause
            FROM information_schema.check_constraints cc
            JOIN information_schema.table_constraints tc
              ON tc.constraint_name = cc.constraint_name
             AND tc.table_schema    = cc.constraint_schema
            WHERE tc.table_schema = $1
              AND tc.table_name   = $2
              AND cc.check_clause NOT LIKE '%IS NOT NULL%'
            """,
            schema,
            table_name,
        )
        return [
            URMCheckConstraint(name=r["constraint_name"], expression=r["check_clause"])
            for r in rows
        ]

    async def _introspect_uniques(
        self, conn: Any, schema: str, table_name: str
    ) -> List[List[str]]:
        rows = await conn.fetch(
            """
            SELECT kcu.constraint_name, kcu.column_name
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu
              ON kcu.constraint_name = tc.constraint_name
             AND kcu.table_schema    = tc.table_schema
            WHERE tc.constraint_type = 'UNIQUE'
              AND tc.table_schema = $1
              AND tc.table_name   = $2
            ORDER BY kcu.constraint_name, kcu.ordinal_position
            """,
            schema,
            table_name,
        )
        # Group
        groups: Dict[str, List[str]] = {}
        for row in rows:
            groups.setdefault(row["constraint_name"], []).append(row["column_name"])
        return list(groups.values())
