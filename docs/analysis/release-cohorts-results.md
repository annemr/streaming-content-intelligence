# New releases against catalog titles: results

**Summary.**
- **Question:** does a run's first charted week predict its weeks charted as well for catalog titles as for new releases?
- **Runs:** 3,102 of 4,069 included runs are usable: 2,432 new releases and 670 catalog titles.
- **Method:** the staying-power runs, split by the year of the first charted week against the IMDb start year. Aggregates only; no per-title IMDb value is saved.
- **Pinned:** every query reads only `iceberg.analysis_pinned`, a one-time copy of the inputs and title matches with an Iceberg tag on every table (`analysis/pinned.py`).
- **Predictions:** written before any query, in `docs/analysis/release-cohorts-predictions.md`.
- **Status:** computed results, then the conclusion in the last section.

data: Netflix global Top 10, weeks ending 2021-07-04 to 2026-12-06; run: 2026-12-31.

## Groups

The runs are the staying-power analysis's included runs (not cut off by the start or end of the data; a name that covers two works is two runs). A run's first charted week is its first week in the global Top 10, which may come long after the title's release. Each run gets one group, in this order:

1. **Unmatched:** the title has no IMDb match, or its match has no start year. A later work of a name has no start year: the match is by title and belongs to the first work.
2. **Later TV season:** a TV run whose Netflix season title, after the show title (the whole season title when it does not start with the show title), holds "Season N", "Part N", "Volume N" or "Chapter N" with N of 2 or more, or is the show title followed by a number of 2 or more (as in "Stranger Things 4"). A number that is part of the show title itself (as in "The 100") does not count, and "Part 1", "Volume 1" and the like stay first seasons. IMDb's start year is the year the series began, so it says nothing about when a later season was new.
3. **Before start:** the first charted week is in a year before the IMDb start year.
4. **New release:** the first charted week is in the IMDb start year or the year after.
5. **Catalog:** 2 or more years after the IMDb start year.

Films, and TV runs that are not later seasons, go through steps 3 to 5. Only new releases and catalog titles are compared.

Source: `docs/analysis/release-cohorts/queries/d01_population.sql`.

| List | Runs | Unmatched | Later TV season | Before start | New release | Catalog | Usable |
|---|---|---|---|---|---|---|---|
| Films (English) | 1,112 | 152 | 0 | 0 | 501 | 459 | 960 |
| Films (Non-English) | 1,163 | 139 | 0 | 0 | 927 | 97 | 1,024 |
| TV (English) | 966 | 237 | 228 | 0 | 434 | 67 | 501 |
| TV (Non-English) | 828 | 48 | 163 | 0 | 570 | 47 | 617 |
| **All** | 4,069 | 576 | 391 | 0 | 2,432 | 670 | 3,102 |

## Classification fix: later TV seasons

The first version of this analysis counted a TV run as a later season only when its Netflix season title ended in ": Season N". Netflix also names later seasons "Part N", "Volume N", "Chapter N", or the show title followed by a number, so those runs were split into new releases and catalog titles as if they were first seasons. The rule above fixes that: 25 TV runs move to later seasons. Old against new (source: `docs/analysis/release-cohorts/results/d01_population_before_fix.txt` against `docs/analysis/release-cohorts/results/d01_population.txt`):

| List | Later TV season | New release | Catalog | Usable |
|---|---|---|---|---|
| Films (English) | 0 → 0 | 501 → 501 | 459 → 459 | 960 → 960 |
| Films (Non-English) | 0 → 0 | 926 → 927 | 96 → 97 | 1,022 → 1,024 |
| TV (English) | 213 → 228 | 436 → 434 | 80 → 67 | 516 → 501 |
| TV (Non-English) | 153 → 163 | 571 → 570 | 56 → 47 | 627 → 617 |

## First charted week against weeks charted

Spearman ρ between hours in the first charted week and weeks charted, per list and group (average ranks for ties). Source: `docs/analysis/release-cohorts/queries/d03_spearman.sql`.

