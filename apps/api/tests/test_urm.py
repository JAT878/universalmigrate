"""Unit tests for URM data structures — no DB required."""

from app.core.urm import (
    UniversalType,
    URMColumn,
    URMForeignKey,
    URMIndex,
    URMSchema,
    URMTable,
)


class TestURMColumn:
    def test_minimal(self):
        col = URMColumn(name="id", universal_type=UniversalType.INT4)
        assert col.nullable is True
        assert col.is_primary_key is False
        assert col.extra == {}

    def test_full(self):
        col = URMColumn(
            name="price",
            universal_type=UniversalType.DECIMAL,
            nullable=False,
            precision=10,
            scale=2,
        )
        assert col.precision == 10
        assert col.scale == 2

    def test_with_extra(self):
        col = URMColumn(
            name="status",
            universal_type=UniversalType.VARCHAR,
            extra={"mysql_enum_values": ["active", "inactive"]},
        )
        assert col.extra["mysql_enum_values"] == ["active", "inactive"]


class TestURMTable:
    def _table(self) -> URMTable:
        return URMTable(
            name="orders",
            db_schema="public",
            columns=[
                URMColumn(
                    name="id", universal_type=UniversalType.INT8,
                    nullable=False, is_primary_key=True,
                ),
                URMColumn(name="customer_id", universal_type=UniversalType.INT8),
                URMColumn(
                    name="amount", universal_type=UniversalType.DECIMAL,
                    precision=12, scale=2,
                ),
            ],
            primary_key=["id"],
            foreign_keys=[
                URMForeignKey(
                    name="fk_orders_customers",
                    columns=["customer_id"],
                    ref_table="customers",
                    ref_columns=["id"],
                    on_delete="CASCADE",
                )
            ],
            indexes=[
                URMIndex(name="pk_orders", columns=["id"], is_unique=True, is_primary=True),
            ],
        )

    def test_table_structure(self):
        t = self._table()
        assert t.name == "orders"
        assert len(t.columns) == 3
        assert t.primary_key == ["id"]

    def test_foreign_key(self):
        t = self._table()
        fk = t.foreign_keys[0]
        assert fk.ref_table == "customers"
        assert fk.on_delete == "CASCADE"

    def test_serialisation_roundtrip(self):
        t = self._table()
        dumped = t.model_dump()
        restored = URMTable(**dumped)
        assert restored.name == t.name
        assert len(restored.columns) == len(t.columns)


class TestURMSchema:
    def test_empty_schema(self):
        s = URMSchema(engine_type="POSTGRES")
        assert s.tables == []
        assert s.warnings == []

    def test_schema_with_tables(self):
        s = URMSchema(
            engine_type="MYSQL",
            source_schema="mydb",
            tables=[URMTable(name="t1"), URMTable(name="t2")],
        )
        assert len(s.tables) == 2
        assert s.source_schema == "mydb"

    def test_all_universal_types_are_valid(self):
        """Every UniversalType can be used in a URMColumn without validation error."""
        for ut in UniversalType:
            col = URMColumn(name="col", universal_type=ut)
            assert col.universal_type == ut
