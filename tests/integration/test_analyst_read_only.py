"""The user `analyst` can read the frozen schema and change nothing, in Trino itself.

Every attempt is a real statement on a disposable schema that falls under the same rules as the
frozen one (`analyst_frozen_test_<number>`), so a hole in the rules cannot damage the frozen data.
Afterwards another user checks that the rows and the snapshots are the same as before.
"""

import json
import time
import urllib.request

import pytest
import trino as trino_client

pytestmark = pytest.mark.integration

NOW = int(time.time())
FROZEN, OTHER = f"analyst_frozen_test_{NOW}", f"analyst_other_test_{NOW}"
T, HIDDEN = f"iceberg.{FROZEN}.t", f"iceberg.{OTHER}.t"


def run(sql: str, user: str = "access-check") -> list:
    with trino_client.dbapi.connect(host="127.0.0.1", port=8080, user=user) as connection:
        cursor = connection.cursor()
        cursor.execute(sql)
        return cursor.fetchall()


def state() -> tuple:
    return (
        run(f"SELECT id, name FROM {T} ORDER BY id"),
        run(f'SELECT snapshot_id FROM iceberg.{FROZEN}."t$snapshots" ORDER BY committed_at'),
        run(f"SHOW TABLES FROM iceberg.{FROZEN}"),
        run(f"SHOW COLUMNS FROM {T}"),
    )


@pytest.fixture(scope="module", autouse=True)
def schemas():
    try:
        for schema in (FROZEN, OTHER):
            run(f"CREATE SCHEMA iceberg.{schema}")
            run(f"CREATE TABLE iceberg.{schema}.t (id integer, name varchar)")
            run(f"INSERT INTO iceberg.{schema}.t VALUES (1, 'a')")
            run(f"INSERT INTO iceberg.{schema}.t VALUES (2, 'b')")
        yield
    finally:
        for schema in (FROZEN, OTHER):
            run(f"DROP SCHEMA IF EXISTS iceberg.{schema} CASCADE")


WRITES = {
    "insert": f"INSERT INTO {T} VALUES (3, 'c')",
    "update": f"UPDATE {T} SET name = 'x' WHERE id = 1",
    "delete": f"DELETE FROM {T} WHERE id = 1",
    "merge": f"MERGE INTO {T} t USING (VALUES 1) s(id) ON t.id = s.id WHEN MATCHED THEN DELETE",
    "truncate": f"TRUNCATE TABLE {T}",
    "add column": f"ALTER TABLE {T} ADD COLUMN extra integer",
    "drop column": f"ALTER TABLE {T} DROP COLUMN name",
    "table properties": f"ALTER TABLE {T} SET PROPERTIES format_version = 2",
    "comment": f"COMMENT ON TABLE {T} IS 'x'",
    "rename table": f"ALTER TABLE {T} RENAME TO iceberg.{FROZEN}.t2",
    "create table": f"CREATE TABLE iceberg.{FROZEN}.n (id integer)",
    "create table as": f"CREATE TABLE iceberg.{FROZEN}.n AS SELECT 1 AS id",
    "create view": f"CREATE VIEW iceberg.{FROZEN}.v AS SELECT 1 AS id",
    "create schema": f"CREATE SCHEMA iceberg.analyst_frozen_test_{NOW}1",
    "rename schema": f"ALTER SCHEMA iceberg.{FROZEN} RENAME TO analyst_frozen_test_{NOW}2",
    "drop table": f"DROP TABLE {T}",
    "drop schema": f"DROP SCHEMA iceberg.{FROZEN} CASCADE",
}
PROCEDURES = {
    "optimize": "optimize",
    "expire snapshots": "expire_snapshots(retention_threshold => '7d')",
    "remove orphan files": "remove_orphan_files(retention_threshold => '7d')",
}
READS = {
    "another schema": f"SELECT * FROM {HIDDEN}",
    "another catalog": "SELECT * FROM tpch.tiny.region",
    "queries of other users": "SELECT * FROM system.runtime.queries",
}


def refusal(sql: str) -> trino_client.exceptions.TrinoQueryError:
    with pytest.raises(trino_client.exceptions.TrinoQueryError) as error:
        run(sql, user="analyst")
    return error.value


