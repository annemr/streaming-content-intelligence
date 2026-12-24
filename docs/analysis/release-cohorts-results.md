# New releases against catalog titles: results

**Summary.**
- **Question:** does a run's first charted week predict its weeks charted as well for catalog titles as for new releases?
- **Runs:** 3,100 of 4,056 included runs are usable: 2,431 new releases and 669 catalog titles.
- **Method:** the staying-power runs, split by the year of the first charted week against the IMDb start year. Aggregates only; no per-title IMDb value is saved.
- **Predictions:** written before any query, in `docs/analysis/release-cohorts-predictions.md`.
- **Status:** computed results, then the conclusion in the last section.

data: Netflix global Top 10, weeks ending 2021-07-04 to 2026-12-06; run: 2026-12-24.

## Groups

The runs are the staying-power analysis's included runs (not cut off by the start or end of the data, not one of the 6 merged-work titles). A run's first charted week is its first week in the global Top 10, which may come long after the title's release. Each run gets one group, in this order:

1. **Unmatched:** the title has no IMDb match, or its match has no start year.
2. **Later TV season:** a TV run whose Netflix season title, after the show title (the whole season title when it does not start with the show title), holds "Season N", "Part N", "Volume N" or "Chapter N" with N of 2 or more, or is the show title followed by a number of 2 or more (as in "Stranger Things 4"). A number that is part of the show title itself (as in "The 100") does not count, and "Part 1", "Volume 1" and the like stay first seasons. IMDb's start year is the year the series began, so it says nothing about when a later season was new.
3. **Before start:** the first charted week is in a year before the IMDb start year.
4. **New release:** the first charted week is in the IMDb start year or the year after.
5. **Catalog:** 2 or more years after the IMDb start year.

Films, and TV runs that are not later seasons, go through steps 3 to 5. Only new releases and catalog titles are compared.

Source: `docs/analysis/release-cohorts/queries/d01_population.sql`.

| List | Runs | Unmatched | Later TV season | Before start | New release | Catalog | Usable |
|---|---|---|---|---|---|---|---|
| Films (English) | 1,108 | 148 | 0 | 0 | 501 | 459 | 960 |
| Films (Non-English) | 1,155 | 133 | 0 | 0 | 926 | 96 | 1,022 |
| TV (English) | 965 | 236 | 228 | 0 | 434 | 67 | 501 |
| TV (Non-English) | 828 | 48 | 163 | 0 | 570 | 47 | 617 |
| **All** | 4,056 | 565 | 391 | 0 | 2,431 | 669 | 3,100 |

## Classification fix: later TV seasons

The first version of this analysis counted a TV run as a later season only when its Netflix season title ended in ": Season N". Netflix also names later seasons "Part N", "Volume N", "Chapter N", or the show title followed by a number, so those runs were split into new releases and catalog titles as if they were first seasons. The rule above fixes that: 25 TV runs move to later seasons. Old against new (source: `docs/analysis/release-cohorts/results/d01_population_before_fix.txt` against `docs/analysis/release-cohorts/results/d01_population.txt`):

| List | Later TV season | New release | Catalog | Usable |
|---|---|---|---|---|
| Films (English) | 0 → 0 | 501 → 501 | 459 → 459 | 960 → 960 |
| Films (Non-English) | 0 → 0 | 926 → 926 | 96 → 96 | 1,022 → 1,022 |
| TV (English) | 213 → 228 | 436 → 434 | 80 → 67 | 516 → 501 |
| TV (Non-English) | 153 → 163 | 571 → 570 | 56 → 47 | 627 → 617 |

## First charted week against weeks charted

Spearman ρ between hours in the first charted week and weeks charted, per list and group (average ranks for ties). Source: `docs/analysis/release-cohorts/queries/d03_spearman.sql`.

| List | Group | Runs | Spearman ρ |
|---|---|---|---|
| Films (English) | new release | 501 | 0.717 |
| Films (English) | catalog | 459 | 0.228 |
| Films (Non-English) | new release | 926 | 0.713 |
| Films (Non-English) | catalog | 96 | 0.442 |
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
| Films (Non-English) | new release | 926 | 2.54 | 1 | 2 | 3 | 28.4% |
| Films (Non-English) | catalog | 96 | 1.61 | 1 | 1 | 2 | 63.5% |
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
| Films (Non-English) | new release | 3 | 180 | 2 | 2 to 2 | 21.7% |
| Films (Non-English) | new release | 4 | 184 | 3 | 2 to 3 | 1.6% |
| Films (Non-English) | new release | 5 | 184 | 4 | 3 to 5 | 0.5% |
| Films (Non-English) | catalog | 1 | 20 | 1 | 1 to 1 | 85.0% |
| Films (Non-English) | catalog | 2 | 22 | 1 | 1 to 2 | 68.2% |
| Films (Non-English) | catalog | 3 | 16 | 1 | 1 to 1 | 93.8% |
| Films (Non-English) | catalog | 4 | 19 | 1 | 1 to 2 | 52.6% |
| Films (Non-English) | catalog | 5 | 19 | 2 | 2 to 3 | 21.1% |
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

## Conclusion: new releases against catalog titles

I predicted that a title's first charted week would predict staying power more strongly for new releases than for catalog titles. That held in all four lists. Spearman ρ between first-charted-week hours and weeks charted was 0.72 and 0.71 for new-release films against 0.23 and 0.44 for catalog films, 0.68 against 0.34 for English TV, and 0.39 against 0.06 for non-English TV.

I also predicted that catalog titles would stay on the chart for fewer weeks. That held for films: catalog films stayed a median of 1 week against 2 for new releases, and 54% and 64% of them charted for one week only, against 25% and 28%. Even the catalog films with the biggest first charted weeks stayed a median of 2 weeks, half as long as the biggest new releases (4 weeks), though their first weeks were much smaller (about 10.6M to 42.8M hours against 33.1M to 148.7M for English films), and 21% to 35% of them left after one week. For TV, the prediction is not supported: catalog first seasons had the same median (2 weeks) as new releases and a higher mean (3.31 and 4.23 against 2.83 and 3.42), though these groups are small (67 and 47 runs). In English TV, catalog seasons did chart for one week only more often (39% against 33%).

What I would tell a content team: a big first charted week says much less about a catalog film than about a new release, so judge the two separately.

Limits: 3,100 of 4,056 runs could be used; the rest had no IMDb match or start year, or were later TV seasons. Release year is known only to the year, and "catalog" includes older Netflix originals, not only licensed titles. A few later TV seasons are named in forms the rule doesn't catch (at most 3 of 67 and 7 of 47 catalog TV runs). The quintiles split each group by its own hours, so the fifths cover different hour ranges. There are no significance tests; these are correlations, not causes.
