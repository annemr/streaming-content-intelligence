"""The staying-power independent check (analysis.staying_power_check) on the golden runs: it must
reproduce the
hand-derived values too, or it cannot vouch for the SQL. Offline; part of `make check`."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "integration"))

from golden_staying_power import EXPECTED, RUNS, full_row  # noqa: E402

from analysis import staying_power_check  # noqa: E402

COLS = [
    "list",
    "title_key",
    "season_key",
    "show_title",
    "week_one_hours",
    "weeks_charted",
    "half_life_weeks",
    "half_life_status",
    "censored",
    "merged_work",
]
EXTRA_COLS = ["peak_hours", "total_hours", "country_reach", "week_one_views", "first_week_charted"]


def golden_runs() -> list[dict]:
    return [dict(zip(COLS + EXTRA_COLS, full_row(r), strict=True)) for r in RUNS]


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_check_reproduces_hand_derivation(name):
    got = staying_power_check.compute(golden_runs())[name]
    want = EXPECTED[name]
    assert len(got) == len(want), got
    for g, w in zip(got, want, strict=True):
        assert all(staying_power_check.same(a, e) for a, e in zip(g, w, strict=True)), (g, w)


def test_kendall_and_spearman_handle_ties():
    # x 1, 1, 2; y 1, 2, 2: pairs (1,2) tied in x, (2,3) tied in y, (1,3) concordant.
    # tau_b = 1 / sqrt((3 - 1)(3 - 1)) = 0.5. Ranks x 1.5, 1.5, 3; y 1, 2.5, 2.5:
    # dx -.5, -.5, 1; dy -1, .5, .5; sum .5 - .25 + .5 = .75; sxx 1.5, syy 1.5 -> 0.5
    assert staying_power_check.kendall_tau_b([1, 1, 2], [1, 2, 2]) == pytest.approx(0.5)
    assert staying_power_check.spearman([1, 1, 2], [1, 2, 2]) == pytest.approx(0.5)


def test_same_rejects_a_difference():
    assert not staying_power_check.same(0.7631579, 29 / 38)