| List | Group | Runs | Spearman ρ |
|---|---|---|---|
| Films (English) | new release | 501 | 0.717 |
| Films (English) | catalog | 459 | 0.228 |
| Films (Non-English) | new release | 927 | 0.713 |
| Films (Non-English) | catalog | 97 | 0.453 |
| TV (English) | new release | 434 | 0.680 |
| TV (English) | catalog | 67 | 0.336 |
| TV (Non-English) | new release | 570 | 0.391 |
| TV (Non-English) | catalog | 47 | 0.064 |

## Weeks charted

Weeks charted per list and group. Quartiles by linear interpolation. Source: `docs/analysis/release-cohorts/queries/d02_weeks_by_cohort.sql`.

| List | Group | Runs | Mean weeks | Q1 | Median | Q3 | One week only |
|---|---|---|---|---|---|---|---|
| Films (English) | new release | 501 | 2.99 | 2 | 2 | 4 | 24.6% |
| Films (English) | catalog | 459 | 2.17 | 1 | 1 | 2 | 54.5% |
| Films (Non-English) | new release | 927 | 2.54 | 1 | 2 | 3 | 28.4% |
| Films (Non-English) | catalog | 97 | 1.62 | 1 | 1 | 2 | 62.9% |
| TV (English) | new release | 434 | 2.83 | 1 | 2 | 3.75 | 32.9% |
| TV (English) | catalog | 67 | 3.31 | 1 | 2 | 4 | 38.8% |
| TV (Non-English) | new release | 570 | 3.42 | 2 | 2 | 4 | 21.8% |
| TV (Non-English) | catalog | 47 | 4.23 | 2 | 2 | 5 | 21.3% |

## Weeks charted by quintile of first-charted-week hours

Within each list and group, runs are split into fifths by hours in the first charted week (tied hours share a fifth); median weeks charted per fifth, with the quartiles. Source: `docs/analysis/release-cohorts/queries/d04_bins.sql`.

| List | Group | Fifth | Runs | Median weeks | Q1 to Q3 | One week only |
|---|---|---|---|---|---|---|
| Films (English) | new release | 1 | 101 | 1 | 1 to 2 | 61.4% |
| Films (English) | new release | 2 | 100 | 2 | 1 to 2 | 42.0% |
| Films (English) | new release | 3 | 100 | 2 | 2 to 3 | 18.0% |
| Films (English) | new release | 4 | 100 | 3 | 2 to 4 | 1.0% |
| Films (English) | new release | 5 | 100 | 4 | 3.75 to 6 | 0.0% |
| Films (English) | catalog | 1 | 93 | 1 | 1 to 2 | 69.9% |
| Films (English) | catalog | 2 | 91 | 1 | 1 to 2 | 54.9% |
| Films (English) | catalog | 3 | 93 | 1 | 1 to 2 | 57.0% |
| Films (English) | catalog | 4 | 91 | 1 | 1 to 2 | 54.9% |
| Films (English) | catalog | 5 | 91 | 2 | 1 to 3 | 35.2% |
| Films (Non-English) | new release | 1 | 186 | 1 | 1 to 2 | 68.8% |
| Films (Non-English) | new release | 2 | 192 | 2 | 1 to 2 | 47.9% |
| Films (Non-English) | new release | 3 | 181 | 2 | 2 to 2 | 21.5% |
| Films (Non-English) | new release | 4 | 184 | 3 | 2 to 3 | 1.6% |
| Films (Non-English) | new release | 5 | 184 | 4 | 3 to 5 | 0.5% |
| Films (Non-English) | catalog | 1 | 20 | 1 | 1 to 1 | 85.0% |
| Films (Non-English) | catalog | 2 | 22 | 1 | 1 to 2 | 68.2% |
| Films (Non-English) | catalog | 3 | 17 | 1 | 1 to 1 | 94.1% |
| Films (Non-English) | catalog | 4 | 19 | 1 | 1 to 2 | 52.6% |
| Films (Non-English) | catalog | 5 | 19 | 2 | 2 to 3 | 15.8% |
| TV (English) | new release | 1 | 88 | 1 | 1 to 2 | 72.7% |
| TV (English) | new release | 2 | 86 | 2 | 1 to 2 | 45.3% |
| TV (English) | new release | 3 | 87 | 2 | 1 to 3 | 31.0% |
| TV (English) | new release | 4 | 87 | 3 | 2 to 4 | 11.5% |
| TV (English) | new release | 5 | 86 | 5 | 3 to 6 | 3.5% |
| TV (English) | catalog | 1 | 14 | 1 | 1 to 2 | 57.1% |
| TV (English) | catalog | 2 | 13 | 3 | 1 to 5 | 38.5% |
| TV (English) | catalog | 3 | 14 | 1.5 | 1 to 3.5 | 50.0% |
| TV (English) | catalog | 4 | 13 | 2 | 2 to 3 | 23.1% |
| TV (English) | catalog | 5 | 13 | 4 | 2 to 7 | 23.1% |
| TV (Non-English) | new release | 1 | 116 | 2 | 1 to 3 | 37.1% |
| TV (Non-English) | new release | 2 | 114 | 2 | 1 to 3 | 29.8% |
| TV (Non-English) | new release | 3 | 112 | 2 | 1 to 3 | 27.7% |
| TV (Non-English) | new release | 4 | 114 | 3 | 2 to 4 | 9.6% |
| TV (Non-English) | new release | 5 | 114 | 4 | 3 to 5 | 4.4% |
| TV (Non-English) | catalog | 1 | 10 | 3.5 | 1.25 to 7.5 | 30.0% |
| TV (Non-English) | catalog | 2 | 10 | 2 | 2 to 2 | 20.0% |
| TV (Non-English) | catalog | 3 | 9 | 3 | 1 to 4 | 33.3% |
| TV (Non-English) | catalog | 4 | 9 | 2 | 2 to 3 | 11.1% |
| TV (Non-English) | catalog | 5 | 9 | 3 | 3 to 6 | 11.1% |

