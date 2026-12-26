"""Staying-power golden cases: a hand-built `runs` table and the hand-derived output of every
staying-power query.

Written before the queries, then hand-checked. Every expected
value is derived below by hand, never taken from a query result.

Two lists:
- **A:** 7 runs.
  - a1 to a5 are included.
  - aC is censored: in the censoring sensitivity only.
  - aM is a merged-work title ("Kingdom"), excluded everywhere.
- **B:** 12 runs, all included. Week-one hours rise and weeks charted fall, with one tie in
  week-one hours (b2 = b3 = 3) that sits on the top-10 boundary.

Ties use average ranks for correlations, and competition rank for top-10 sets and bins. Quantiles
use linear interpolation: pos = 1 + p(n - 1), value = x[floor(pos)] + frac(pos) × (next − x).
"""

from math import sqrt

# list, title_key, season_key, show_title, week_one_hours, weeks_charted, half_life_weeks,
# half_life_status, censored, merged_work. Peak, total hours, country reach and week-one views
# come from EXTRA (null where a run is not listed there).
# a1 has a half-life value but status too_few_weeks: the status filter must drop it
# (mutant m7).
RUNS = (
    [
        ("A", "a1", "a1|na", "a1", 10, 1, 0.5, "too_few_weeks", False, False),
        ("A", "a2", "a2|na", "a2", 20, 3, 1.5, "reached", False, False),
        ("A", "a3", "a3|na", "a3", 20, 2, None, "dropout_unknown", False, False),
        ("A", "a4", "a4|na", "a4", 40, 2, 2.0, "dropout", False, False),
        ("A", "a5", "a5|na", "a5", 50, 5, 3.0, "reached", False, False),
        ("A", "aC", "aC|na", "aC", 1000, 30, None, "censored", True, False),
        ("A", "aM", "aM|na", "Kingdom", 5, 100, 9.0, "reached", False, True),
    ]
    + [
        # b1..b12: week-one hours 1, 3, 3, 4, ..., 12; weeks charted 13 - i.
        (
            "B",
            f"b{i:02d}",
            f"b{i:02d}|na",
            f"b{i:02d}",
            3 if i == 2 else i,
            13 - i,
            None,
            "dropout_unknown",
            False,
            False,
        )
        for i in range(1, 13)
    ]
    + [
        # List C: 4 included runs, all 7 metrics set, no ties within a metric, so every metric pair
        # has a different rank pattern and a column mix-up in q06 changes ρ (mutant m8).
        # Ranks c1..c4 per metric: w 1234, y 2143, h 4321, p 1324, t 2413, r 3142, v 4123.
        ("C", "c1", "c1|na", "c1", 100, 3, 4.0, "reached", False, False),
        ("C", "c2", "c2|na", "c2", 200, 2, 3.0, "reached", False, False),
        ("C", "c3", "c3|na", "c3", 300, 6, 2.0, "reached", False, False),
        ("C", "c4", "c4|na", "c4", 400, 5, 1.0, "reached", False, False),
        # List D: a tie in half-life (d1 and d2 at 3.0) for q11 (review, second pass).
        ("D", "d1", "d1|na", "d1", 10, 2, 3.0, "reached", False, False),
        ("D", "d2", "d2|na", "d2", 20, 3, 3.0, "reached", False, False),
        ("D", "d3", "d3|na", "d3", 30, 4, 1.0, "reached", False, False),
    ]
)

# title_key -> (peak_hours, total_hours, country_reach, week_one_views)
EXTRA = {
    "c1": (500, 1200, 30, 90),
    "c2": (700, 1400, 10, 60),
    "c3": (600, 1100, 40, 70),
    "c4": (800, 1300, 20, 80),
}

