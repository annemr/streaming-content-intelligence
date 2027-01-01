"""The metric golden inputs are well formed (tests/integration/golden_metrics.py).

The golden rows are hand-derived; these checks only guard the made-up inputs, so that a golden case
cannot rest on an input the real fact tables could never hold (fact grains: one row per
(week, list, rank) and one row per (week, title, season)),
and that Netflix's rank follows hours (views from the week ending 2023-06-18).
"""

import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "integration"))
import golden_metrics  # noqa: E402

GLOBAL_CASES = [
    (name, case["given"]["fct_title_week_global"])
    for name, case in golden_metrics.CASES.items()
    if "fct_title_week_global" in case["given"]
]
RANKED_BY_VIEWS_FROM = "2023-06-18"


def _duplicates(rows, cols):
    counts = Counter(tuple(r[c] for c in cols) for r in rows)
    return [k for k, n in counts.items() if n > 1]


def _rank_order_breaks(rows, by_views_from=RANKED_BY_VIEWS_FROM):
    groups = {}
    for r in rows:
        groups.setdefault((r["week_end"], r["category"]), []).append(r)
    breaks = []
    for key, rs in groups.items():
        # Netflix ranked by hours up to the week ending 2023-06-11 and by views from 2023-06-18.
        # In a views week the published views must be in rank order (a row with no views is the
        # missing-value case); a list-week with no views at all is checked on hours.
        ranked = sorted(rs, key=lambda r: r["weekly_rank"])
        views = [r["weekly_views"] for r in ranked if r["weekly_views"] is not None]
        if by_views_from is not None and key[0] >= by_views_from and views:
            values = views
        else:
            values = [r["weekly_hours_viewed"] for r in ranked]
        if values != sorted(values, reverse=True):
            breaks.append(key)
    return breaks


@pytest.mark.parametrize(("name", "rows"), GLOBAL_CASES, ids=[n for n, _ in GLOBAL_CASES])
def test_global_inputs_respect_the_fact_grains_and_rank_order(name, rows):
    assert _duplicates(rows, ["week_end", "category", "weekly_rank"]) == []
    assert _duplicates(rows, ["week_end", "title_key", "season_key"]) == []
    assert _rank_order_breaks(rows) == []


def test_the_checks_can_fail():
    row = golden_metrics.g("2024-01-07", "TV (English)", 1, "X", "X|na", 5)
    low_first = golden_metrics.g("2024-01-07", "TV (English)", 2, "Y", "Y|na", 9)
    assert _duplicates([row, row], ["week_end", "category", "weekly_rank"]) != []
    assert _rank_order_breaks([row, low_first]) == [("2024-01-07", "TV (English)")]
    by_views = golden_metrics.g("2024-01-07", "TV (English)", 1, "X", "X|na", 9, views=2)
    more_views = golden_metrics.g("2024-01-07", "TV (English)", 2, "Y", "Y|na", 5, views=3)
    assert _rank_order_breaks([by_views, more_views]) == [("2024-01-07", "TV (English)")]
    before = [{**r, "week_end": "2023-06-11"} for r in (by_views, more_views)]
    assert _rank_order_breaks(before) == []


def test_every_metric_has_a_case():
    assert set(golden_metrics.CASES) == {
        "works",
        "runtime_normalized_views",
        "weeks_charted",
        "decay_half_life",
        "decay_half_life_views",
        "country_reach",
        "catalog_share",
        "weekly_hours",
    }


def test_works_rows_are_unique_on_the_staging_grain():
    given = golden_metrics.WORKS["given"]
    assert _duplicates(given["stg_netflix_top10_global"], ["week", "category", "weekly_rank"]) == []
    country = given["stg_netflix_top10_countries"]
    assert _duplicates(country, ["country_iso2", "week", "category", "weekly_rank"]) == []


def test_works_expect_one_row_per_input_row():
    given = golden_metrics.WORKS["given"]
    assert len(golden_metrics.WORKS["expect_global"]) == len(given["stg_netflix_top10_global"])
    assert len(golden_metrics.WORKS["expect_country"]) == len(given["stg_netflix_top10_countries"])
