"""Universal Relational Model (URM) — engine-independent schema representation.

All connectors emit and consume URM.  The type engine translates between
dialect-specific types and UniversalType, ensuring that Source → URM → Target
never requires direct dialect-to-dialect knowledge.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Universal type system
# ---------------------------------------------------------------------------


class UniversalType(str, Enum):
    # Signed integers
    INT2 = "INT2"   # SMALLINT
    INT4 = "INT4"   # INTEGER
    INT8 = "INT8"   # BIGINT

    # Unsigned integers (MySQL only natively; upcast on PG / MSSQL)
    UINT2 = "UINT2"
    UINT4 = "UINT4"
    UINT8 = "UINT8"

    # Exact numeric
    DECIMAL = "DECIMAL"   # DECIMAL(p, s)
    MONEY = "MONEY"       # SQL Server MONEY / SMALLMONEY

    # Floating point
    FLOAT4 = "FLOAT4"     # REAL / FLOAT
    FLOAT8 = "FLOAT8"     # DOUBLE PRECISION

    # Fixed-length string
    CHAR = "CHAR"         # CHAR(n) — byte/single-byte charset
    NCHAR = "NCHAR"       # NCHAR(n) — unicode

    # Variable-length string
    VARCHAR = "VARCHAR"   # VARCHAR(n)
    NVARCHAR = "NVARCHAR" # NVARCHAR(n) — unicode

    # Unlimited text
    TEXT = "TEXT"
    NTEXT = "NTEXT"       # unicode TEXT (SQL Server)

    # Binary
    BYTES = "BYTES"       # BYTEA / BLOB / VARBINARY

    # Boolean
    BOOL = "BOOL"

    # Date / time
    DATE = "DATE"
    TIME = "TIME"
    TIMETZ = "TIMETZ"         # TIME WITH TIME ZONE
    TIMESTAMP = "TIMESTAMP"   # without time zone
    TIMESTAMPTZ = "TIMESTAMPTZ"  # with time zone
    INTERVAL = "INTERVAL"

    # UUID
    UUID = "UUID"

    # Structured
    JSON = "JSON"
    JSONB = "JSONB"   # PostgreSQL binary JSON; degrades to JSON elsewhere

    # Sequences / arrays
    ARRAY = "ARRAY"   # PostgreSQL arrays; serialised to JSON elsewhere

    # Markup
    XML = "XML"

    # Fallback
    UNKNOWN = "UNKNOWN"


# ---------------------------------------------------------------------------
# Conversion warnings
# ---------------------------------------------------------------------------


class ConversionWarning(BaseModel):
    """A non-fatal data-loss or behaviour-change notice raised during type mapping."""

    code: str
    message: str
    source_type: str
    target_type: str
    column: Optional[str] = None


# ---------------------------------------------------------------------------
# URM data structures
# ---------------------------------------------------------------------------


class URMDefault(BaseModel):
    """Represents a column default — either a literal value or a SQL expression."""

    is_expression: bool = False
    value: str  # literal string or SQL expression text


class URMColumn(BaseModel):
    name: str
    universal_type: UniversalType
    nullable: bool = True
    is_primary_key: bool = False
    is_auto_increment: bool = False

    # Type parameters
    length: Optional[int] = None      # VARCHAR(n), CHAR(n)
    precision: Optional[int] = None   # DECIMAL(p, s)
    scale: Optional[int] = None

    default: Optional[URMDefault] = None
    comment: Optional[str] = None

    # Extra metadata for types that lose information in translation
    extra: Dict[str, Any] = Field(default_factory=dict)
    # e.g. {"mysql_enum_values": ["a","b"], "array_element_type": "INT4"}


class URMForeignKey(BaseModel):
    name: Optional[str] = None
    columns: List[str]
    ref_table: str
    ref_columns: List[str]
    on_delete: Optional[str] = None   # CASCADE | SET NULL | RESTRICT | NO ACTION
    on_update: Optional[str] = None


class URMIndex(BaseModel):
    name: str
    columns: List[str]
    is_unique: bool = False
    is_primary: bool = False
    method: Optional[str] = None   # BTREE | HASH | GIN | GIST …


class URMCheckConstraint(BaseModel):
    name: Optional[str] = None
    expression: str


class URMTable(BaseModel):
    """Engine-independent representation of a single table."""

    name: str
    db_schema: Optional[str] = None   # database schema / namespace (avoids Pydantic shadow)
    columns: List[URMColumn] = Field(default_factory=list)
    primary_key: List[str] = Field(default_factory=list)
    unique_constraints: List[List[str]] = Field(default_factory=list)
    indexes: List[URMIndex] = Field(default_factory=list)
    foreign_keys: List[URMForeignKey] = Field(default_factory=list)
    check_constraints: List[URMCheckConstraint] = Field(default_factory=list)
    comment: Optional[str] = None
    extra: Dict[str, Any] = Field(default_factory=dict)


class URMSchema(BaseModel):
    """A complete database schema expressed in URM."""

    engine_type: str         # POSTGRES | MYSQL | MSSQL
    source_schema: Optional[str] = None
    tables: List[URMTable] = Field(default_factory=list)
    warnings: List[ConversionWarning] = Field(default_factory=list)