# --- List C: n = 4, no ties: ρ = 1 - 6Σd²/(n(n² - 1)) = 1 - Σd²/10 -------------------------
# d per run = rank difference; Σd² for each pair, in METRICS order (w y h p t r v):
#   w-y (-1,1,-1,1) 4 -> 0.6    w-h (-3,-1,1,3) 20 -> -1    w-p (0,-1,1,0) 2 -> 0.8
#   w-t (-1,-2,2,1) 10 -> 0     w-r (-2,1,-1,2) 10 -> 0     w-v (-3,1,1,1) 12 -> -0.2
#   y-h (-2,-2,2,2) 16 -> -0.6  y-p (1,-2,2,-1) 10 -> 0     y-t (0,-3,3,0) 18 -> -0.8
#   y-r (-1,0,0,1) 2 -> 0.8     y-v (-2,0,2,0) 8 -> 0.2     h-p (3,0,0,-3) 18 -> -0.8
#   h-t (2,-1,1,-2) 10 -> 0     h-r (1,2,-2,-1) 10 -> 0     h-v (0,2,0,-2) 8 -> 0.2
#   p-t (-1,-1,1,1) 4 -> 0.6    p-r (-2,2,-2,2) 16 -> -0.6  p-v (-3,2,0,1) 14 -> -0.4
#   t-r (-1,3,-3,1) 20 -> -1    t-v (-2,3,-1,0) 14 -> -0.4  r-v (-1,0,2,-1) 6 -> 0.4
C_RHO = {
    ("week_one_hours", "weeks_charted"): 0.6,
    ("week_one_hours", "half_life_weeks"): -1.0,
    ("week_one_hours", "peak_hours"): 0.8,
    ("week_one_hours", "total_hours"): 0.0,
    ("week_one_hours", "country_reach"): 0.0,
    ("week_one_hours", "week_one_views"): -0.2,
    ("weeks_charted", "half_life_weeks"): -0.6,
    ("weeks_charted", "peak_hours"): 0.0,
    ("weeks_charted", "total_hours"): -0.8,
    ("weeks_charted", "country_reach"): 0.8,
    ("weeks_charted", "week_one_views"): 0.2,
    ("half_life_weeks", "peak_hours"): -0.8,
    ("half_life_weeks", "total_hours"): 0.0,
    ("half_life_weeks", "country_reach"): 0.0,
    ("half_life_weeks", "week_one_views"): 0.2,
    ("peak_hours", "total_hours"): 0.6,
    ("peak_hours", "country_reach"): -0.6,
    ("peak_hours", "week_one_views"): -0.4,
    ("total_hours", "country_reach"): -1.0,
    ("total_hours", "week_one_views"): -0.4,
    ("country_reach", "week_one_views"): 0.4,
}
# Kendall, w vs y (y = 3, 2, 6, 5): discordant (1,2) and (3,4), the other 4 concordant;
# no ties: τb = (4 - 2) / 6 = 1/3. w vs h: all 6 discordant: τb = -1.
C_TAU_Y = 1 / 3

# --- List D: x 10, 20, 30 (ranks 1, 2, 3); y 2, 3, 4 (ranks 1, 2, 3); h 3, 3, 1 ----------
# h ranks 2.5, 2.5, 1 (mean 2): dh = .5, .5, -1; dx = -1, 0, 1. Σdxdh = -.5 + 0 - 1 = -1.5;
# Σdx² = 2, Σdh² = 1.5: ρ = -1.5 / sqrt(3) = -sqrt(3)/2. y has the same ranks as x.
# Kendall x vs h: (1,2) tied in h; (1,3) and (2,3) discordant. S = -2, n0 = 3, tied_h = 1:
# τb = -2 / sqrt(3 × 2).
D_RHO_H = -sqrt(3) / 2
D_TAU_H = -2 / sqrt(6)


# title_key -> first charted week, for the sensitivity split at the week ending 2023-06-18 (q13,
# q14). Every other run: 2024-01-07 (from 2023-06-18). c1 and c2 sit on either side of the switch:
# c1 2023-06-11 (the last hours-ranked week) is before; c2 2023-06-18 (the first views-ranked
# week) is from. Added with q13 and q14 (2026-12-24).
FIRST_WEEK = {
    "c1": "2023-06-11",
    "c2": "2023-06-18",
    "c3": "2022-01-02",
    "c4": "2024-01-07",
}
DEFAULT_FIRST_WEEK = "2024-01-07"


