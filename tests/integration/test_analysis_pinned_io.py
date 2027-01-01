"""Live check: Trino's own plan says each published analysis query reads only analysis_pinned.

EXPLAIN (TYPE IO, FORMAT JSON) lists every table a query reads (inputTableColumnInfos, Trino 483).
Every staying-power and release-cohort query, composed as the analysis runs it, must list only
tables of iceberg.analysis_pinned. Needs the stack up and the pinned schema built
(`python -m analysis.pinned create`); a missing schema fails, it does not skip.
The static counterpart, which runs in `make check`, is tests/test_analysis_pinned_reads.py.
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from test_analysis_pinned_reads import QUERIES  # noqa: E402

import analysis.staying_power as sp  # noqa: E402
from analysis.pinned import PINNED  # noqa: E402

pytestmark = [pytest.mark.integration, pytest.mark.pinned]


def tables_read(cur, sql: str) -> set[tuple[str, str]]:
    cur.execute(f"explain (type io, format json) {sql}")
    ((plan,),) = cur.fetchall()
    infos = json.loads(plan)["inputTableColumnInfos"]
    return {(i["table"]["catalog"], i["table"]["schemaTable"]["schema"]) for i in infos}


@pytest.fixture(scope="module")
def cur():
    return sp.connect()


# q02 lists the runs with merged_work true. Since the works split, merged_work is the constant
# false, so Trino prunes the whole plan and the query reads no table at all.
READS_NO_TABLE = {"staying-power/q02_merged_runs"}


@pytest.mark.parametrize("name", list(QUERIES))
def test_query_reads_only_the_pinned_schema(cur, name):
    read = tables_read(cur, QUERIES[name])
    if name in READS_NO_TABLE:
        assert read == set(), f"{name} reads {sorted(read)}"
    else:
        assert read == {("iceberg", PINNED)}, f"{name} reads {sorted(read)}"


def test_the_plan_check_sees_a_read_outside_the_pinned_schema(cur):
    sql = f"select count(*) from {PINNED}.dim_title join iceberg.raw.load_manifest on true"
    assert tables_read(cur, sql) == {("iceberg", PINNED), ("iceberg", "raw")}
