"""The matcher's result write: TSV to Garage, a TEXTFILE external
table, CREATE TABLE AS into <name>__new, then the swap. Made-up rows; runs in `make smoke`.

Checks that typed values come back equal: NULL, booleans, integers, doubles, quotes, a backslash,
non-Latin text and JSON; that a second write replaces the table (no leftover rows); that the
__new, __old and external tables are gone afterwards; that a value with a tab is refused; and that a
failed swap (__old left, no table) is recovered."""

import pytest

from ingestion.trino_load import Trino
from matching.run import recover_table, write_table

pytestmark = pytest.mark.integration

SCHEMA = "iceberg.matching_write_probe"
COLUMNS = [("k", "varchar"), ("b", "boolean"), ("i", "integer"), ("d", "double"), ("j", "varchar")]
ROWS = [
    ("a", True, 1, 0.95, '[["x1", 1, "primary", 0.9]]'),
    ('Ordinary Men: The "X"', False, None, None, None),
    ("back\\slash 오징어 Ünï", None, -3, 0.5434, "[]"),
    ("it's", True, 0, 1.0, ""),
]


@pytest.fixture
def t():
    t = Trino()
    t.q(f"create schema if not exists {SCHEMA}")
    yield t
    for name in ("probe", "probe__new", "probe__old"):
        t.q(f"drop table if exists {SCHEMA}.{name}")
    t.q(f"drop schema if exists {SCHEMA}")


def test_round_trip_and_replace(t):
    write_table(t, "probe", COLUMNS, ROWS, schema=SCHEMA)
    got = sorted(tuple(r) for r in t.q(f"select k, b, i, d, j from {SCHEMA}.probe"))
    assert got == sorted(ROWS)
    write_table(t, "probe", COLUMNS, ROWS[:1], schema=SCHEMA)
    assert [tuple(r) for r in t.q(f"select k, b, i, d, j from {SCHEMA}.probe")] == ROWS[:1]
    tables = {r[0] for r in t.q(f"show tables from {SCHEMA}")}
    assert tables == {"probe"}
    leftovers = t.q("show tables from landing.files like 'matching_probe_%'")
    assert leftovers == []


def test_tab_in_value_is_refused(t):
    with pytest.raises(SystemExit, match="cannot be written"):
        write_table(t, "probe", COLUMNS, [("a\tb", True, 1, 1.0, None)], schema=SCHEMA)


def test_a_failed_swap_is_recovered_from_old(t):
    # The state a crash between the two renames leaves: <name>__old and no <name>.
    write_table(t, "probe", COLUMNS, ROWS, schema=SCHEMA)
    t.q(f"alter table {SCHEMA}.probe rename to {SCHEMA}.probe__old")
    recover_table(t, SCHEMA, "probe")
    assert {r[0] for r in t.q(f"show tables from {SCHEMA}")} == {"probe"}
    assert len(t.q(f"select * from {SCHEMA}.probe")) == len(ROWS)
