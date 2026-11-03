"""Universal Type System (architecture.md §12).

Every connector translates its native types *to* a :class:`TypeSpec` on
discovery and *from* a :class:`TypeSpec` when rendering destination DDL.
Connectors never map directly to each other.

A TypeSpec carries the constraint information needed to decide whether a
conversion is lossless (length, precision, scale, timezone awareness,
unicode, fixed-width ...). Loss analysis lives in
:mod:`universalmigrate.schema.compat`.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class UniversalType(StrEnum):
    STRING = "string"  # bounded character data (max_length set) or unbounded when max_length is None
    TEXT = "text"  # large/unbounded character data (CLOB, nvarchar(max), text)
    SMALLINT = "smallint"  # 16-bit signed
    INTEGER = "integer"  # 32-bit signed
    BIGINT = "bigint"  # 64-bit signed
    TINYINT = "tinyint"  # 8-bit (unsigned 0..255 in SQL Server)
    DECIMAL = "decimal"  # exact numeric (precision/scale)
    FLOAT = "float"  # approximate numeric; precision = bits of mantissa (24 => real, 53 => double)
    BOOLEAN = "boolean"
    DATE = "date"
    TIME = "time"  # time of day; precision = fractional-second digits
    DATETIME = "datetime"  # timestamp WITHOUT time zone; precision = fractional-second digits
    TIMESTAMP_TZ = "timestamp_tz"  # timestamp WITH time zone / offset
    INTERVAL = "interval"
    UUID = "uuid"
    BINARY = "binary"  # byte strings; max_length None => unbounded
    JSON = "json"
    XML = "xml"
    ARRAY = "array"
    OBJECT = "object"
    ENUM = "enum"
    GEOGRAPHY = "geography"
    GEOMETRY = "geometry"
    MONEY = "money"  # currency type; usually maps to decimal(19,4)
    ROWVERSION = "rowversion"  # opaque, DB-generated version stamp (SQL Server rowversion/timestamp)
    UNKNOWN = "unknown"


class TypeSpec(BaseModel):
    """A connector-independent description of a column's data type."""

    model_config = ConfigDict(frozen=True)

    type: UniversalType
    # Character / binary length. None = unbounded (e.g. nvarchar(max), text, bytea).
    max_length: int | None = None
    fixed_length: bool = False  # CHAR(n)/NCHAR(n)/BINARY(n)
    unicode: bool = True  # False for SQL Server varchar/char (code-page bound)
    precision: int | None = None
    scale: int | None = None
    # For TIME/DATETIME/TIMESTAMP_TZ: fractional second digits (0-7)
    # stored in `precision`.
    unsigned: bool = False
    element_type: TypeSpec | None = None  # ARRAY element
    enum_values: list[str] | None = None
    collation: str | None = None
    # The exact source/native declaration, e.g. "nvarchar(500)", "numeric(18,4)".
    native_type: str | None = None
    # Free-form dialect hints that do not affect universal semantics
    # (e.g. {"sqlserver.alias_type": "dbo.Phone"}).
    hints: dict[str, str] = Field(default_factory=dict)

    def describe(self) -> str:
        t = self.type.value
        if self.type in (UniversalType.STRING, UniversalType.BINARY):
            return f"{t}({self.max_length if self.max_length is not None else 'max'})"
        if self.type == UniversalType.DECIMAL:
            return f"{t}({self.precision},{self.scale})"
        if self.type in (UniversalType.TIME, UniversalType.DATETIME, UniversalType.TIMESTAMP_TZ) and (
            self.precision is not None
        ):
            return f"{t}({self.precision})"
        return t


# Integer ranges used by compatibility analysis.
INTEGER_RANGES: dict[UniversalType, tuple[int, int]] = {
    UniversalType.TINYINT: (0, 255),
    UniversalType.SMALLINT: (-(2**15), 2**15 - 1),
    UniversalType.INTEGER: (-(2**31), 2**31 - 1),
    UniversalType.BIGINT: (-(2**63), 2**63 - 1),
}