## Sensitivity

Report only. Both tables cover the runs D compares (new releases and catalog titles).

**The new-release boundary.** New release: the first charted week is in the IMDb start year only (catalog: 1 or more years after); in the start year or the year after (the main rule, as above); or up to 2 years after (catalog: 3 or more). Source: `docs/analysis/release-cohorts/queries/d05_sensitivity_definition.sql`.

|  | List | Runs, new / catalog | ρ new release | ρ catalog | Mean weeks, new / catalog | One week only, new / catalog |
|---|---|---|---|---|---|---|
| 1 same year | Films (English) | 408 / 552 | 0.750 | 0.258 | 3.11 / 2.22 | 20.1% / 52.7% |
| 1 same year | Films (Non-English) | 756 / 268 | 0.691 | 0.645 | 2.67 / 1.84 | 23.9% / 53.4% |
| 1 same year | TV (English) | 411 / 90 | 0.693 | 0.350 | 2.86 / 3.09 | 32.4% / 40.0% |
| 1 same year | TV (Non-English) | 541 / 76 | 0.387 | 0.242 | 3.37 / 4.32 | 21.6% / 22.4% |
| 2 main: gap 0 or 1 | Films (English) | 501 / 459 | 0.717 | 0.228 | 2.99 / 2.17 | 24.6% / 54.5% |
| 2 main: gap 0 or 1 | Films (Non-English) | 927 / 97 | 0.713 | 0.453 | 2.54 / 1.62 | 28.4% / 62.9% |
| 2 main: gap 0 or 1 | TV (English) | 434 / 67 | 0.680 | 0.336 | 2.83 / 3.31 | 32.9% / 38.8% |
| 2 main: gap 0 or 1 | TV (Non-English) | 570 / 47 | 0.391 | 0.064 | 3.42 / 4.23 | 21.8% / 21.3% |
| 3 up to 2 years | Films (English) | 547 / 413 | 0.697 | 0.232 | 2.92 / 2.17 | 27.2% / 54.2% |
| 3 up to 2 years | Films (Non-English) | 951 / 73 | 0.706 | 0.561 | 2.52 / 1.59 | 29.4% / 60.3% |
| 3 up to 2 years | TV (English) | 448 / 53 | 0.668 | 0.335 | 2.88 / 3.02 | 32.8% / 41.5% |
| 3 up to 2 years | TV (Non-English) | 587 / 30 | 0.390 | -0.043 | 3.39 / 5.30 | 22.1% / 13.3% |

