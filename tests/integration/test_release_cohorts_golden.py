"""Release-cohort golden test: every D query on the hand-built runs and cohort inputs of
golden_release_cohorts.

runs.sql and cohort_input.sql are swapped for VALUES tables with the real column types. Every
query's output must equal the hand-derived rows (floats to 1e-9). Needs Trino only (no tables are
read); run by `make check-dbt` (`pytest -m dbt`).
"""

import math
import sys
from pathlib import Path

import pytest
import trino as trino_client
from golden_release_cohorts import COHORT_INPUT, EXPECTED, RUNS

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from analysis import release_cohorts, staying_power  # noqa: E402

pytestmark = [pytest.mark.integration, pytest.mark.dbt]


def _lit(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return "'" + v.replace("'", "''") + "'"
    return repr(v)


def _values(rows) -> str:
    return ",\n".join("(" + ", ".join(_lit(v) for v in r) + ")" for r in rows)


def golden_runs_sql() -> str:
    """The golden runs, with every column of the real runs.sql (unused ones null)."""
    cols = {
        "list": "varchar", "title_key": "varchar", "season_key": "varchar",
        "show_title": "varchar", "language_group": "varchar", "content_type": "varchar",
        "week_one_hours": "bigint", "peak_hours": "bigint", "total_hours": "bigint",
        "weeks_charted": "bigint", "half_life_weeks": "double", "half_life_status": "varchar",
        "country_reach": "bigint", "week_one_views": "bigint",
        "first_week_charted": "date", "censored": "boolean", "merged_work": "boolean",
    }  # fmt: skip
    assert list(cols) == staying_power.RUNS_COLUMNS
    given = ("list", "title_key", "season_key", "show_title", "week_one_hours", "weeks_charted",
             "censored", "merged_work", "first_week_charted")  # fmt: skip
    select = ",\n    ".join(
        f"cast({c if c in given else 'null'} as {t}) as {c}" for c, t in cols.items()
    )
    return f"select\n    {select}\nfrom (values\n{_values(RUNS)}\n) as t ({', '.join(given)})"


def golden_cohort_input_sql() -> str:
    return f"""
select
    cast(title_key as varchar) as title_key,
    cast(season_key as varchar) as season_key,
    cast(first_charted_year as integer) as first_charted_year,
    cast(match_status as varchar) as match_status,
    cast(imdb_start_year as integer) as imdb_start_year,
    cast(season_title as varchar) as season_title
from (values
{_values(COHORT_INPUT)}
) as t (title_key, season_key, first_charted_year, match_status, imdb_start_year, season_title)
"""


def _same(a, b) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        if a is None or b is None:
            return a is None and b is None
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
    return a == b


def test_every_query_has_golden_rows():
    assert set(EXPECTED) == set(release_cohorts.QUERIES)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_query_matches_the_golden_rows(name):
    conn = trino_client.dbapi.connect(host="127.0.0.1", port=8080, user="golden", catalog="iceberg")
    cur = conn.cursor()
    sql = release_cohorts.compose(
        release_cohorts.read(name), golden_runs_sql(), golden_cohort_input_sql()
    )
    cur.execute(sql)
    actual = [tuple(r) for r in cur.fetchall()]
    expected = EXPECTED[name]
    assert len(actual) == len(expected), (name, actual)
    for got, want in zip(actual, expected, strict=True):
        assert len(got) == len(want), (name, got, want)
        assert all(_same(g, w) for g, w in zip(got, want, strict=True)), (name, got, want)
