"""Universal Schema Model (architecture.md §11, §13).

Connector-independent, JSON-serialisable description of a discovered schema.
It is metadata only: it never contains customer row data, so it is safe to
persist in the control plane.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from .types import TypeSpec


class TableRef(BaseModel):
    """Fully-qualified table reference. ``schema_name`` is None for engines without schemas."""

    model_config = ConfigDict(frozen=True)

    schema_name: str | None = None
    name: str

    def key(self) -> str:
        return f"{self.schema_name}.{self.name}" if self.schema_name else self.name

    def __str__(self) -> str:  # pragma: no cover - convenience
        return self.key()


class DefaultKind(StrEnum):
    LITERAL = "literal"  # constant value, portable after dialect rendering
    FUNCTION = "function"  # e.g. now(), getdate(), newid(), gen_random_uuid()
    SEQUENCE = "sequence"  # nextval(...) / NEXT VALUE FOR ...
    EXPRESSION = "expression"  # anything else; not auto-portable


class DefaultValue(BaseModel):
    kind: DefaultKind
    expression: str  # raw native expression as reported by the source
    # Portable meaning when known, e.g. "current_timestamp", "uuid_v4",
    # "current_date", "literal". Used by dialects to render equivalents.
    semantic: str | None = None
    literal: str | int | float | bool | None = None


class IdentitySpec(BaseModel):
    seed: int = 1
    increment: int = 1
    always: bool = False  # Postgres GENERATED ALWAYS vs BY DEFAULT


class ComputedSpec(BaseModel):
    expression: str
    persisted: bool = False
    dialect: str  # expressions are dialect-specific and are never auto-translated


class Column(BaseModel):
    name: str
    ordinal: int
    type: TypeSpec
    nullable: bool = True
    default: DefaultValue | None = None
    identity: IdentitySpec | None = None
    computed: ComputedSpec | None = None
    comment: str | None = None
    # Value constraints inferred from CHECK constraints or enums.
    accepted_values: list[str] | None = None
    min_value: float | None = None
    max_value: float | None = None


class PrimaryKey(BaseModel):
    name: str | None = None
    columns: list[str]


class FKAction(StrEnum):
    NO_ACTION = "NO ACTION"
    CASCADE = "CASCADE"
    SET_NULL = "SET NULL"
    SET_DEFAULT = "SET DEFAULT"
    RESTRICT = "RESTRICT"


class ForeignKey(BaseModel):
    name: str | None = None
    columns: list[str]
    referenced_table: TableRef
    referenced_columns: list[str]
    on_delete: FKAction = FKAction.NO_ACTION
    on_update: FKAction = FKAction.NO_ACTION
    enabled: bool = True  # SQL Server can have disabled / NOCHECK constraints


class UniqueConstraint(BaseModel):
    name: str | None = None
    columns: list[str]


class CheckConstraint(BaseModel):
    name: str | None = None
    expression: str
    dialect: str  # never auto-translated; surfaced as a plan warning


class IndexColumn(BaseModel):
    name: str
    descending: bool = False


class Index(BaseModel):
    name: str
    columns: list[IndexColumn]
    unique: bool = False
    include: list[str] = Field(default_factory=list)  # covering columns
    where: str | None = None  # filtered / partial index predicate (dialect-specific)
    method: str | None = None  # btree, hash, gin, clustered, nonclustered, columnstore...
    clustered: bool = False


class TableKind(StrEnum):
    TABLE = "table"
    VIEW = "view"


class Table(BaseModel):
    ref: TableRef
    kind: TableKind = TableKind.TABLE
    columns: list[Column]
    primary_key: PrimaryKey | None = None
    foreign_keys: list[ForeignKey] = Field(default_factory=list)
    unique_constraints: list[UniqueConstraint] = Field(default_factory=list)
    check_constraints: list[CheckConstraint] = Field(default_factory=list)
    indexes: list[Index] = Field(default_factory=list)
    row_estimate: int | None = None
    size_bytes: int | None = None
    comment: str | None = None
    # Dialect-specific features that cannot be migrated automatically
    # (temporal tables, triggers, partitioning, memory-optimised ...). Surfaced as warnings.
    unsupported_features: list[str] = Field(default_factory=list)

    def column(self, name: str) -> Column:
        for c in self.columns:
            if c.name == name:
                return c
        raise KeyError(f"{self.ref.key()} has no column {name!r}")


class SchemaSnapshot(BaseModel):
    """Result of schema discovery against one connection."""

    dialect: str  # connector type, e.g. "postgres", "sqlserver"
    server_version: str | None = None
    database: str | None = None
    default_schema: str | None = None
    collation: str | None = None  # database default collation (case sensitivity matters!)
    tables: list[Table] = Field(default_factory=list)
    # Objects discovered but not migrated by the engine: views, procedures,
    # functions, triggers, sequences, synonyms. Reported in the plan.
    other_objects: dict[str, list[str]] = Field(default_factory=dict)
    discovered_at: str | None = None  # ISO-8601

    def table(self, ref: TableRef | str) -> Table:
        key = ref.key() if isinstance(ref, TableRef) else ref
        for t in self.tables:
            if t.ref.key() == key or (isinstance(ref, str) and t.ref.name == ref):
                return t
        raise KeyError(f"table {key!r} not in snapshot")