**When the run first charted.** Before the week ending 2023-06-18, when the lists were ranked by hours, or from it, when they were ranked by views; a run that started before the switch and charted past it counts as before. Main rule. Source: `docs/analysis/release-cohorts/queries/d06_sensitivity_period.sql`.

|  | List | Runs, new / catalog | ρ new release | ρ catalog | Mean weeks, new / catalog | One week only, new / catalog |
|---|---|---|---|---|---|---|
| before 2023-06-18 | Films (English) | 200 / 202 | 0.684 | 0.197 | 3.02 / 2.80 | 21.0% / 43.1% |
| before 2023-06-18 | Films (Non-English) | 316 / 48 | 0.713 | 0.299 | 2.80 / 1.79 | 25.6% / 52.1% |
| before 2023-06-18 | TV (English) | 133 / 24 | 0.676 | 0.203 | 3.11 / 4.50 | 33.8% / 33.3% |
| before 2023-06-18 | TV (Non-English) | 170 / 22 | 0.390 | -0.149 | 3.98 / 5.82 | 26.5% / 13.6% |
| from 2023-06-18 | Films (English) | 301 / 257 | 0.738 | 0.260 | 2.97 / 1.68 | 26.9% / 63.4% |
| from 2023-06-18 | Films (Non-English) | 611 / 49 | 0.707 | 0.623 | 2.41 / 1.45 | 29.8% / 73.5% |
| from 2023-06-18 | TV (English) | 301 / 43 | 0.707 | 0.397 | 2.71 / 2.65 | 32.6% / 41.9% |
| from 2023-06-18 | TV (Non-English) | 400 / 25 | 0.395 | 0.335 | 3.19 / 2.84 | 19.8% / 28.0% |

## Conclusion: new releases against catalog titles

I predicted that a title's first charted week would predict staying power more strongly for new releases than for catalog titles. That held in all four lists. Spearman ρ between first-charted-week hours and weeks charted was 0.72 and 0.71 for new-release films against 0.23 and 0.45 for catalog films, 0.68 against 0.34 for English TV, and 0.39 against 0.06 for non-English TV. For non-English films the gap is smaller and less stable: across the sensitivity checks, catalog ρ ranges from 0.30 to 0.65 against 0.69 to 0.71 for new releases.

I also predicted that catalog titles would stay on the chart for fewer weeks. That held for films: catalog films stayed a median of 1 week against 2 for new releases, and 54% and 63% of them charted for one week only, against 25% and 28%. Even the catalog films with the biggest first charted weeks stayed a median of 2 weeks, half as long as the biggest new releases (4 weeks), though their first weeks were much smaller (about 10.6M to 42.8M hours against 33.1M to 148.7M for English films), and 16% to 35% of them left after one week. For TV, the prediction is not supported: catalog first seasons had the same median (2 weeks) as new releases. Their higher mean (3.31 and 4.23 against 2.83 and 3.42) does not hold for runs that first charted from the week ending 2023-06-18, and the groups are small (67 and 47 runs).

What I would tell a content team: a big first charted week says much less about a catalog film than about a new release, so judge the two separately.

Limits: 3,102 of 4,069 runs could be used; the rest had no IMDb match or start year, or were later TV seasons. Release year is known only to the year, and "catalog" includes older Netflix originals, not only licensed titles. A few later TV seasons are named in forms the rule doesn't catch (at most 3 of 67 and 7 of 47 catalog TV runs). The quintiles split each group by its own hours, so the fifths cover different hour ranges. There are no significance tests; these are correlations, not causes.
