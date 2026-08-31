"""MySQL connector — uses aiomysql for introspection."""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from ..core.type_engine import mysql_to_universal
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


class MySQLConnector(BaseConnector):
    ENGINE_TYPE = "MYSQL"

    async def _connect(self):  # type: ignore[return]
        import aiomysql  # noqa: PLC0415

        ssl_map = {"require": True, "verify-ca": True, "verify-full": True}
        ssl = ssl_map.get(self._ssl_mode)

        return await aiomysql.connect(
            host=self._host,
            port=self._port,
            db=self._database,
            user=self._username,
            password=self._password,
            ssl=ssl,
            connect_timeout=self._connect_timeout,
            charset="utf8mb4",
            autocommit=True,
        )

    async def test_connection(self) -> tuple[bool, Optional[float], Optional[str]]:
        t0 = time.monotonic()
        conn = None
        try:
            conn = await self._connect()
            async with conn.cursor() as cur:
                await cur.execute("SELECT 1")
            return True, (time.monotonic() - t0) * 1000, None
        except Exception as exc:
            return False, None, self._sanitise_error(exc)
        finally:
            if conn:
                conn.close()

    async def introspect(self, schema: Optional[str] = None) -> URMSchema:
        conn = await self._connect()
        try:
            db = schema or self._database
            tables = await self._introspect_tables(conn, db)
            return URMSchema(engine_type="MYSQL", source_schema=db, tables=tables)
        finally:
            conn.close()

    async def _fetch(self, conn: Any, sql: str, *args: Any) -> List[Dict[str, Any]]:
        import aiomysql  # noqa: PLC0415

        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(sql, args)
            return await cur.fetchall()

    async def _introspect_tables(self, conn: Any, db: str) -> List[URMTable]:

        rows = await self._fetch(
            conn,
            """
            SELECT TABLE_NAME
            FROM information_schema.TABLES
            WHERE TABLE_SCHEMA = %s AND TABLE_TYPE = 'BASE TABLE'
            ORDER BY TABLE_NAME
            """,
            db,
        )
        tables = []
        for row in rows:
            t = await self._introspect_table(conn, db, row["TABLE_NAME"])
            tables.append(t)
        return tables

    async def _introspect_table(self, conn: Any, db: str, table_name: str) -> URMTable:
        columns, all_warnings = await self._introspect_columns(conn, db, table_name)
        pk, fks, indexes, checks, uniques = await self._introspect_constraints(
            conn, db, table_name
        )
        pk_set = set(pk)
        for col in columns:
            if col.name in pk_set:
                col.is_primary_key = True

        return URMTable(
            name=table_name,
            db_schema=db,
            columns=columns,
            primary_key=pk,
            unique_constraints=uniques,
            indexes=indexes,
            foreign_keys=fks,
            check_constraints=checks,
        )

    async def _introspect_columns(
        self, conn: Any, db: str, table_name: str
    ) -> tuple[List[URMColumn], List[ConversionWarning]]:
        import aiomysql  # noqa: PLC0415

        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                """
                SELECT
                    COLUMN_NAME, DATA_TYPE, COLUMN_TYPE,
                    CHARACTER_MAXIMUM_LENGTH,
                    NUMERIC_PRECISION, NUMERIC_SCALE,
                    IS_NULLABLE, COLUMN_DEFAULT,
                    EXTRA, COLUMN_COMMENT
                FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s
                ORDER BY ORDINAL_POSITION
                """,
                (db, table_name),
            )
            rows = await cur.fetchall()

        columns: List[URMColumn] = []
        all_warnings: List[ConversionWarning] = []

        for row in rows:
            col_type = row["COLUMN_TYPE"].lower()
            data_type = row["DATA_TYPE"].lower()
            is_unsigned = "unsigned" in col_type

            ut, precision, scale, warnings = mysql_to_universal(
                data_type,
                is_unsigned=is_unsigned,
                column=row["COLUMN_NAME"],
            )
            all_warnings.extend(warnings)

            # Detect ENUM / SET and store values in extra
            extra: Dict[str, Any] = {}
            if data_type == "enum":
                vals = col_type[5:-1].split(",")
                extra["mysql_enum_values"] = [v.strip("'") for v in vals]
            elif data_type == "set":
                vals = col_type[4:-1].split(",")
                extra["mysql_set_values"] = [v.strip("'") for v in vals]

            col = URMColumn(
                name=row["COLUMN_NAME"],
                universal_type=ut,
                nullable=row["IS_NULLABLE"] == "YES",
                is_auto_increment="auto_increment" in (row["EXTRA"] or "").lower(),
                length=row["CHARACTER_MAXIMUM_LENGTH"],
                precision=precision or row["NUMERIC_PRECISION"],
                scale=scale or row["NUMERIC_SCALE"],
                extra=extra,
            )
            columns.append(col)

        return columns, all_warnings

    async def _introspect_constraints(
        self, conn: Any, db: str, table_name: str
    ) -> tuple[
        List[str],
        List[URMForeignKey],
        List[URMIndex],
        List[URMCheckConstraint],
        List[List[str]],
    ]:
        import aiomysql  # noqa: PLC0415

        # PKs and unique constraints via key_column_usage
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                """
                SELECT kcu.CONSTRAINT_NAME, kcu.COLUMN_NAME, tc.CONSTRAINT_TYPE,
                       kcu.ORDINAL_POSITION
                FROM information_schema.KEY_COLUMN_USAGE kcu
                JOIN information_schema.TABLE_CONSTRAINTS tc
                  ON tc.CONSTRAINT_NAME = kcu.CONSTRAINT_NAME
                 AND tc.TABLE_SCHEMA = kcu.TABLE_SCHEMA
                 AND tc.TABLE_NAME   = kcu.TABLE_NAME
                WHERE kcu.TABLE_SCHEMA = %s AND kcu.TABLE_NAME = %s
                ORDER BY kcu.CONSTRAINT_NAME, kcu.ORDINAL_POSITION
                """,
                (db, table_name),
            )
            key_rows = await cur.fetchall()

        pk: List[str] = []
        unique_map: Dict[str, List[str]] = {}
        for row in key_rows:
            ct = row["CONSTRAINT_TYPE"]
            col = row["COLUMN_NAME"]
            name = row["CONSTRAINT_NAME"]
            if ct == "PRIMARY KEY":
                pk.append(col)
            elif ct == "UNIQUE":
                unique_map.setdefault(name, []).append(col)

        uniques = list(unique_map.values())

        # Foreign keys
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                """
                SELECT
                    kcu.CONSTRAINT_NAME, kcu.COLUMN_NAME,
                    kcu.REFERENCED_TABLE_NAME, kcu.REFERENCED_COLUMN_NAME,
                    rc.DELETE_RULE, rc.UPDATE_RULE
                FROM information_schema.KEY_COLUMN_USAGE kcu
                JOIN information_schema.REFERENTIAL_CONSTRAINTS rc
                  ON rc.CONSTRAINT_NAME   = kcu.CONSTRAINT_NAME
                 AND rc.CONSTRAINT_SCHEMA = kcu.TABLE_SCHEMA
                WHERE kcu.TABLE_SCHEMA = %s AND kcu.TABLE_NAME = %s
                  AND kcu.REFERENCED_TABLE_NAME IS NOT NULL
                ORDER BY kcu.CONSTRAINT_NAME, kcu.ORDINAL_POSITION
                """,
                (db, table_name),
            )
            fk_rows = await cur.fetchall()

        fk_map: Dict[str, Any] = {}
        for row in fk_rows:
            cn = row["CONSTRAINT_NAME"]
            if cn not in fk_map:
                fk_map[cn] = {
                    "name": cn,
                    "columns": [],
                    "ref_table": row["REFERENCED_TABLE_NAME"],
                    "ref_columns": [],
                    "on_delete": row["DELETE_RULE"],
                    "on_update": row["UPDATE_RULE"],
                }
            fk_map[cn]["columns"].append(row["COLUMN_NAME"])
            fk_map[cn]["ref_columns"].append(row["REFERENCED_COLUMN_NAME"])
        fks = [URMForeignKey(**v) for v in fk_map.values()]

        # Indexes from STATISTICS
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                """
                SELECT INDEX_NAME, COLUMN_NAME, NON_UNIQUE, SEQ_IN_INDEX
                FROM information_schema.STATISTICS
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s
                ORDER BY INDEX_NAME, SEQ_IN_INDEX
                """,
                (db, table_name),
            )
            idx_rows = await cur.fetchall()

        idx_map: Dict[str, Any] = {}
        for row in idx_rows:
            n = row["INDEX_NAME"]
            if n not in idx_map:
                idx_map[n] = {
                    "name": n,
                    "columns": [],
                    "is_unique": not row["NON_UNIQUE"],
                    "is_primary": n == "PRIMARY",
                }
            idx_map[n]["columns"].append(row["COLUMN_NAME"])
        indexes = [URMIndex(**v) for v in idx_map.values()]

        # MySQL 8.0+ has check constraints
        checks: List[URMCheckConstraint] = []
        try:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    """
                    SELECT CONSTRAINT_NAME, CHECK_CLAUSE
                    FROM information_schema.CHECK_CONSTRAINTS
                    WHERE CONSTRAINT_SCHEMA = %s
                      AND CONSTRAINT_NAME IN (
                          SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS
                          WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s
                            AND CONSTRAINT_TYPE = 'CHECK'
                      )
                    """,
                    (db, db, table_name),
                )
                chk_rows = await cur.fetchall()
            checks = [
                URMCheckConstraint(name=r["CONSTRAINT_NAME"], expression=r["CHECK_CLAUSE"])
                for r in chk_rows
            ]
        except Exception:
            pass  # MySQL < 8.0 doesn't have CHECK_CONSTRAINTS table

        return pk, fks, indexes, checks, uniques