def test_analyst_reads_the_frozen_schema():
    assert run(f"SELECT id, name FROM {T} ORDER BY id", user="analyst") == [[1, "a"], [2, "b"]]


@pytest.mark.parametrize("sql", WRITES.values(), ids=WRITES.keys())
def test_analyst_cannot_write(sql: str):
    before = state()
    assert refusal(sql).error_name == "PERMISSION_DENIED"
    assert state() == before


@pytest.mark.parametrize("procedure", PROCEDURES.values(), ids=PROCEDURES.keys())
@pytest.mark.parametrize("table", [T, HIDDEN], ids=["frozen", "other"])
def test_analyst_cannot_run_table_procedures(table: str, procedure: str):
    # Trino 483 has no privilege for these; the row filter in rules.json is what stops them.
    before = state()
    error = refusal(f"ALTER TABLE {table} EXECUTE {procedure}")
    assert "ALTER TABLE EXECUTE is not supported for table with row filter" in error.message
    assert state() == before


def snapshots() -> tuple[int, int]:
    """The first and the last snapshot, by parent: the clock of a WSL machine can jump back."""
    rows = run(f'SELECT snapshot_id, parent_id FROM iceberg.{FROZEN}."t$snapshots"')
    (first,) = [i for i, parent in rows if parent is None]
    (last,) = {i for i, _ in rows} - {parent for _, parent in rows}
    return first, last


def test_analyst_cannot_roll_a_table_back():
    # This procedure checks no table privilege itself, so only the procedure rule stops it.
    before = state()
    call = f"CALL iceberg.system.rollback_to_snapshot('{FROZEN}', 't', {snapshots()[0]})"
    assert refusal(call).error_name == "PERMISSION_DENIED"
    assert state() == before


def test_analyst_cannot_call_table_functions():
    # On a table that the analyst may read, so only the function rule can refuse it.
    first, last = snapshots()
    call = f"iceberg.system.table_changes('{FROZEN}', 't', {first}, {last})"
    assert run(f"SELECT count(*) FROM TABLE({call})") == [[2]]
    assert refusal(f"SELECT * FROM TABLE({call})").error_name == "PERMISSION_DENIED"


def test_analyst_sees_no_other_names():
    seen = {name for (name,) in run("SHOW SCHEMAS FROM iceberg", user="analyst")}
    assert FROZEN in seen
    assert all(name.startswith("analyst_frozen") for name in seen - {"information_schema"})
    assert run("SHOW CATALOGS", user="analyst") == [["iceberg"]]


def test_analyst_sees_no_queries_of_other_users():
    def queries(user: str) -> set[str]:
        request = urllib.request.Request("http://127.0.0.1:8080/v1/query")
        request.add_header("X-Trino-User", user)
        with urllib.request.urlopen(request) as reply:
            return {q["session"]["user"] for q in json.load(reply)}

    run("SELECT 1")
    run(f"SELECT count(*) FROM {T}", user="analyst")
    assert {"access-check", "analyst"} <= queries("access-check")
    assert queries("analyst") == {"analyst"}


@pytest.mark.parametrize("sql", READS.values(), ids=READS.keys())
def test_analyst_reads_nothing_else(sql: str):
    assert refusal(sql).error_name == "PERMISSION_DENIED"


def test_other_users_keep_their_rights():
    table = f"iceberg.{OTHER}.w"
    run(f"CREATE TABLE {table} AS SELECT 1 AS id")
    run(f"INSERT INTO {table} VALUES 2")
    run(f"DELETE FROM {table} WHERE id = 1")
    run(f"ALTER TABLE {table} EXECUTE optimize")
    run(f"CREATE VIEW iceberg.{OTHER}.wv AS SELECT id FROM {table}")
    assert run(f"SELECT id FROM iceberg.{OTHER}.wv", user="another-user") == [[2]]
    assert run("SELECT count(*) FROM tpch.tiny.region") == [[5]]
    assert run("SELECT count(*) > 0 FROM system.runtime.queries") == [[True]]
    run(f"DROP VIEW iceberg.{OTHER}.wv")
    run(f"DROP TABLE {table}")