def full_row(r: tuple) -> tuple:
    """A RUNS row plus its 4 EXTRA metrics and its first charted week, in the order the tests use:
    the 10 RUNS fields, then peak, total, reach, views, first_week_charted."""
    return (
        *r,
        *EXTRA.get(r[1], (None, None, None, None)),
        FIRST_WEEK.get(r[1], DEFAULT_FIRST_WEEK),
    )


# --- List A, included (a1..a5): x = week-one hours, y = weeks charted ----------------------
# x = 10, 20, 20, 40, 50 -> average ranks 1, 2.5, 2.5, 4, 5
# y =  1,  3,  2,  2,  5 -> average ranks 1, 4, 2.5, 2.5, 5
# Deviations from the mean rank 3: dx = -2, -.5, -.5, 1, 2; dy = -2, 1, -.5, -.5, 2
# Σdxdy = 4 - .5 + .25 - .5 + 4 = 7.25; Σdx² = Σdy² = 9.5; ρ = 7.25 / 9.5 = 29/38
A_RHO = 29 / 38
# Kendall: 10 pairs. Concordant: (1,2) (1,3) (1,4) (1,5) (2,5) (3,5) (4,5) = 7.
# Discordant: (2,4), x 20<40 but y 3>2 = 1. Tied: (2,3) in x, (3,4) in y.
# τb = (7 - 1) / sqrt((10 - 1)(10 - 1)) = 6/9
A_TAU = 6 / 9
# Half-life subset a2, a4, a5: x 20, 40, 50; h 1.5, 2, 3. Both increase: ρ = 1, τb = 1.
# y vs h on a2, a4, a5: y 3, 2, 5 -> ranks 2, 1, 3; h ranks 1, 2, 3.
# d = (0,-1), (-1,0), (1,1); Σ = 1; Σd² = 2 and 2; ρ = 0.5
A_RHO_Y_H = 0.5

# --- List B (b1..b12) ---------------------------------------------------------------------
# x ranks: b1 1, b2 and b3 2.5, b_i i (i ≥ 4). The ranks of y = 13 - i are 13 - i. Mean 6.5.
# dx: -5.5, -4, -4, then i - 6.5. dy: 6.5 - i.
# Σdxdy = -30.25 - 18 - 14 - Σ_{i=4..12}(i - 6.5)² = -62.25 - 80.25 = -142.5
# Σdx² = 30.25 + 16 + 16 + 80.25 = 142.5; Σdy² = Σ_{i=1..12}(i - 6.5)² = 143
B_RHO = -142.5 / sqrt(142.5 * 143)
# Kendall: 66 pairs; (b2,b3) tied in x; every other pair is discordant (65).
# τb = -65 / sqrt((66 - 1)(66 - 0))
B_TAU = -65 / sqrt(65 * 66)

# --- Sensitivity: censored runs included (list A gains aC: x 1000, y 30) ---------------------
# x ranks 1, 2.5, 2.5, 4, 5, 6; y ranks 1, 4, 2.5, 2.5, 5, 6; mean 3.5
# dx = -2.5, -1, -1, .5, 1.5, 2.5; dy = -2.5, .5, -1, -1, 1.5, 2.5
# Σdxdy = 6.25 - .5 + 1 - .5 + 2.25 + 6.25 = 14.75; Σdx² = Σdy² = 17
A_SENS_RHO = 14.75 / 17
# Kendall: the 7 concordant and 1 discordant pairs above, plus 5 concordant pairs with aC.
# 15 pairs, 1 tied in x, 1 tied in y: τb = (12 - 1) / sqrt(14 × 14) = 11/14
A_SENS_TAU = 11 / 14

