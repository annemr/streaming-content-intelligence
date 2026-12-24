"""Golden rows for the release-cohort analysis (D), written before the code they check.

Hand-derived from the made-up runs below and the rules listed here. Nothing here comes from
data or from the output of the code under test.

Rules:
- Population: the staying-power `included` runs (not censored, not merged-work).
- Later TV season: a TV run whose Netflix season title, after the show title, holds "Season N",
  "Part N", "Volume N" or "Chapter N" with N >= 2, or is the show title followed by a number
  N >= 2 (alone or before a colon). A number inside the show title itself never counts, and
  N = 1 stays a first season. Films are never later seasons.
- cohort, in this order: `unmatched` (match_status not 'matched', or no IMDb start year);
  `later_season`; `before_start` (gap < 0); `new_release` (gap 0 or 1); `catalog` (gap >= 2);
  gap = year of the first charted week - IMDb start year.
- Results use weeks charted, per (list, cohort), for new_release and catalog only.

Each RUNS row: (list, title_key, season_key, show_title, week_one_hours, weeks_charted, censored,
merged_work).
Each COHORT_INPUT row: (title_key, season_key, first_charted_year, match_status, imdb_start_year,
season_title).
"""

from math import sqrt

FE, TE = "Films (English)", "TV (English)"

RUNS = (
    (FE, "a1", "a1|na", "A1", 10, 1, False, False),
    (FE, "a2", "a2|na", "A2", 20, 3, False, False),
    (FE, "a3", "a3|na", "A3", 20, 6, False, False),
    (FE, "a4", "a4|na", "A4", 50, 3, False, False),
    (FE, "b1", "b1|na", "B1", 30, 1, False, False),
    (FE, "b2", "b2|na", "B2", 40, 1, False, False),
    (FE, "b3", "b3|p2", "B3", 60, 2, False, False),
    (FE, "u1", "u1|na", "U1", 70, 4, False, False),
    (FE, "u2", "u2|na", "U2", 80, 5, False, False),
    (FE, "p1", "p1|na", "P1", 90, 2, False, False),
    (FE, "c1", "c1|na", "C1", 15, 7, True, False),
    (TE, "t1", "t1|s1", "Alpha", 100, 4, False, False),
    (TE, "t2", "t2|s12", "Beta", 110, 5, False, False),
    (TE, "t3", "t3|p3", "Gamma", 120, 2, False, False),
    (TE, "t4", "t4|v2", "Delta", 130, 3, False, False),
    (TE, "t5", "t5|c4", "Epsilon", 140, 6, False, False),
    (TE, "t6", "t6|4", "Stranger", 150, 7, False, False),
    (TE, "t7", "t7|na", "The 100", 50, 2, False, False),
    (TE, "t8", "t8|p1", "Zeta", 70, 1, False, False),
    (TE, "t9", "t9|v1", "Eta", 80, 6, False, False),
    (TE, "t10", "t10|s3", "The 100", 160, 4, False, False),
    (TE, "t11", "t11|1", "Theta", 90, 3, False, False),
    (TE, "t12", "t12|s4", "Iota", 170, 8, False, False),
    (TE, "t13", "t13|s1", "Kingdom", 180, 2, False, True),
    (TE, "t14", "t14|2", "Kappa", 60, 5, False, False),
    (TE, "t15", "t15|c", "Omicron", 95, 2, False, False),
)

