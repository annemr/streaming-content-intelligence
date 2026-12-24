"""The metric golden inputs are well formed (tests/integration/golden_metrics.py).

The golden rows are hand-derived; these checks only guard the made-up inputs, so that a golden case
cannot rest on an input the real fact tables could never hold (fact grains: one row per
(week, list, rank) and one row per (week, title, season)), and that Netflix's rank follows hours.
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


def _duplicates(rows, cols):
    counts = Counter(tuple(r[c] for c in cols) for r in rows)
    return [k for k, n in counts.items() if n > 1]


def _rank_order_breaks(rows):
    groups = {}
    for r in rows:
        groups.setdefault((r["week_end"], r["category"]), []).append(r)
    breaks = []
    for key, rs in groups.items():
        hours = [r["weekly_hours_viewed"] for r in sorted(rs, key=lambda r: r["weekly_rank"])]
        if hours != sorted(hours, reverse=True):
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


def test_every_metric_has_a_case():
    assert set(golden_metrics.CASES) == {
        "runtime_normalized_views",
        "weeks_charted",
        "decay_half_life",
        "country_reach",
        "catalog_share",
        "weekly_hours",
    }
