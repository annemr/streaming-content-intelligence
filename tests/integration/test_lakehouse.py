"""Integration checks against the running local lakehouse (`make up`, then `make smoke`).

Marked `integration`: deselected from the default run (`make check`), selected by `make smoke`.
They fail, never skip, if the stack is down. Expected values are hand-derived:
three inserted rows (1,a) (2,b) (3,c) in one INSERT statement. Snapshots: Trino 483's
CREATE TABLE commits an empty snapshot (total-records 0; found by inspecting the snapshot
summaries on 2026-11-30, my first guess of one snapshot was wrong), then the INSERT adds a
second one that adds 3 records. So two append snapshots: total-records 0, then 3.
"""

import uuid

import pytest
from helpers import iceberg_metadata, psql, trino

pytestmark = pytest.mark.integration

SCHEMA = "smoke_" + uuid.uuid4().hex[:8]
TABLE = f"iceberg.{SCHEMA}.t"


@pytest.fixture(scope="module", autouse=True)
def table():
    trino(f"CREATE SCHEMA iceberg.{SCHEMA}")
    trino(f"CREATE TABLE {TABLE} (id integer, name varchar)")
    trino(f"INSERT INTO {TABLE} VALUES (1, 'a'), (2, 'b'), (3, 'c')")
    yield
    trino(f"DROP TABLE IF EXISTS {TABLE}")
    trino(f"DROP SCHEMA IF EXISTS iceberg.{SCHEMA}")


def test_three_rows_read_back_in_order():
    assert trino(f"SELECT id, name FROM {TABLE} ORDER BY id") == [
        ["1", "a"],
        ["2", "b"],
        ["3", "c"],
    ]


def test_two_append_snapshots_empty_create_then_three_record_insert():
    rows = trino(
        "SELECT operation, element_at(summary, 'total-records') "
        # Order by the record count, not the commit time: two quick commits could share a timestamp.
        f'FROM iceberg.{SCHEMA}."t$snapshots" '
        "ORDER BY cast(element_at(summary, 'total-records') AS integer)"
    )
    assert rows == [["append", "0"], ["append", "3"]]


def test_postgres_catalog_tables_have_the_iceberg_1_11_0_columns_types_and_keys():
    # Expected values hand-read from Iceberg 1.11.0 JdbcUtil.java (V0 + V1 catalog DDL and
    # CREATE_NAMESPACE_PROPERTIES_TABLE_SQL), checked against the live database, not the init file.
    cols = psql(
        "SELECT table_name || '.' || column_name || ' ' || data_type || "
        "coalesce('(' || character_maximum_length || ')', '') || ' ' || is_nullable "
        "FROM information_schema.columns WHERE table_schema = 'public' "
        "AND table_name IN ('iceberg_tables', 'iceberg_namespace_properties') "
        "ORDER BY table_name, column_name"
    )
    assert cols == [
        "iceberg_namespace_properties.catalog_name character varying(255) NO",
        "iceberg_namespace_properties.namespace character varying(255) NO",
        "iceberg_namespace_properties.property_key character varying(255) NO",
        "iceberg_namespace_properties.property_value character varying(1000) YES",
        "iceberg_tables.catalog_name character varying(255) NO",
        "iceberg_tables.iceberg_type character varying(5) YES",
        "iceberg_tables.metadata_location character varying(1000) YES",
        "iceberg_tables.previous_metadata_location character varying(1000) YES",
        "iceberg_tables.table_name character varying(255) NO",
        "iceberg_tables.table_namespace character varying(255) NO",
    ]
    keys = psql(
        "SELECT tc.table_name || ': ' || "
        "string_agg(k.column_name, ',' ORDER BY k.ordinal_position) "
        "FROM information_schema.table_constraints tc "
        "JOIN information_schema.key_column_usage k USING (constraint_name, table_schema) "
        "WHERE tc.constraint_type = 'PRIMARY KEY' AND tc.table_schema = 'public' "
        "GROUP BY tc.table_name ORDER BY tc.table_name"
    )
    assert keys == [
        "iceberg_namespace_properties: catalog_name,namespace,property_key",
        "iceberg_tables: catalog_name,table_namespace,table_name",
    ]


def test_datajunction_database_exists():
    assert psql("SELECT datname FROM pg_database WHERE datname = 'datajunction'") == [
        "datajunction"
    ]


def test_catalog_row_exists_in_postgres_independently_of_trino():
    rows = psql(
        "SELECT table_namespace || '.' || table_name FROM iceberg_tables "
        f"WHERE table_namespace = '{SCHEMA}'"
    )
    assert rows == [f"{SCHEMA}.t"]


def test_iceberg_metadata_in_garage_says_three_records():
    # Independent path: Postgres gives the metadata file location, curl reads it from Garage.
    meta = iceberg_metadata(SCHEMA, "t")
    current = next(s for s in meta["snapshots"] if s["snapshot-id"] == meta["current-snapshot-id"])
    assert current["summary"]["total-records"] == "3"
    assert current["summary"]["added-records"] == "3"
    assert [s["summary"]["total-records"] for s in meta["snapshots"]] == ["0", "3"]