COHORT_INPUT = (
    ("a1", "a1|na", 2022, "matched", 2022, None),  # gap 0 -> new_release; charts 1 week
    ("a2", "a2|na", 2022, "matched", 2021, None),  # gap 1 -> new_release
    ("a3", "a3|na", 2023, "matched", 2023, None),  # gap 0 -> new_release; hours tie with a2
    ("a4", "a4|na", 2022, "matched", 2022, None),  # gap 0 -> new_release; weeks tie with a2
    ("b1", "b1|na", 2022, "matched", 2020, None),  # gap 2 -> catalog (boundary)
    ("b2", "b2|na", 2022, "matched", 2015, None),  # gap 7 -> catalog
    ("b3", "b3|p2", 2022, "matched", 2019, "B3: Part 2"),  # a film: never later -> catalog
    ("u1", "u1|na", 2022, "ambiguous", None, None),  # not matched -> unmatched
    ("u2", "u2|na", 2022, "matched", None, None),  # no start year -> unmatched
    ("p1", "p1|na", 2022, "matched", 2023, None),  # gap -1 -> before_start
    ("c1", "c1|na", 2022, "matched", 2022, None),  # censored: not in the population
    ("t1", "t1|s1", 2021, "matched", 2021, "Alpha: Season 1"),  # N = 1 -> new_release
    ("t2", "t2|s12", 2022, "matched", 2010, "Beta: Season 12"),  # Season 12 -> later
    ("t3", "t3|p3", 2022, "matched", 2017, "Gamma: Part 3"),  # Part 3 -> later
    ("t4", "t4|v2", 2022, "matched", 2019, "Delta: Volume 2"),  # Volume 2 -> later
    ("t5", "t5|c4", 2022, "matched", 2018, "Epsilon: Chapter 4"),  # Chapter 4 -> later
    ("t6", "t6|4", 2022, "matched", 2016, "Stranger 4"),  # show + 4 -> later
    ("t7", "t7|na", 2022, "matched", 2014, "The 100"),  # 100 is the show's own -> catalog
    ("t8", "t8|p1", 2022, "matched", 2022, "Zeta: Part 1"),  # Part 1 -> new_release
    ("t9", "t9|v1", 2023, "matched", 2019, "Eta: Volume 1"),  # Volume 1, gap 4 -> catalog
    ("t10", "t10|s3", 2022, "matched", 2014, "The 100: Season 3"),  # Season 3 -> later
    ("t11", "t11|1", 2022, "matched", 2022, "Theta 1"),  # show + 1 -> new_release
    ("t12", "t12|s4", 2022, "matched", 2015, "Iota: Season 4: The End"),  # subtitle -> later
    ("t13", "t13|s1", 2022, "matched", 2022, "Kingdom: Season 1"),  # merged-work: excluded
    ("t14", "t14|2", 2022, "matched", 2015, "Kappa 2: Rebirth"),  # show + 2 + colon -> later
    # Added after a mutant ("any number counts") survived: a number outside the forms.
    ("t15", "t15|c", 2022, "matched", 2022, "Omicron: Class of 2019"),  # -> new_release
)

