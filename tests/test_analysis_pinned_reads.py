"""The published analysis reads only the pinned schema (analysis/pinned.py).

Every staying-power and release-cohort query is composed the way the analysis runs it, and every
relation after FROM or JOIN must be one of the query's own CTEs or a table of analysis_pinned. A
live check of the same rule, through Trino's EXPLAIN (TYPE IO), is in
tests/integration/test_analysis_pinned_io.py.
"""

import re

import pytest

import analysis.release_cohorts as rc
import analysis.staying_power as sp
from analysis.pinned import PINNED

PART = r'(?:"[^"]+"|[A-Za-z_]\w*)'
# A relation after FROM or JOIN: one to three parts, each plain or double-quoted.
RELATION = re.compile(rf"\b(?:from|join)\s+({PART}(?:\s*\.\s*{PART}){{0,2}})", re.IGNORECASE)
# Any qualified name anywhere (so also the second table of a comma join): its first part.
QUALIFIED = re.compile(rf"({PART})\s*\.\s*{PART}", re.IGNORECASE)
CTE = re.compile(r"\b(\w+)\s+as\s*\(", re.IGNORECASE)
# The other catalogs and schemas of this lakehouse (SHOW CATALOGS, SHOW SCHEMAS FROM iceberg on
# 2026-12-31), plus the prefixes of the scratch schemas. A qualified name starting with one of
# them reads outside the pinned schema. "iceberg" is checked on its own: only
# iceberg.analysis_pinned is allowed.
OTHER_NAMES = {
    "landing", "system", "tpch", "information_schema", "analyst_frozen", "analytics",
    "analytics_dev", "dbt_sample", "matching", "raw", "raw_dev",
}  # fmt: skip
OTHER_PREFIXES = ("analysis_pin_", "analyst_frozen_test_", "s116_", "s118_")


def _plain(name: str) -> str:
    return re.sub(r"\s+", "", name).replace('"', "").lower()


def outside_pinned(sql: str) -> list[str]:
    """The relations a query reads that are neither its CTEs nor tables of the pinned schema."""
    sql = sp._strip_comments(sql)
    ctes = {c.lower() for c in CTE.findall(sql)}
    bad = []
    for first in QUALIFIED.findall(sql):
        f = _plain(first)
        if f in OTHER_NAMES or f.startswith(OTHER_PREFIXES):
            bad.append(first)
    for m in re.finditer(r"\biceberg\s*\.\s*(" + PART + ")", sql, re.IGNORECASE):
        if _plain(m.group(1)) != PINNED:
            bad.append(m.group(0))
    for rel in RELATION.findall(sql):
        name = _plain(rel)
        if "." in name:
            parts = name.split(".")
            schema = parts[-2]
            if schema != PINNED or (len(parts) == 3 and parts[0] != "iceberg"):
                bad.append(rel)
        elif name not in ctes:
            bad.append(rel)
    return bad


def composed() -> dict[str, str]:
    runs = sp.read("runs")
    out = {"staying-power/runs": runs}
    for name in sp.QUERIES:
        out[f"staying-power/{name}"] = sp.compose(sp.read(name), runs)
    for name in sp.INDEPENDENT:
        out[f"staying-power/{name}"] = sp.read(name)
    cohort = rc.read("cohort_input")
    out["release-cohorts/cohort_input"] = cohort
    for name in rc.QUERIES:
        out[f"release-cohorts/{name}"] = rc.compose(rc.read(name), runs, cohort)
    return out


QUERIES = composed()


def test_the_pinned_schema_is_analysis_pinned():
    assert PINNED == "analysis_pinned"


@pytest.mark.parametrize("name", list(QUERIES))
def test_query_reads_only_the_pinned_schema(name):
    assert outside_pinned(QUERIES[name]) == [], name


def test_every_query_reads_at_least_one_pinned_table():
    for name, sql in QUERIES.items():
        rels = [r.lower() for r in RELATION.findall(sp._strip_comments(sql))]
        assert any(r.startswith(f"{PINNED}.") for r in rels), name


@pytest.mark.parametrize(
    "sql",
    [
        "select * from analytics.mtr_run_weeks_charted",
        "select * from iceberg.analytics.fct_title_week_global",
        "with a as (select 1) select * from a join raw.netflix_top10_global as r on true",
        "select * from mtr_run_half_life",
        "select * from other_catalog.analysis_pinned.dim_title",
        'select * from "analytics".fct_title_week_global',
        'select * from "analytics"."fct_title_week_global"',
        "select * from analysis_pinned.dim_title as t, analytics.dim_season as s",
        "select * from analysis_pinned.dim_title, iceberg.raw.load_manifest",
        "select * from analysis_pinned.dim_title where x in (select y from matching.title_match)",
        "select * from iceberg . analytics . dim_title",
    ],
)
def test_the_check_flags_a_read_outside_the_pinned_schema(sql):
    assert outside_pinned(sql) != []


def test_the_check_accepts_ctes_and_pinned_tables():
    sql = (
        "with runs as (select * from analysis_pinned.mtr_run_weeks_charted) "
        "select * from runs join iceberg.analysis_pinned.dim_title as t on true"
    )
    assert outside_pinned(sql) == []


def test_the_analysis_connects_to_the_pinned_schema(monkeypatch):
    seen = {}

    class Conn:
        def cursor(self):
            return None

    def fake_connect(**kw):
        seen.update(kw)
        return Conn()

    import trino

    monkeypatch.setattr(trino.dbapi, "connect", fake_connect)
    sp.connect()
    assert seen["schema"] == PINNED
