"""Type Engine — SOURCE TYPE → UNIVERSAL TYPE → DESTINATION TYPE.

Never map engine-to-engine directly.  Always pivot through UniversalType.
Each mapping function returns (UniversalType, List[ConversionWarning]).
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from .urm import ConversionWarning, UniversalType

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_W = ConversionWarning  # shorthand


def _warn(code: str, msg: str, src: str, tgt: str, col: Optional[str] = None) -> _W:
    return _W(code=code, message=msg, source_type=src, target_type=tgt, column=col)


def _extract_params(type_str: str) -> Tuple[str, Optional[int], Optional[int]]:
    """Parse 'VARCHAR(255)' → ('varchar', 255, None); 'DECIMAL(10,2)' → ('decimal', 10, 2)."""
    m = re.match(r"^([A-Za-z_ ]+?)\s*(?:\((\d+)(?:\s*,\s*(\d+))?\))?$", type_str.strip())
    if not m:
        return type_str.lower(), None, None
    base = m.group(1).strip().lower()
    p = int(m.group(2)) if m.group(2) else None
    s = int(m.group(3)) if m.group(3) else None
    return base, p, s


# ---------------------------------------------------------------------------
# PostgreSQL → Universal
# ---------------------------------------------------------------------------

_PG_TO_UNIVERSAL: Dict[str, UniversalType] = {
    # Integer
    "smallint": UniversalType.INT2,
    "int2": UniversalType.INT2,
    "integer": UniversalType.INT4,
    "int": UniversalType.INT4,
    "int4": UniversalType.INT4,
    "bigint": UniversalType.INT8,
    "int8": UniversalType.INT8,
    # Serial (autoincrement) — treated as INT; connector sets is_auto_increment
    "smallserial": UniversalType.INT2,
    "serial": UniversalType.INT4,
    "serial4": UniversalType.INT4,
    "bigserial": UniversalType.INT8,
    "serial8": UniversalType.INT8,
    # Exact numeric
    "numeric": UniversalType.DECIMAL,
    "decimal": UniversalType.DECIMAL,
    "money": UniversalType.MONEY,
    # Float
    "real": UniversalType.FLOAT4,
    "float4": UniversalType.FLOAT4,
    "double precision": UniversalType.FLOAT8,
    "float8": UniversalType.FLOAT8,
    "float": UniversalType.FLOAT8,
    # Text
    "char": UniversalType.CHAR,
    "character": UniversalType.CHAR,
    "varchar": UniversalType.VARCHAR,
    "character varying": UniversalType.VARCHAR,
    "text": UniversalType.TEXT,
    "name": UniversalType.VARCHAR,  # internal PG type, treat as varchar
    # Binary
    "bytea": UniversalType.BYTES,
    # Boolean
    "boolean": UniversalType.BOOL,
    "bool": UniversalType.BOOL,
    # Date / time
    "date": UniversalType.DATE,
    "time": UniversalType.TIME,
    "time without time zone": UniversalType.TIME,
    "timetz": UniversalType.TIMETZ,
    "time with time zone": UniversalType.TIMETZ,
    "timestamp": UniversalType.TIMESTAMP,
    "timestamp without time zone": UniversalType.TIMESTAMP,
    "timestamptz": UniversalType.TIMESTAMPTZ,
    "timestamp with time zone": UniversalType.TIMESTAMPTZ,
    "interval": UniversalType.INTERVAL,
    # UUID
    "uuid": UniversalType.UUID,
    # Structured
    "json": UniversalType.JSON,
    "jsonb": UniversalType.JSONB,
    "xml": UniversalType.XML,
    # Arrays handled separately via _is_pg_array
}


def _is_pg_array(type_str: str) -> bool:
    return type_str.endswith("[]") or type_str.startswith("_")


def pg_to_universal(
    type_str: str, column: Optional[str] = None
) -> Tuple[UniversalType, Optional[int], Optional[int], List[ConversionWarning]]:
    """Map a PostgreSQL type string to UniversalType + (precision, scale, warnings)."""
    warnings: List[ConversionWarning] = []
    raw = type_str.lower().strip()

    if _is_pg_array(raw):
        warnings.append(
            _warn(
                "PG_ARRAY",
                "PostgreSQL ARRAY type will be serialised to JSON on non-PostgreSQL targets.",
                type_str,
                "ARRAY",
                column,
            )
        )
        return UniversalType.ARRAY, None, None, warnings

    base, precision, scale = _extract_params(raw)
    ut = _PG_TO_UNIVERSAL.get(base)
    if ut is None:
        warnings.append(_warn(
            "UNKNOWN_TYPE",
            f"Unrecognised PostgreSQL type '{type_str}'; mapped to TEXT.",
            type_str, "TEXT", column,
        ))
        return UniversalType.UNKNOWN, None, None, warnings

    return ut, precision, scale, warnings


# ---------------------------------------------------------------------------
# MySQL → Universal
# ---------------------------------------------------------------------------

_MYSQL_TO_UNIVERSAL: Dict[str, UniversalType] = {
    "tinyint": UniversalType.INT2,      # special-cased for TINYINT(1) → BOOL below
    "smallint": UniversalType.INT2,
    "mediumint": UniversalType.INT4,
    "int": UniversalType.INT4,
    "integer": UniversalType.INT4,
    "bigint": UniversalType.INT8,
    "decimal": UniversalType.DECIMAL,
    "numeric": UniversalType.DECIMAL,
    "dec": UniversalType.DECIMAL,
    "float": UniversalType.FLOAT4,
    "double": UniversalType.FLOAT8,
    "double precision": UniversalType.FLOAT8,
    "real": UniversalType.FLOAT4,
    "char": UniversalType.CHAR,
    "varchar": UniversalType.VARCHAR,
    "tinytext": UniversalType.VARCHAR,
    "text": UniversalType.TEXT,
    "mediumtext": UniversalType.TEXT,
    "longtext": UniversalType.TEXT,
    "binary": UniversalType.BYTES,
    "varbinary": UniversalType.BYTES,
    "tinyblob": UniversalType.BYTES,
    "blob": UniversalType.BYTES,
    "mediumblob": UniversalType.BYTES,
    "longblob": UniversalType.BYTES,
    "bit": UniversalType.BOOL,          # BIT(1) common; BIT(n>1) gets warning
    "bool": UniversalType.BOOL,
    "boolean": UniversalType.BOOL,
    "date": UniversalType.DATE,
    "time": UniversalType.TIME,
    "datetime": UniversalType.TIMESTAMP,
    "timestamp": UniversalType.TIMESTAMPTZ,  # MySQL TIMESTAMP is TZ-aware
    "year": UniversalType.INT2,
    "json": UniversalType.JSON,
    "enum": UniversalType.VARCHAR,      # enum_values stored in extra
    "set": UniversalType.VARCHAR,
}


def mysql_to_universal(
    type_str: str,
    is_unsigned: bool = False,
    column: Optional[str] = None,
) -> Tuple[UniversalType, Optional[int], Optional[int], List[ConversionWarning]]:
    warnings: List[ConversionWarning] = []
    raw = type_str.lower().strip()
    base, precision, scale = _extract_params(raw)

    # TINYINT(1) is the MySQL canonical boolean
    if base == "tinyint" and precision == 1:
        return UniversalType.BOOL, None, None, warnings

    # Unsigned variants
    if is_unsigned:
        _unsigned_map = {
            "tinyint": UniversalType.UINT2,   # no UINT1; upcast
            "smallint": UniversalType.UINT2,
            "mediumint": UniversalType.UINT4,
            "int": UniversalType.UINT4,
            "integer": UniversalType.UINT4,
            "bigint": UniversalType.UINT8,
        }
        if base in _unsigned_map:
            return _unsigned_map[base], precision, scale, warnings

    # BIT(n) where n > 1
    if base == "bit" and precision and precision > 1:
        warnings.append(_warn(
            "MYSQL_BIT_N",
            f"BIT({precision}) mapped to BYTES; semantics differ on other dialects.",
            type_str, "BYTES", column,
        ))
        return UniversalType.BYTES, None, None, warnings

    ut = _MYSQL_TO_UNIVERSAL.get(base)
    if ut is None:
        warnings.append(_warn(
            "UNKNOWN_TYPE",
            f"Unrecognised MySQL type '{type_str}'; mapped to TEXT.",
            type_str, "TEXT", column,
        ))
        return UniversalType.UNKNOWN, None, None, warnings

    return ut, precision, scale, warnings


# ---------------------------------------------------------------------------
# SQL Server → Universal
# ---------------------------------------------------------------------------

_MSSQL_TO_UNIVERSAL: Dict[str, UniversalType] = {
    "bit": UniversalType.BOOL,
    "tinyint": UniversalType.INT2,
    "smallint": UniversalType.INT2,
    "int": UniversalType.INT4,
    "bigint": UniversalType.INT8,
    "decimal": UniversalType.DECIMAL,
    "numeric": UniversalType.DECIMAL,
    "money": UniversalType.MONEY,
    "smallmoney": UniversalType.MONEY,
    "float": UniversalType.FLOAT8,
    "real": UniversalType.FLOAT4,
    "char": UniversalType.CHAR,
    "varchar": UniversalType.VARCHAR,
    "text": UniversalType.TEXT,
    "nchar": UniversalType.NCHAR,
    "nvarchar": UniversalType.NVARCHAR,
    "ntext": UniversalType.NTEXT,
    "binary": UniversalType.BYTES,
    "varbinary": UniversalType.BYTES,
    "image": UniversalType.BYTES,
    "date": UniversalType.DATE,
    "time": UniversalType.TIME,
    "datetime": UniversalType.TIMESTAMP,
    "datetime2": UniversalType.TIMESTAMP,
    "datetimeoffset": UniversalType.TIMESTAMPTZ,
    "smalldatetime": UniversalType.TIMESTAMP,
    "uniqueidentifier": UniversalType.UUID,
    "xml": UniversalType.XML,
    "sql_variant": UniversalType.UNKNOWN,
    "geography": UniversalType.UNKNOWN,
    "geometry": UniversalType.UNKNOWN,
    "hierarchyid": UniversalType.UNKNOWN,
}


def mssql_to_universal(
    type_str: str, column: Optional[str] = None
) -> Tuple[UniversalType, Optional[int], Optional[int], List[ConversionWarning]]:
    warnings: List[ConversionWarning] = []
    raw = type_str.lower().strip()
    base, precision, scale = _extract_params(raw)

    # VARCHAR(MAX) / NVARCHAR(MAX) / VARBINARY(MAX)
    if "max" in raw:
        if "nvarchar" in raw or "nchar" in raw:
            return UniversalType.NTEXT, None, None, warnings
        if "varbinary" in raw:
            return UniversalType.BYTES, None, None, warnings
        return UniversalType.TEXT, None, None, warnings

    ut = _MSSQL_TO_UNIVERSAL.get(base)
    if ut is None:
        warnings.append(_warn(
            "UNKNOWN_TYPE",
            f"Unrecognised SQL Server type '{type_str}'; mapped to TEXT.",
            type_str, "TEXT", column,
        ))
        return UniversalType.UNKNOWN, None, None, warnings

    if ut == UniversalType.UNKNOWN and base not in ("sql_variant",):
        warnings.append(_warn(
            "UNSUPPORTED_TYPE",
            f"SQL Server type '{type_str}' has no universal equivalent; mapped to UNKNOWN.",
            type_str, "UNKNOWN", column,
        ))

    return ut, precision, scale, warnings


# ---------------------------------------------------------------------------
# Universal → target dialect DDL type string
# ---------------------------------------------------------------------------


def universal_to_pg(
    ut: UniversalType,
    precision: Optional[int] = None,
    scale: Optional[int] = None,
    length: Optional[int] = None,
    column: Optional[str] = None,
) -> Tuple[str, List[ConversionWarning]]:
    warnings: List[ConversionWarning] = []
    p, s, ln = precision, scale, length

    mapping: Dict[UniversalType, str] = {
        UniversalType.INT2: "SMALLINT",
        UniversalType.INT4: "INTEGER",
        UniversalType.INT8: "BIGINT",
        UniversalType.FLOAT4: "REAL",
        UniversalType.FLOAT8: "DOUBLE PRECISION",
        UniversalType.MONEY: "NUMERIC(19,4)",
        UniversalType.BOOL: "BOOLEAN",
        UniversalType.TEXT: "TEXT",
        UniversalType.NTEXT: "TEXT",    # PG is unicode by default
        UniversalType.BYTES: "BYTEA",
        UniversalType.DATE: "DATE",
        UniversalType.TIME: "TIME",
        UniversalType.TIMETZ: "TIME WITH TIME ZONE",
        UniversalType.TIMESTAMP: "TIMESTAMP",
        UniversalType.TIMESTAMPTZ: "TIMESTAMP WITH TIME ZONE",
        UniversalType.INTERVAL: "INTERVAL",
        UniversalType.UUID: "UUID",
        UniversalType.JSON: "JSON",
        UniversalType.JSONB: "JSONB",
        UniversalType.XML: "XML",
        UniversalType.UNKNOWN: "TEXT",
    }

    if ut in (UniversalType.UINT2,):
        warnings.append(_warn(
            "UNSIGNED_UPCAST", "UINT2 has no native PG equivalent; upcasting to INTEGER.",
            ut, "INTEGER", column,
        ))
        return "INTEGER", warnings
    if ut in (UniversalType.UINT4,):
        warnings.append(_warn(
            "UNSIGNED_UPCAST", "UINT4 has no native PG equivalent; upcasting to BIGINT.",
            ut, "BIGINT", column,
        ))
        return "BIGINT", warnings
    if ut == UniversalType.UINT8:
        warnings.append(_warn(
            "UNSIGNED_UPCAST", "UINT8 has no native PG equivalent; using NUMERIC(20).",
            ut, "NUMERIC(20)", column,
        ))
        return "NUMERIC(20)", warnings
    if ut == UniversalType.DECIMAL:
        if p is not None and s is not None:
            return f"NUMERIC({p},{s})", warnings
        if p is not None:
            return f"NUMERIC({p})", warnings
        return "NUMERIC", warnings
    if ut in (UniversalType.CHAR, UniversalType.NCHAR):
        n = ln or 1
        return f"CHAR({n})", warnings
    if ut in (UniversalType.VARCHAR, UniversalType.NVARCHAR):
        n = ln or 255
        return f"VARCHAR({n})", warnings
    if ut == UniversalType.ARRAY:
        warnings.append(_warn(
            "ARRAY_TARGET", "ARRAY type preserved on PostgreSQL target.", ut, "ARRAY", column,
        ))
        return "TEXT[]", warnings  # element type unknown without context; safe default

    result = mapping.get(ut)
    if result is None:
        warnings.append(_warn(
            "UNKNOWN_MAPPING", f"No PG mapping for {ut}; defaulting to TEXT.",
            ut.value, "TEXT", column,
        ))
        return "TEXT", warnings
    return result, warnings


def universal_to_mysql(
    ut: UniversalType,
    precision: Optional[int] = None,
    scale: Optional[int] = None,
    length: Optional[int] = None,
    column: Optional[str] = None,
) -> Tuple[str, List[ConversionWarning]]:
    warnings: List[ConversionWarning] = []
    p, s, ln = precision, scale, length

    if ut == UniversalType.INT2:
        return "SMALLINT", warnings
    if ut == UniversalType.INT4:
        return "INT", warnings
    if ut == UniversalType.INT8:
        return "BIGINT", warnings
    if ut == UniversalType.UINT2:
        return "SMALLINT UNSIGNED", warnings
    if ut == UniversalType.UINT4:
        return "INT UNSIGNED", warnings
    if ut == UniversalType.UINT8:
        return "BIGINT UNSIGNED", warnings
    if ut == UniversalType.DECIMAL:
        if p is not None and s is not None:
            return f"DECIMAL({p},{s})", warnings
        if p is not None:
            return f"DECIMAL({p})", warnings
        return "DECIMAL", warnings
    if ut == UniversalType.MONEY:
        return "DECIMAL(19,4)", warnings
    if ut == UniversalType.FLOAT4:
        return "FLOAT", warnings
    if ut == UniversalType.FLOAT8:
        return "DOUBLE", warnings
    if ut in (UniversalType.CHAR,):
        return f"CHAR({ln or 1})", warnings
    if ut == UniversalType.NCHAR:
        return f"CHAR({ln or 1}) CHARACTER SET utf8mb4", warnings
    if ut == UniversalType.VARCHAR:
        return f"VARCHAR({ln or 255})", warnings
    if ut == UniversalType.NVARCHAR:
        return f"VARCHAR({ln or 255}) CHARACTER SET utf8mb4", warnings
    if ut in (UniversalType.TEXT, UniversalType.UNKNOWN):
        return "LONGTEXT", warnings
    if ut == UniversalType.NTEXT:
        return "LONGTEXT CHARACTER SET utf8mb4", warnings
    if ut == UniversalType.BYTES:
        return "LONGBLOB", warnings
    if ut == UniversalType.BOOL:
        return "TINYINT(1)", warnings
    if ut == UniversalType.DATE:
        return "DATE", warnings
    if ut == UniversalType.TIME:
        return "TIME", warnings
    if ut == UniversalType.TIMETZ:
        warnings.append(_warn(
            "TZ_LOST",
            "TIME WITH TIME ZONE has no MySQL equivalent; TZ info will be lost.",
            ut.value, "TIME", column,
        ))
        return "TIME", warnings
    if ut == UniversalType.TIMESTAMP:
        return "DATETIME", warnings
    if ut == UniversalType.TIMESTAMPTZ:
        warnings.append(_warn(
            "TZ_LOST",
            "TIMESTAMP WITH TIME ZONE → DATETIME; store UTC and handle TZ in application.",
            ut.value, "DATETIME", column,
        ))
        return "DATETIME", warnings
    if ut == UniversalType.INTERVAL:
        warnings.append(_warn(
            "INTERVAL_LOST",
            "INTERVAL has no MySQL equivalent; stored as VARCHAR(50).",
            ut.value, "VARCHAR(50)", column,
        ))
        return "VARCHAR(50)", warnings
    if ut == UniversalType.UUID:
        return "CHAR(36)", warnings
    if ut == UniversalType.JSON:
        return "JSON", warnings
    if ut == UniversalType.JSONB:
        warnings.append(_warn(
            "JSONB_DOWNGRADE",
            "JSONB binary optimisations are not available on MySQL; using JSON.",
            ut.value, "JSON", column,
        ))
        return "JSON", warnings
    if ut == UniversalType.ARRAY:
        warnings.append(_warn(
            "ARRAY_SERIALISED", "PostgreSQL ARRAY serialised to JSON on MySQL.",
            ut.value, "JSON", column,
        ))
        return "JSON", warnings
    if ut == UniversalType.XML:
        warnings.append(_warn(
            "XML_DOWNGRADE", "XML stored as LONGTEXT on MySQL.", ut.value, "LONGTEXT", column,
        ))
        return "LONGTEXT", warnings

    warnings.append(_warn(
        "UNKNOWN_MAPPING",
        f"No MySQL mapping for {ut}; defaulting to LONGTEXT.",
        ut.value, "LONGTEXT", column,
    ))
    return "LONGTEXT", warnings


def universal_to_mssql(
    ut: UniversalType,
    precision: Optional[int] = None,
    scale: Optional[int] = None,
    length: Optional[int] = None,
    column: Optional[str] = None,
) -> Tuple[str, List[ConversionWarning]]:
    warnings: List[ConversionWarning] = []
    p, s, ln = precision, scale, length

    if ut == UniversalType.INT2:
        return "SMALLINT", warnings
    if ut == UniversalType.INT4:
        return "INT", warnings
    if ut == UniversalType.INT8:
        return "BIGINT", warnings
    if ut == UniversalType.UINT2:
        warnings.append(_warn(
            "UNSIGNED_UPCAST", "UINT2 has no MSSQL equivalent; upcasting to INT.",
            ut.value, "INT", column,
        ))
        return "INT", warnings
    if ut == UniversalType.UINT4:
        warnings.append(_warn(
            "UNSIGNED_UPCAST", "UINT4 has no MSSQL equivalent; upcasting to BIGINT.",
            ut.value, "BIGINT", column,
        ))
        return "BIGINT", warnings
    if ut == UniversalType.UINT8:
        warnings.append(_warn(
            "UNSIGNED_UPCAST", "UINT8 has no MSSQL equivalent; using DECIMAL(20,0).",
            ut.value, "DECIMAL(20,0)", column,
        ))
        return "DECIMAL(20,0)", warnings
    if ut == UniversalType.DECIMAL:
        if p is not None and s is not None:
            return f"DECIMAL({p},{s})", warnings
        if p is not None:
            return f"DECIMAL({p})", warnings
        return "DECIMAL", warnings
    if ut == UniversalType.MONEY:
        return "MONEY", warnings
    if ut == UniversalType.FLOAT4:
        return "REAL", warnings
    if ut == UniversalType.FLOAT8:
        return "FLOAT", warnings
    if ut == UniversalType.CHAR:
        return f"CHAR({ln or 1})", warnings
    if ut == UniversalType.NCHAR:
        return f"NCHAR({ln or 1})", warnings
    if ut == UniversalType.VARCHAR:
        return f"VARCHAR({ln or 255})", warnings
    if ut == UniversalType.NVARCHAR:
        return f"NVARCHAR({ln or 255})", warnings
    if ut in (UniversalType.TEXT, UniversalType.UNKNOWN):
        return "VARCHAR(MAX)", warnings
    if ut == UniversalType.NTEXT:
        return "NVARCHAR(MAX)", warnings
    if ut == UniversalType.BYTES:
        return "VARBINARY(MAX)", warnings
    if ut == UniversalType.BOOL:
        return "BIT", warnings
    if ut == UniversalType.DATE:
        return "DATE", warnings
    if ut == UniversalType.TIME:
        return "TIME", warnings
    if ut == UniversalType.TIMETZ:
        return "DATETIMEOFFSET", warnings
    if ut == UniversalType.TIMESTAMP:
        return "DATETIME2", warnings
    if ut == UniversalType.TIMESTAMPTZ:
        return "DATETIMEOFFSET", warnings
    if ut == UniversalType.INTERVAL:
        warnings.append(_warn(
            "INTERVAL_LOST", "INTERVAL has no MSSQL equivalent; stored as VARCHAR(50).",
            ut.value, "VARCHAR(50)", column,
        ))
        return "VARCHAR(50)", warnings
    if ut == UniversalType.UUID:
        return "UNIQUEIDENTIFIER", warnings
    if ut in (UniversalType.JSON, UniversalType.JSONB):
        warnings.append(_warn(
            "JSON_DOWNGRADE",
            "JSON stored as NVARCHAR(MAX) on SQL Server (no native JSON column type).",
            ut.value, "NVARCHAR(MAX)", column,
        ))
        return "NVARCHAR(MAX)", warnings
    if ut == UniversalType.ARRAY:
        warnings.append(_warn(
            "ARRAY_SERIALISED",
            "PostgreSQL ARRAY serialised to NVARCHAR(MAX) as JSON on SQL Server.",
            ut.value, "NVARCHAR(MAX)", column,
        ))
        return "NVARCHAR(MAX)", warnings
    if ut == UniversalType.XML:
        return "XML", warnings

    warnings.append(_warn(
        "UNKNOWN_MAPPING",
        f"No MSSQL mapping for {ut}; defaulting to NVARCHAR(MAX).",
        ut.value, "NVARCHAR(MAX)", column,
    ))
    return "NVARCHAR(MAX)", warnings


# ---------------------------------------------------------------------------
# Convenience dispatch
# ---------------------------------------------------------------------------

_TO_UNIVERSAL = {
    "POSTGRES": pg_to_universal,
    "MYSQL": mysql_to_universal,
    "MSSQL": mssql_to_universal,
}

_FROM_UNIVERSAL = {
    "POSTGRES": universal_to_pg,
    "MYSQL": universal_to_mysql,
    "MSSQL": universal_to_mssql,
}


def to_universal(
    engine: str,
    type_str: str,
    *,
    is_unsigned: bool = False,
    column: Optional[str] = None,
) -> Tuple[UniversalType, Optional[int], Optional[int], List[ConversionWarning]]:
    """Convert an engine-specific type string to UniversalType."""
    fn = _TO_UNIVERSAL.get(engine.upper())
    if fn is None:
        raise ValueError(f"Unknown engine: {engine!r}")
    if engine.upper() == "MYSQL":
        return fn(type_str, is_unsigned=is_unsigned, column=column)  # type: ignore[call-arg]
    return fn(type_str, column=column)  # type: ignore[call-arg]


def from_universal(
    engine: str,
    ut: UniversalType,
    *,
    precision: Optional[int] = None,
    scale: Optional[int] = None,
    length: Optional[int] = None,
    column: Optional[str] = None,
) -> Tuple[str, List[ConversionWarning]]:
    """Convert a UniversalType to a target-engine DDL type string."""
    fn = _FROM_UNIVERSAL.get(engine.upper())
    if fn is None:
        raise ValueError(f"Unknown engine: {engine!r}")
    return fn(ut, precision=precision, scale=scale, length=length, column=column)