# Expected output of each query, in its ORDER BY order. Floats are compared to 1e-9.
EXPECTED = {
    "q01_population": [
        # list, runs, censored, merged_work, censored_and_merged, included
        ("A", 7, 1, 1, 0, 5),
        ("B", 12, 0, 0, 0, 12),
        ("C", 4, 0, 0, 0, 4),
        ("D", 3, 0, 0, 0, 3),
    ],
    "q02_merged_runs": [
        # show_title, list, runs, censored_runs
        ("Kingdom", "A", 1, 0),
    ],
    "q03_q1_spearman": [
        # list, staying, n, spearman_rho
        ("A", "half_life_weeks", 3, 1.0),
        ("A", "weeks_charted", 5, A_RHO),
        ("B", "weeks_charted", 12, B_RHO),
        # C: w vs h ranks reversed; w vs y Σd² = 4 (see C_RHO).
        ("C", "half_life_weeks", 4, -1.0),
        ("C", "weeks_charted", 4, 0.6),
        ("D", "half_life_weeks", 3, D_RHO_H),
        ("D", "weeks_charted", 3, 1.0),
    ],
    "q04_q1_kendall": [
        # list, staying, n, kendall_tau_b
        ("A", "half_life_weeks", 3, 1.0),
        ("A", "weeks_charted", 5, A_TAU),
        ("B", "weeks_charted", 12, B_TAU),
        ("C", "half_life_weeks", 4, -1.0),
        ("C", "weeks_charted", 4, C_TAU_Y),
        ("D", "half_life_weeks", 3, D_TAU_H),
        ("D", "weeks_charted", 3, 1.0),
    ],
    "q05_q1_bins": [
        # list, bin, n, week_one_hours_min, week_one_hours_max, weeks_q1, weeks_median, weeks_q3
        # A: competition ranks 1, 2, 2, 4, 5 of n = 5 give bin = rank. Bin 3 is empty.
        ("A", 1, 1, 10, 10, 1.0, 1.0, 1.0),
        # bin 2 holds y = 2, 3: pos .25 -> 1.25 -> 2.25; .5 -> 1.5 -> 2.5; .75 -> 1.75 -> 2.75
        ("A", 2, 2, 20, 20, 2.25, 2.5, 2.75),
        ("A", 4, 1, 40, 40, 2.0, 2.0, 2.0),
        ("A", 5, 1, 50, 50, 5.0, 5.0, 5.0),
        # B: competition ranks 1, 2, 2, 4..12 of n = 12. bin = floor(5(r - 1)/12) + 1:
        # r 1, 2 -> 1; 4, 5 -> 2; 6, 7, 8 -> 3; 9, 10 -> 4; 11, 12 -> 5
        ("B", 1, 3, 1, 3, 10.5, 11.0, 11.5),  # y 10, 11, 12
        ("B", 2, 2, 4, 5, 8.25, 8.5, 8.75),  # y 8, 9
        ("B", 3, 3, 6, 8, 5.5, 6.0, 6.5),  # y 5, 6, 7
        ("B", 4, 2, 9, 10, 3.25, 3.5, 3.75),  # y 3, 4
        ("B", 5, 2, 11, 12, 1.25, 1.5, 1.75),  # y 1, 2
        # C: ranks 1..4 of n = 4 -> bins floor(5(r - 1)/4) + 1 = 1, 2, 3, 4; one run each.
        ("C", 1, 1, 100, 100, 3.0, 3.0, 3.0),
        ("C", 2, 1, 200, 200, 2.0, 2.0, 2.0),
        ("C", 3, 1, 300, 300, 6.0, 6.0, 6.0),
        ("C", 4, 1, 400, 400, 5.0, 5.0, 5.0),
        # D: ranks 1, 2, 3 of n = 3 -> floor(0) + 1 = 1, floor(5/3) + 1 = 2, floor(10/3) + 1 = 4.
        ("D", 1, 1, 10, 10, 2.0, 2.0, 2.0),
        ("D", 2, 1, 20, 20, 3.0, 3.0, 3.0),
        ("D", 4, 1, 30, 30, 4.0, 4.0, 4.0),
    ],
    "q06_metric_pairs": [
        # list, metric_a, metric_b, n, spearman_rho, top_a, top_b, top_both
        # A has 5 or 3 runs, so every run is in every top 10.
        ("A", "week_one_hours", "weeks_charted", 5, A_RHO, 5, 5, 5),
        ("A", "week_one_hours", "half_life_weeks", 3, 1.0, 3, 3, 3),
        ("A", "weeks_charted", "half_life_weeks", 3, A_RHO_Y_H, 3, 3, 3),
        # B: top 10 by x (competition rank, descending): x 12..4 take ranks 1..9, and b2 and
        # b3 (x = 3) share rank 10, so 11 runs (b02..b12). Top 10 by y = 12..3 is b01..b10.
        # Both: b02..b10 = 9.
        ("B", "week_one_hours", "weeks_charted", 12, B_RHO, 11, 10, 9),
        # C: 4 runs, so every run is in every top 10; ρ from C_RHO.
        *[("C", a, b, 4, rho, 4, 4, 4) for (a, b), rho in C_RHO.items()],
        # D: 3 runs, all in every top 10. y has the ranks of x, so y vs h = x vs h.
        ("D", "week_one_hours", "weeks_charted", 3, 1.0, 3, 3, 3),
        ("D", "week_one_hours", "half_life_weeks", 3, D_RHO_H, 3, 3, 3),
        ("D", "weeks_charted", "half_life_weeks", 3, D_RHO_H, 3, 3, 3),
    ],
    "q07_half_life_status": [
        # list, half_life_status, runs (included runs only)
        ("A", "dropout", 1),
        ("A", "dropout_unknown", 1),
        ("A", "reached", 2),
        ("A", "too_few_weeks", 1),
        ("B", "dropout_unknown", 12),
        ("C", "reached", 4),
        ("D", "reached", 3),
    ],
    "q08_sensitivity_censored": [
        # list, n, spearman_rho, kendall_tau_b (weeks charted; censored in, merged out)
        ("A", 6, A_SENS_RHO, A_SENS_TAU),
        ("B", 12, B_RHO, B_TAU),
        # C: no censored runs, same as Q1.
        ("C", 4, 0.6, C_TAU_Y),
        ("D", 3, 1.0, 1.0),
    ],
    "q09_half_life_subset": [
        # list, has_half_life, n, hours_q1, hours_median, hours_q3 (week-one hours)
        # A without (a1, a3): x 10, 20 -> 12.5, 15, 17.5
        ("A", False, 2, 12.5, 15.0, 17.5),
        # A with (a2, a4, a5): x 20, 40, 50 -> pos 1.5, 2, 2.5 -> 30, 40, 45
        ("A", True, 3, 30.0, 40.0, 45.0),
        # B: x sorted 1, 3, 3, 4, ..., 12; pos 3.75 -> 3.75; 6.5 -> 6.5; 9.25 -> 9.25
        ("B", False, 12, 3.75, 6.5, 9.25),
        # C: all 4 have a half-life; x 100..400: pos 1.75, 2.5, 3.25 -> 175, 250, 325.
        ("C", True, 4, 175.0, 250.0, 325.0),
        # D: x 10, 20, 30: pos 1.5, 2, 2.5 -> 15, 20, 25.
        ("D", True, 3, 15.0, 20.0, 25.0),
    ],
    "q10_weeks_by_list": [
        # list, n, weeks_mean, weeks_q1, weeks_median, weeks_q3
        # A: y sorted 1, 2, 2, 3, 5: mean 13/5; pos 2, 3, 4 -> 2, 2, 3
        ("A", 5, 2.6, 2.0, 2.0, 3.0),
        # B: y 1..12: mean 6.5; pos 3.75, 6.5, 9.25
        ("B", 12, 6.5, 3.75, 6.5, 9.25),
        # C: y sorted 2, 3, 5, 6: mean 4; pos 1.75, 2.5, 3.25 -> 2.75, 4, 5.25.
        ("C", 4, 4.0, 2.75, 4.0, 5.25),
        # D: y 2, 3, 4: mean 3; pos 1.5, 2, 2.5 -> 2.5, 3, 3.5.
        ("D", 3, 3.0, 2.5, 3.0, 3.5),
    ],
    "q12_conclusion_shares": [
        # list, runs, with_half_life, share, one_week_runs, share (included runs only).
        # A: a1..a5; half-life (reached/dropout) a2, a4, a5 = 3 of 5; one week: a1.
        ("A", 5, 3, 0.6, 1, 0.2),
        # B: no half-life; weeks charted 13 - i is 1 only for b12.
        ("B", 12, 0, 0.0, 1, 1 / 12),
        # C: all 4 reached; weeks 3, 2, 6, 5.
        ("C", 4, 4, 1.0, 0, 0.0),
        # D: all 3 reached; weeks 2, 3, 4.
        ("D", 3, 3, 1.0, 0, 0.0),
    ],
    "q11_half_life_top": [
        # list, half_life_weeks, runs, top_rank: half-life values of included runs with
        # status reached or dropout, at competition rank <= 10 (descending).
        # A: a2 1.5, a4 2.0, a5 3.0 (a1's 0.5 is too_few_weeks, so not counted).
        ("A", 3.0, 1, 1),
        ("A", 2.0, 1, 2),
        ("A", 1.5, 1, 3),
        ("C", 4.0, 1, 1),
        ("C", 3.0, 1, 2),
        ("C", 2.0, 1, 3),
        ("C", 1.0, 1, 4),
        # D: 3.0 is shared by 2 runs at rank 1; 1.0 is then rank 3 (competition rank).
        ("D", 3.0, 2, 1),
        ("D", 1.0, 1, 3),
    ],
}

