"""Unit tests for the Universal Type Engine — no DB required."""
import pytest

from app.core.type_engine import (
    from_universal,
    mssql_to_universal,
    mysql_to_universal,
    pg_to_universal,
    to_universal,
)
from app.core.urm import UniversalType as UT

# ---------------------------------------------------------------------------
# PostgreSQL → Universal
# ---------------------------------------------------------------------------


class TestPgToUniversal:
    def test_integer_types(self):
        assert pg_to_universal("smallint")[0] == UT.INT2
        assert pg_to_universal("integer")[0] == UT.INT4
        assert pg_to_universal("bigint")[0] == UT.INT8
        assert pg_to_universal("int4")[0] == UT.INT4

    def test_serial_types(self):
        assert pg_to_universal("serial")[0] == UT.INT4
        assert pg_to_universal("bigserial")[0] == UT.INT8

    def test_float_types(self):
        assert pg_to_universal("real")[0] == UT.FLOAT4
        assert pg_to_universal("double precision")[0] == UT.FLOAT8

    def test_decimal(self):
        ut, p, s, _ = pg_to_universal("numeric(10,2)")
        assert ut == UT.DECIMAL
        assert p == 10
        assert s == 2

    def test_text_types(self):
        assert pg_to_universal("text")[0] == UT.TEXT
        assert pg_to_universal("varchar(255)")[0] == UT.VARCHAR
        assert pg_to_universal("character varying(100)")[0] == UT.VARCHAR
        assert pg_to_universal("char(10)")[0] == UT.CHAR

    def test_bool(self):
        assert pg_to_universal("boolean")[0] == UT.BOOL
        assert pg_to_universal("bool")[0] == UT.BOOL

    def test_date_time(self):
        assert pg_to_universal("date")[0] == UT.DATE
        assert pg_to_universal("timestamp")[0] == UT.TIMESTAMP
        assert pg_to_universal("timestamp with time zone")[0] == UT.TIMESTAMPTZ
        assert pg_to_universal("timestamptz")[0] == UT.TIMESTAMPTZ
        assert pg_to_universal("interval")[0] == UT.INTERVAL

    def test_uuid(self):
        assert pg_to_universal("uuid")[0] == UT.UUID

    def test_json_types(self):
        assert pg_to_universal("json")[0] == UT.JSON
        assert pg_to_universal("jsonb")[0] == UT.JSONB

    def test_array_produces_warning(self):
        ut, _, _, warnings = pg_to_universal("text[]")
        assert ut == UT.ARRAY
        assert any("ARRAY" in w.code for w in warnings)

    def test_unknown_type_fallback(self):
        ut, _, _, warnings = pg_to_universal("tsquery")
        assert ut == UT.UNKNOWN
        assert len(warnings) == 1

    def test_bytes(self):
        assert pg_to_universal("bytea")[0] == UT.BYTES


# ---------------------------------------------------------------------------
# MySQL → Universal
# ---------------------------------------------------------------------------


class TestMysqlToUniversal:
    def test_tinyint1_is_bool(self):
        ut, _, _, warnings = mysql_to_universal("tinyint", False, "col")
        # Without precision=1, it's INT2
        assert ut == UT.INT2

    def test_tinyint_with_precision_1_is_bool(self):
        # The parser sees tinyint(1)
        ut, _, _, _ = mysql_to_universal("tinyint(1)")
        assert ut == UT.BOOL

    def test_unsigned_int(self):
        assert mysql_to_universal("int", True)[0] == UT.UINT4
        assert mysql_to_universal("bigint", True)[0] == UT.UINT8
        assert mysql_to_universal("smallint", True)[0] == UT.UINT2

    def test_datetime(self):
        assert mysql_to_universal("datetime")[0] == UT.TIMESTAMP
        # MySQL TIMESTAMP is tz-aware in behaviour
        assert mysql_to_universal("timestamp")[0] == UT.TIMESTAMPTZ

    def test_text_types(self):
        assert mysql_to_universal("tinytext")[0] == UT.VARCHAR
        assert mysql_to_universal("text")[0] == UT.TEXT
        assert mysql_to_universal("longtext")[0] == UT.TEXT

    def test_json(self):
        assert mysql_to_universal("json")[0] == UT.JSON

    def test_enum_mapped_to_varchar(self):
        ut, _, _, _ = mysql_to_universal("enum")
        assert ut == UT.VARCHAR

    def test_bit_n_produces_warning(self):
        ut, _, _, warnings = mysql_to_universal("bit(8)")
        assert ut == UT.BYTES
        assert any("BIT" in w.code for w in warnings)


# ---------------------------------------------------------------------------
# SQL Server → Universal
# ---------------------------------------------------------------------------