EXPECTED = {
    # list, included, unmatched, later_season, before_start, new_release, catalog, usable
    # Films: 10 included (c1 censored); unmatched u1 u2; before p1; new a1-a4; catalog b1-b3.
    # TV: 14 included (t13 merged-work); later t2 t3 t4 t5 t6 t10 t12 t14; new t1 t8 t11 t15;
    # catalog t7 t9.
    "d01_population": [
        (FE, 10, 2, 0, 1, 4, 3, 7),
        (TE, 14, 0, 8, 0, 4, 2, 6),
    ],
    # list, cohort, n, weeks_mean, weeks_q1, weeks_median, weeks_q3, share_one_week
    # Quartiles: linear interpolation, pos = 1 + p (n - 1) over sorted weeks.
    # Films catalog 1, 1, 2: mean 4/3; q1 pos 1.5 -> 1; median 1; q3 pos 2.5 -> 1.5; 2 of 3 at 1.
    # Films new 1, 3, 3, 6: mean 3.25; q1 pos 1.75 -> 2.5; median 3; q3 pos 3.25 -> 3.75; 1 of 4.
    # TV catalog 2, 6: mean 4; q1 3; median 4; q3 5; none. TV new 1, 2, 3, 4: mean 2.5;
    # q1 pos 1.75 -> 1.75; median 2.5; q3 pos 3.25 -> 3.25; 1 of 4.
    "d02_weeks_by_cohort": [
        (FE, "catalog", 3, 4 / 3, 1.0, 1.0, 1.5, 2 / 3),
        (FE, "new_release", 4, 3.25, 2.5, 3.0, 3.75, 0.25),
        (TE, "catalog", 2, 4.0, 3.0, 4.0, 5.0, 0.0),
        (TE, "new_release", 4, 2.5, 1.75, 2.5, 3.25, 0.25),
    ],
    # list, cohort, n, spearman_rho (average ranks for ties).
    # Films catalog: hours 30, 40, 60 -> 1, 2, 3; weeks 1, 1, 2 -> 1.5, 1.5, 3; rho = sqrt(3)/2.
    # Films new: hours a1 10, a2 20, a3 20, a4 50 -> 1, 2.5, 2.5, 4; weeks a1 1, a2 3, a3 6,
    # a4 3 -> 1, 2.5, 4, 2.5; deviations (-1.5, 0, 0, 1.5) and (-1.5, 0, 1.5, 0): rho = 2.25/4.5.
    # (Competition ranks instead would give 0.75/4.75.)
    # TV catalog: 2 runs, same order -> 1. TV new: hours t8 70, t11 90, t15 95, t1 100 -> 1-4;
    # weeks 1, 3, 2, 4 -> 1, 3, 2, 4; deviations (-1.5, -0.5, 0.5, 1.5) and (-1.5, 0.5, -0.5,
    # 1.5): rho = 4/5.
    "d03_spearman": [
        (FE, "catalog", 3, sqrt(3) / 2),
        (FE, "new_release", 4, 0.5),
        (TE, "catalog", 2, 1.0),
        (TE, "new_release", 4, 0.8),
    ],
    # list, cohort, bin, n, hours_min, hours_max, weeks_q1, weeks_median, weeks_q3,
    # share_one_week (runs with 1 week in the fifth / runs in the fifth)
    # bin = floor(5 (r - 1) / n) + 1, r = competition rank of hours within (list, cohort).
    # Films catalog n 3: r 1, 2, 3 -> bins 1, 2, 4. Films new n 4: r 1, 2, 2, 4 -> bins 1, 2, 2,
    # 4 (a2 and a3 tie, so share bin 2: weeks 3, 6 -> q1 3.75, median 4.5, q3 5.25).
    # TV catalog n 2: bins 1, 3. TV new n 4: r 1, 2, 3, 4 -> bins 1, 2, 3, 4.
    "d04_bins": [
        (FE, "catalog", 1, 1, 30, 30, 1.0, 1.0, 1.0, 1.0),
        (FE, "catalog", 2, 1, 40, 40, 1.0, 1.0, 1.0, 1.0),
        (FE, "catalog", 4, 1, 60, 60, 2.0, 2.0, 2.0, 0.0),
        (FE, "new_release", 1, 1, 10, 10, 1.0, 1.0, 1.0, 1.0),
        (FE, "new_release", 2, 2, 20, 20, 3.75, 4.5, 5.25, 0.0),
        (FE, "new_release", 4, 1, 50, 50, 3.0, 3.0, 3.0, 0.0),
        (TE, "catalog", 1, 1, 50, 50, 2.0, 2.0, 2.0, 0.0),
        (TE, "catalog", 3, 1, 80, 80, 6.0, 6.0, 6.0, 0.0),
        (TE, "new_release", 1, 1, 70, 70, 1.0, 1.0, 1.0, 1.0),
        (TE, "new_release", 2, 1, 90, 90, 3.0, 3.0, 3.0, 0.0),
        (TE, "new_release", 3, 1, 95, 95, 2.0, 2.0, 2.0, 0.0),
        (TE, "new_release", 4, 1, 100, 100, 4.0, 4.0, 4.0, 0.0),
    ],
}