# --- Sensitivity split by first charted week (q13, q14), added 2026-12-24 ----------------------
# Lists A, B and D chart from 2024-01-07 only: their "from 2023-06-18" rows are their q03 and q05
# rows (q05 without the quartiles). List C splits: before = c1 (x 100, y 3, h 4.0) and
# c3 (300, 6, 2.0); from = c2 (200, 2, 3.0) and c4 (400, 5, 1.0).
# q13, C before: x ranks 1, 2; y ranks 1, 2 -> rho 1; h ranks 2, 1 -> rho -1.
#      C from: x ranks 1, 2; y 2, 5 -> ranks 1, 2 -> 1; h 3, 1 -> ranks 2, 1 -> -1.
#      (Moving c2 to before, as "<=" would: x 100, 200, 300 and y 3, 2, 6, ranks 2, 1, 3:
#      rho = 1 - 6 (1 + 1 + 0) / 24 = 0.5.)
# q14, C before n 2: competition ranks 1, 2 -> bins floor(0) + 1 = 1, floor(5/2) + 1 = 3.
#      C from n 2: the same bins, c2 in 1 and c4 in 3. One run per bin: median = its weeks.
BEFORE, FROM = "before 2023-06-18", "from 2023-06-18"
EXPECTED["q13_sensitivity_period_spearman"] = [
    (BEFORE, "C", "half_life_weeks", 2, -1.0),
    (BEFORE, "C", "weeks_charted", 2, 1.0),
    *[(FROM, *r) for r in EXPECTED["q03_q1_spearman"] if r[0] in ("A", "B")],
    (FROM, "C", "half_life_weeks", 2, -1.0),
    (FROM, "C", "weeks_charted", 2, 1.0),
    *[(FROM, *r) for r in EXPECTED["q03_q1_spearman"] if r[0] == "D"],
]
EXPECTED["q14_sensitivity_period_bins"] = [
    # first_charted, list, bin, n, week_one_hours_min, week_one_hours_max, weeks_median
    (BEFORE, "C", 1, 1, 100, 100, 3.0),
    (BEFORE, "C", 3, 1, 300, 300, 6.0),
    *[(FROM, *r[:5], r[6]) for r in EXPECTED["q05_q1_bins"] if r[0] in ("A", "B")],
    (FROM, "C", 1, 1, 200, 200, 2.0),
    (FROM, "C", 3, 1, 400, 400, 5.0),
    *[(FROM, *r[:5], r[6]) for r in EXPECTED["q05_q1_bins"] if r[0] == "D"],
]
