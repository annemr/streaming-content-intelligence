"""Staying-power golden test: every staying-power query on the hand-built runs of
golden_staying_power.
The real runs.sql is swapped for a VALUES table of golden_staying_power.RUNS with the same column
types.
Every query's output must equal the hand-derived rows (floats to 1e-9). Needs Trino only (no
tables are read); run by `make check-dbt` (`pytest -m dbt`).
"""

import sys
from pathlib import Path

import pytest
import trino as trino_client
from golden_staying_power import EXPECTED, RUNS, full_row

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from analysis import staying_power  # noqa: E402

pytestmark = [pytest.mark.integration, pytest.mark.dbt]


def _lit(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return "'" + v.replace("'", "''") + "'"
    return repr(v)


def golden_runs_sql() -> str:
    """The golden runs, with the column names and types of the real runs.sql."""
    rows = ",\n".join("(" + ", ".join(_lit(v) for v in full_row(r)) + ")" for r in RUNS)
    return f"""
select
    cast(list as varchar) as list,
    cast(title_key as varchar) as title_key,
    cast(season_key as varchar) as season_key,
    cast(show_title as varchar) as show_title,
    cast(null as varchar) as language_group,
    cast(null as varchar) as content_type,
    cast(week_one_hours as bigint) as week_one_hours,
    cast(peak_hours as bigint) as peak_hours,
    cast(total_hours as bigint) as total_hours,
    cast(weeks_charted as bigint) as weeks_charted,
    cast(half_life_weeks as double) as half_life_weeks,
    cast(half_life_status as varchar) as half_life_status,
    cast(country_reach as bigint) as country_reach,
    cast(week_one_views as bigint) as week_one_views,
    cast(first_week_charted as date) as first_week_charted,
    cast(censored as boolean) as censored,
    cast(merged_work as boolean) as merged_work
from (values
{rows}
) as t (list, title_key, season_key, show_title, week_one_hours, weeks_charted,
    half_life_weeks, half_life_status, censored, merged_work, peak_hours, total_hours,
    country_reach, week_one_views, first_week_charted)
"""


@pytest.fixture(scope="module")
def cursor():
    return trino_client.dbapi.connect(
        host="127.0.0.1", port=8080, user="staying-power-golden", catalog="iceberg"
    ).cursor()


def test_every_query_has_a_golden_case():
    assert sorted(EXPECTED) == sorted(staying_power.QUERIES)


def test_golden_runs_have_the_real_columns(cursor):
    # staying_power.main checks the real runs.sql against the same list before it writes anything.
    golden_cols, _ = staying_power.execute(cursor, golden_runs_sql() + " limit 0")
    assert golden_cols == staying_power.RUNS_COLUMNS


def _same(actual, expected) -> bool:
    if len(actual) != len(expected):
        return False
    for a, e in zip(actual, expected, strict=True):
        if isinstance(e, float) and not isinstance(e, bool):
            if a is None or abs(float(a) - e) > 1e-9:
                return False
        elif a != e:
            return False
    return True


@pytest.mark.parametrize("name", staying_power.QUERIES)
def test_query_matches_hand_derivation(cursor, name):
    cols, rows = staying_power.run_query(cursor, name, golden_runs_sql())
    expected = EXPECTED[name]
    assert len(rows) == len(expected), (cols, rows)
    for got, want in zip(rows, expected, strict=True):
        assert _same(got, want), (cols, got, want)