class TestMssqlToUniversal:
    def test_integer_types(self):
        assert mssql_to_universal("int")[0] == UT.INT4
        assert mssql_to_universal("bigint")[0] == UT.INT8
        assert mssql_to_universal("smallint")[0] == UT.INT2
        assert mssql_to_universal("tinyint")[0] == UT.INT2

    def test_bit_is_bool(self):
        assert mssql_to_universal("bit")[0] == UT.BOOL

    def test_money(self):
        assert mssql_to_universal("money")[0] == UT.MONEY
        assert mssql_to_universal("smallmoney")[0] == UT.MONEY

    def test_nvarchar_max(self):
        ut, _, _, _ = mssql_to_universal("nvarchar(MAX)")
        assert ut == UT.NTEXT

    def test_uniqueidentifier(self):
        assert mssql_to_universal("uniqueidentifier")[0] == UT.UUID

    def test_datetimeoffset(self):
        assert mssql_to_universal("datetimeoffset")[0] == UT.TIMESTAMPTZ

    def test_datetime2(self):
        assert mssql_to_universal("datetime2")[0] == UT.TIMESTAMP


# ---------------------------------------------------------------------------
# Universal → target (round-trip checks)
# ---------------------------------------------------------------------------


class TestFromUniversal:
    def _pg(self, ut: UT, **kw) -> str:
        return from_universal("POSTGRES", ut, **kw)[0]

    def _mysql(self, ut: UT, **kw) -> str:
        return from_universal("MYSQL", ut, **kw)[0]

    def _mssql(self, ut: UT, **kw) -> str:
        return from_universal("MSSQL", ut, **kw)[0]

    def test_pg_int_types(self):
        assert self._pg(UT.INT2) == "SMALLINT"
        assert self._pg(UT.INT4) == "INTEGER"
        assert self._pg(UT.INT8) == "BIGINT"

    def test_pg_unsigned_upcasts_with_warning(self):
        ddl, warnings = from_universal("POSTGRES", UT.UINT4)
        assert "BIGINT" in ddl
        assert len(warnings) == 1

    def test_pg_decimal_precision(self):
        assert self._pg(UT.DECIMAL, precision=10, scale=2) == "NUMERIC(10,2)"

    def test_pg_varchar_length(self):
        assert self._pg(UT.VARCHAR, length=100) == "VARCHAR(100)"

    def test_pg_bool(self):
        assert self._pg(UT.BOOL) == "BOOLEAN"

    def test_pg_timestamptz(self):
        assert self._pg(UT.TIMESTAMPTZ) == "TIMESTAMP WITH TIME ZONE"

    def test_pg_jsonb(self):
        assert self._pg(UT.JSONB) == "JSONB"

    def test_mysql_bool(self):
        assert self._mysql(UT.BOOL) == "TINYINT(1)"

    def test_mysql_timestamptz_warns(self):
        ddl, warnings = from_universal("MYSQL", UT.TIMESTAMPTZ)
        assert "DATETIME" in ddl
        assert any("TZ" in w.code for w in warnings)

    def test_mysql_interval_warns(self):
        ddl, warnings = from_universal("MYSQL", UT.INTERVAL)
        assert "VARCHAR" in ddl
        assert len(warnings) == 1

    def test_mysql_jsonb_downgrades(self):
        ddl, warnings = from_universal("MYSQL", UT.JSONB)
        assert ddl == "JSON"
        assert len(warnings) == 1

    def test_mssql_bool(self):
        assert self._mssql(UT.BOOL) == "BIT"

    def test_mssql_uuid(self):
        assert self._mssql(UT.UUID) == "UNIQUEIDENTIFIER"

    def test_mssql_json_warns(self):
        ddl, warnings = from_universal("MSSQL", UT.JSON)
        assert "NVARCHAR" in ddl
        assert len(warnings) == 1

    def test_mssql_timestamptz(self):
        assert self._mssql(UT.TIMESTAMPTZ) == "DATETIMEOFFSET"


# ---------------------------------------------------------------------------
# Dispatch wrapper
# ---------------------------------------------------------------------------


class TestDispatch:
    def test_to_universal_postgres(self):
        ut, *_ = to_universal("POSTGRES", "uuid")
        assert ut == UT.UUID

    def test_to_universal_mysql_unsigned(self):
        ut, *_ = to_universal("MYSQL", "int", is_unsigned=True)
        assert ut == UT.UINT4

    def test_to_universal_mssql(self):
        ut, *_ = to_universal("MSSQL", "bit")
        assert ut == UT.BOOL

    def test_unknown_engine_raises(self):
        with pytest.raises(ValueError, match="Unknown engine"):
            to_universal("ORACLE", "number")
