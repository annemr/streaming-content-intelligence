# Staying power: results

**Summary.**
- **Status:** computed results, then the conclusion in the last section. Every section before it is numbers only.
- **Predictions:** written on 2026-12-14, before the analysis ran (`docs/analysis/staying-power-predictions.md`).
- **Population:** 4,069 runs included, of 4,149. 80 censored and 0 merged-work runs are excluded.
- **Sections:** Q1 staying power vs first-charted-week hours; Q2 how the metric changes the ranking; survivor-bias handling; weeks charted per list (prediction 3); runs with a half-life and one-week runs; sensitivity; checks; open items; conclusion.
- **Reproduce:** `uv run python -m analysis.staying_power` (queries), `uv run python -m analysis.staying_power_check` (independent recomputation: all numbers match, `check-python.txt`), `uv run python -m analysis.staying_power_figures`, `uv run python -m analysis.staying_power_report` (this file).

## Provenance

- **Run:** 2026-12-31.
- **Data:** global Top 10 from 2021-07-04 to 2026-12-06, 284 weeks, 11,360 rows (`docs/analysis/staying-power/queries/x05_window.sql`). This includes the week the weekly refresh added.
- **Pinned:** every query reads only `iceberg.analysis_pinned`, a one-time copy of the inputs with an Iceberg tag on every table, so a later refresh cannot change these numbers (`analysis/pinned.py`).
- **Queries:** one file per table in `docs/analysis/staying-power/queries/`. Each reads `runs` (`runs.sql`) and `included` (runs neither censored nor merged-work).
- **Outputs:** `docs/analysis/staying-power/results/<query>.txt`, each with its query file, data window and run date in its header.
- **Definitions** (choices a to d in `docs/analysis/staying-power-predictions.md`):
  - **Runs:** a run is one (title, season) in one Netflix list.
  - **Staying power:** weeks charted (metric 2) is the main measure; half-life (metric 3; statuses reached and dropout only) is second.
  - **Correlations:** Spearman uses average ranks for ties.
  - **Top 10:** competition rank ≤ 10, so ties at rank 10 can make a set larger than 10.
  - **Quartiles:** linear interpolation.

## Population and exclusions

Source: `docs/analysis/staying-power/queries/q01_population.sql`, `q02_merged_runs.sql`.

| List | Runs | Censored | Merged-work | Included |
|---|---|---|---|---|
| Films (English) | 1132 | 20 | 0 | 1112 |
| Films (Non-English) | 1183 | 20 | 0 | 1163 |
| TV (English) | 986 | 20 | 0 | 966 |
| TV (Non-English) | 848 | 20 | 0 | 828 |
| All | 4149 | 80 | 0 | 4069 |

Merged-work runs excluded: none. A name that covers two works is split into two runs where Netflix's running count restarts at 1 (`docs/metrics.md`, "Works").

## Q1. Staying power vs first-charted-week hours

Source: `docs/analysis/staying-power/queries/q03_q1_spearman.sql`, `q04_q1_kendall.sql`. Included runs. Half-life: runs with status reached or dropout.

| List | n (weeks) | Spearman ρ, weeks charted | Kendall τb, weeks charted | n (half-life) | Spearman ρ, half-life | Kendall τb, half-life |
|---|---|---|---|---|---|---|
| Films (English) | 1112 | 0.559 | 0.437 | 468 | -0.181 | -0.124 |
| Films (Non-English) | 1163 | 0.705 | 0.567 | 623 | -0.181 | -0.126 |
| TV (English) | 966 | 0.699 | 0.561 | 397 | -0.137 | -0.094 |
| TV (Non-English) | 828 | 0.405 | 0.310 | 398 | -0.117 | -0.076 |

### Weeks charted by quintile of first-charted-week hours

Source: `docs/analysis/staying-power/queries/q05_q1_bins.sql`. Bin 1 = lowest first-charted-week hours; tied hours share a bin. Figure 2.

| List | Bin | n | First-charted-week hours | Weeks 25th | Weeks median | Weeks 75th |
|---|---|---|---|---|---|---|
| Films (English) | 1 | 224 | 2.60M to 5.90M | 1 | 1 | 2 |
| Films (English) | 2 | 225 | 5.91M to 7.80M | 1 | 1 | 2 |
| Films (English) | 3 | 220 | 7.82M to 10.60M | 1 | 1 | 2 |
| Films (English) | 4 | 221 | 10.63M to 18.88M | 1 | 2 | 3 |
| Films (English) | 5 | 222 | 19.00M to 148.72M | 3 | 4 | 5 |
| Films (Non-English) | 1 | 245 | 0.70M to 2.30M | 1 | 1 | 2 |
| Films (Non-English) | 2 | 222 | 2.36M to 3.37M | 1 | 1 | 2 |
| Films (Non-English) | 3 | 233 | 3.39M to 5.50M | 1 | 2 | 2 |
| Films (Non-English) | 4 | 232 | 5.60M to 10.30M | 2 | 2 | 3 |
| Films (Non-English) | 5 | 231 | 10.32M to 75.86M | 3 | 4 | 5 |
| TV (English) | 1 | 202 | 0.90M to 6.60M | 1 | 1 | 1 |
| TV (English) | 2 | 186 | 6.70M to 13.20M | 1 | 1 | 2 |
| TV (English) | 3 | 192 | 13.22M to 20.25M | 1 | 2 | 3 |
| TV (English) | 4 | 193 | 20.28M to 35.30M | 2 | 3 | 4 |
| TV (English) | 5 | 193 | 35.37M to 341.23M | 4 | 5 | 6 |
| TV (Non-English) | 1 | 171 | 0.80M to 6.70M | 1 | 2 | 3 |
| TV (Non-English) | 2 | 161 | 6.73M to 9.80M | 1 | 2 | 3 |
| TV (Non-English) | 3 | 166 | 9.82M to 13.80M | 1 | 2 | 3 |
| TV (Non-English) | 4 | 166 | 13.90M to 21.90M | 2 | 3 | 4 |
| TV (Non-English) | 5 | 164 | 22.06M to 487.60M | 3 | 4 | 5 |

Figure 1 (`docs/analysis/staying-power/figures/fig1_scatter_week_one_vs_weeks.svg`): one dot per included run. The 5 runs with the most weeks charted are labelled.

Figure 2: `docs/analysis/staying-power/figures/fig2_weeks_by_quintile.svg`.

## Q2. How the choice of metric changes the ranking

Source: `docs/analysis/staying-power/queries/q06_metric_pairs.sql`. Over the included runs that have both metrics. First-charted-week views exist only for runs whose first week is from 2023-06-18 (metric 1). Figure 3: `docs/analysis/staying-power/figures/fig3_spearman_matrix.svg`.

### Spearman ρ between metrics

| Metric A | Metric B | Films (English) | Films (Non-English) | TV (English) | TV (Non-English) |
|---|---|---|---|---|---|
| First-charted-week hours | Weeks charted | 0.559 (n 1112) | 0.705 (n 1163) | 0.699 (n 966) | 0.405 (n 828) |
| First-charted-week hours | Half-life | -0.181 (n 468) | -0.181 (n 623) | -0.137 (n 397) | -0.117 (n 398) |
| First-charted-week hours | Peak hours | 0.921 (n 1112) | 0.950 (n 1163) | 0.961 (n 966) | 0.846 (n 828) |
| First-charted-week hours | Total hours | 0.810 (n 1112) | 0.912 (n 1163) | 0.913 (n 966) | 0.707 (n 828) |
| First-charted-week hours | Country reach | 0.652 (n 1112) | 0.802 (n 1163) | 0.747 (n 966) | 0.615 (n 828) |
| First-charted-week hours | First-charted-week views | 0.940 (n 668) | 0.962 (n 757) | 0.709 (n 663) | 0.710 (n 573) |
| Weeks charted | Half-life | -0.118 (n 468) | -0.364 (n 623) | 0.023 (n 397) | 0.045 (n 398) |
| Weeks charted | Peak hours | 0.721 (n 1112) | 0.810 (n 1163) | 0.784 (n 966) | 0.684 (n 828) |
| Weeks charted | Total hours | 0.911 (n 1112) | 0.908 (n 1163) | 0.901 (n 966) | 0.881 (n 828) |
| Weeks charted | Country reach | 0.643 (n 1112) | 0.728 (n 1163) | 0.779 (n 966) | 0.648 (n 828) |
| Weeks charted | First-charted-week views | 0.610 (n 668) | 0.705 (n 757) | 0.626 (n 663) | 0.593 (n 573) |
| Half-life | Peak hours | -0.302 (n 468) | -0.369 (n 623) | -0.167 (n 397) | -0.140 (n 398) |
| Half-life | Total hours | -0.195 (n 468) | -0.333 (n 623) | -0.062 (n 397) | 0.007 (n 398) |
| Half-life | Country reach | -0.236 (n 468) | -0.325 (n 623) | -0.152 (n 397) | -0.263 (n 398) |
| Half-life | First-charted-week views | -0.239 (n 261) | -0.171 (n 385) | -0.182 (n 256) | -0.092 (n 276) |
| Peak hours | Total hours | 0.930 (n 1112) | 0.974 (n 1163) | 0.968 (n 966) | 0.927 (n 828) |
| Peak hours | Country reach | 0.729 (n 1112) | 0.850 (n 1163) | 0.798 (n 966) | 0.729 (n 828) |
| Peak hours | First-charted-week views | 0.878 (n 668) | 0.918 (n 757) | 0.675 (n 663) | 0.639 (n 573) |
| Total hours | Country reach | 0.736 (n 1112) | 0.842 (n 1163) | 0.819 (n 966) | 0.722 (n 828) |
| Total hours | First-charted-week views | 0.809 (n 668) | 0.883 (n 757) | 0.674 (n 663) | 0.661 (n 573) |
| Country reach | First-charted-week views | 0.622 (n 668) | 0.803 (n 757) | 0.713 (n 663) | 0.742 (n 573) |

### Top-10 overlap

Each cell: runs in both top-10 sets / size of A's set / size of B's set. A set is larger than 10 when runs tie at rank 10. The half-life values in each top-10 set are listed by `docs/analysis/staying-power/queries/q11_half_life_top.sql`. In Films (Non-English), 122 runs share a half-life of 2 at rank 4, so its half-life top-10 set has 125 runs.

| Metric A | Metric B | Films (English) | Films (Non-English) | TV (English) | TV (Non-English) |
|---|---|---|---|---|---|
| First-charted-week hours | Weeks charted | 1 / 10 / 10 | 6 / 10 / 10 | 3 / 10 / 10 | 0 / 10 / 10 |
| First-charted-week hours | Half-life | 0 / 10 / 10 | 0 / 10 / 125 | 0 / 10 / 10 | 0 / 10 / 10 |
| First-charted-week hours | Peak hours | 5 / 10 / 10 | 8 / 10 / 10 | 8 / 10 / 10 | 6 / 10 / 10 |
| First-charted-week hours | Total hours | 7 / 10 / 10 | 7 / 10 / 10 | 6 / 10 / 10 | 5 / 10 / 10 |
| First-charted-week hours | Country reach | 4 / 10 / 17 | 8 / 10 / 18 | 5 / 10 / 24 | 6 / 10 / 15 |
| First-charted-week hours | First-charted-week views | 8 / 10 / 10 | 9 / 10 / 10 | 6 / 10 / 10 | 6 / 10 / 10 |
| Weeks charted | Half-life | 4 / 12 / 10 | 0 / 10 / 125 | 2 / 11 / 10 | 2 / 10 / 10 |
| Weeks charted | Peak hours | 1 / 10 / 10 | 6 / 10 / 10 | 3 / 10 / 10 | 1 / 10 / 10 |
| Weeks charted | Total hours | 2 / 10 / 10 | 8 / 10 / 10 | 5 / 10 / 10 | 4 / 10 / 10 |
| Weeks charted | Country reach | 1 / 10 / 17 | 7 / 10 / 18 | 5 / 10 / 24 | 1 / 10 / 15 |
| Weeks charted | First-charted-week views | 5 / 16 / 10 | 5 / 10 / 10 | 5 / 11 / 10 | 1 / 12 / 10 |
| Half-life | Peak hours | 0 / 10 / 10 | 0 / 125 / 10 | 0 / 10 / 10 | 0 / 10 / 10 |
| Half-life | Total hours | 1 / 10 / 10 | 0 / 125 / 10 | 0 / 10 / 10 | 1 / 10 / 10 |
| Half-life | Country reach | 0 / 10 / 17 | 0 / 125 / 18 | 0 / 10 / 23 | 0 / 10 / 15 |
| Half-life | First-charted-week views | 0 / 61 / 10 | 0 / 74 / 10 | 0 / 10 / 10 | 0 / 62 / 10 |
| Peak hours | Total hours | 7 / 10 / 10 | 8 / 10 / 10 | 8 / 10 / 10 | 7 / 10 / 10 |
| Peak hours | Country reach | 2 / 10 / 17 | 10 / 10 / 18 | 5 / 10 / 24 | 8 / 10 / 15 |
| Peak hours | First-charted-week views | 6 / 10 / 10 | 6 / 10 / 10 | 8 / 10 / 10 | 4 / 10 / 10 |
| Total hours | Country reach | 2 / 10 / 17 | 9 / 10 / 18 | 7 / 10 / 24 | 7 / 10 / 15 |
| Total hours | First-charted-week views | 5 / 10 / 10 | 6 / 10 / 10 | 7 / 10 / 10 | 3 / 10 / 10 |
| Country reach | First-charted-week views | 10 / 46 / 10 | 6 / 12 / 10 | 7 / 24 / 10 | 6 / 10 / 10 |

## Survivor-bias handling

- **Selection.** Only titles that reached a global Top 10 are in the data. This is stated, not corrected.
- **Censoring.** Runs charting in the first week (2021-07-04) or the last week (2026-12-06) of the data window are excluded from every table except the sensitivity table below. Their weeks charted is a lower bound.
- **Works sharing a name.** Split into separate runs where Netflix's running count restarts at 1, so no title is excluded for it (`docs/limitations.md`).

### Sensitivity: Q1 with censored runs included

Source: `docs/analysis/staying-power/queries/q08_sensitivity_censored.sql`. Weeks charted.

| List | n | Spearman ρ | Kendall τb | Main result ρ / τb (Q1) |
|---|---|---|---|---|
| Films (English) | 1132 | 0.553 | 0.431 | 0.559 / 0.437 |
| Films (Non-English) | 1183 | 0.701 | 0.563 | 0.705 / 0.567 |
| TV (English) | 986 | 0.693 | 0.555 | 0.699 / 0.561 |
| TV (Non-English) | 848 | 0.413 | 0.315 | 0.405 / 0.310 |

### Half-life status of the included runs

Source: `docs/analysis/staying-power/queries/q07_half_life_status.sql`.

| List | reached | dropout | dropout_unknown | too_few_weeks | Total |
|---|---|---|---|---|---|
| Films (English) | 311 | 157 | 187 | 457 | 1112 |
| Films (Non-English) | 415 | 208 | 152 | 388 | 1163 |
| TV (English) | 317 | 80 | 191 | 378 | 966 |
| TV (Non-English) | 290 | 108 | 236 | 194 | 828 |

### First-charted-week hours of runs with and without a half-life

Source: `docs/analysis/staying-power/queries/q09_half_life_subset.sql`. With = reached or dropout; without = too_few_weeks or dropout_unknown.

| List | Has half-life | n | Hours 25th | Hours median | Hours 75th |
|---|---|---|---|---|---|
| Films (English) | no | 644 | 5.64M | 7.10M | 9.20M |
| Films (English) | yes | 468 | 11.20M | 17.86M | 30.90M |
| Films (Non-English) | no | 540 | 2.00M | 2.50M | 3.40M |
| Films (Non-English) | yes | 623 | 4.95M | 7.80M | 12.70M |
| TV (English) | no | 569 | 5.60M | 11.00M | 17.00M |
| TV (English) | yes | 397 | 20.50M | 32.30M | 55.90M |
| TV (Non-English) | no | 430 | 5.03M | 8.20M | 11.49M |
| TV (Non-English) | yes | 398 | 12.02M | 17.72M | 28.00M |

## Weeks charted per list (prediction 3)

Source: `docs/analysis/staying-power/queries/q10_weeks_by_list.sql`. Included runs. Figure 4: `docs/analysis/staying-power/figures/fig4_weeks_by_list.svg`.

| List | n | Mean | 25th | Median | 75th |
|---|---|---|---|---|---|
| Films (English) | 1112 | 2.50 | 1 | 2 | 3 |
| Films (Non-English) | 1163 | 2.40 | 1 | 2 | 3 |
| TV (English) | 966 | 2.85 | 1 | 2 | 4 |
| TV (Non-English) | 828 | 3.35 | 2 | 2 | 4 |

## Runs with a half-life, and one-week runs

Source: `docs/analysis/staying-power/queries/q12_conclusion_shares.sql` (added for the conclusion). Included runs; a half-life means status reached or dropout, as in Q1.

| List | n | With a half-life | Share | One-week runs | Share |
|---|---|---|---|---|---|
| Films (English) | 1112 | 468 | 42.1% | 457 | 41.1% |
| Films (Non-English) | 1163 | 623 | 53.6% | 388 | 33.4% |
| TV (English) | 966 | 397 | 41.1% | 378 | 39.1% |
| TV (Non-English) | 828 | 398 | 48.1% | 194 | 23.4% |

## Sensitivity

Report only. Q1 split by when the run first charted: before the week ending 2023-06-18, when the lists were ranked by hours, or from it, when they were ranked by views. A run that started before the switch and charted past it counts as before. Sources: `docs/analysis/staying-power/queries/q13_sensitivity_period_spearman.sql`, `docs/analysis/staying-power/queries/q14_sensitivity_period_bins.sql` (fifths within each side and list, as in Q1).

| First charted | List | Runs | ρ weeks charted | Runs with a half-life | ρ half-life | Median weeks, bottom fifth | Median weeks, top fifth |
|---|---|---|---|---|---|---|---|
| before 2023-06-18 | Films (English) | 444 | 0.465 | 207 | -0.134 | 1 | 4 |
| before 2023-06-18 | Films (Non-English) | 406 | 0.681 | 238 | -0.222 | 1 | 4 |
| before 2023-06-18 | TV (English) | 303 | 0.665 | 141 | -0.197 | 1 | 5 |
| before 2023-06-18 | TV (Non-English) | 255 | 0.345 | 122 | -0.157 | 2 | 5 |
| from 2023-06-18 | Films (English) | 668 | 0.602 | 261 | -0.228 | 1 | 4 |
| from 2023-06-18 | Films (Non-English) | 757 | 0.717 | 385 | -0.152 | 1 | 4 |
| from 2023-06-18 | TV (English) | 663 | 0.704 | 256 | -0.124 | 1 | 5 |
| from 2023-06-18 | TV (Non-English) | 573 | 0.419 | 276 | -0.118 | 2 | 4 |

## Checks

- **Golden test:** every query reproduces hand-derived values on a hand-built table (`tests/integration/golden_staying_power.py`). 15 of 15 broken variants fail it (`docs/analysis/staying-power/results/golden_mutants.txt`). The golden cases were hand-checked, with an independent check of every expected value.
- **Independent recomputation:** every number in the tables above was recomputed in plain Python from the per-run export. All match to 1e-9 (`docs/analysis/staying-power/results/check-python.txt`).
- **Population:** checked by a separate query straight from the fact table (`docs/analysis/staying-power/queries/x01_independent_base.sql`): runs, censored, merged-work and included counts; over the included runs, the sums of first-charted-week hours, weeks charted, peak hours, total hours and country reach, the count of first-charted-week views, the half-life status counts and the half-life sum. They match.

## Open items

1. **Names that covered two works (corrected 2026-12-31).**
   - Seven names each covered two works. They are now split where Netflix's running count restarts at 1, and every result above is on the split runs (`docs/analysis/merged-works-correction.md`).
   - Check: rows where Netflix's running count differs from the recomputed one: 0 (`docs/analysis/staying-power/queries/x02_merged_names.sql`).
   - "The Reunion" (TV English) charted in the weeks 2026-03-15, 2026-08-30; Netflix's running count: 1, 1. It is now 2 runs, of 1 and 1 weeks charted (`docs/analysis/staying-power/queries/x07_reunion_rows.sql`).
2. **Past weeks differ between two downloads of Netflix's Top 10 file.**
   - Weeks up to 2026-11-29, compared between the earlier load and the one the weekly refresh added: 22 rows are only in the later load (Films (Non-English) 1; TV (English) 21), and 22 only in the earlier one (`docs/analysis/staying-power/queries/x06_load_diff.sql`).
   - Staging reads the latest load. An earlier measurement, on the metric build's data, found 11 running-count differences; after the split there are 0.
   - **Not done:** reconciling past weeks across downloads is future work (`docs/limitations.md`).

## Conclusion

I predicted that a big first charted week tells you nothing about how long a title lasts. I was wrong. In all four Netflix lists, the runs with the biggest first charted week stay in the Top 10 far longer: a median of 4 to 5 weeks for the top fifth by hours in that week, against 1 to 2 weeks for the bottom fifth. Part of my reasoning holds, though. Half-life falls slightly as hours in the first charted week rise (Spearman ρ −0.12 to −0.18), so big launches lose a slightly larger share of their viewing each week, yet they still last longer. "Burn hot, fade fast" describes the shape of the curve, not its length. A likely reason, not tested here, is that big launches start far enough above the rest of the chart to stay on it while they fade.

My second prediction, that the choice of metric changes the top 10 a lot, holds for staying power but not for size. Hours in the first charted week, peak hours and total hours mostly agree on which runs are biggest. Half-life does not: its top set (10 runs, or more where values tie) shares at most one run with any volume metric, in every list. A big launch and a durable title are different kinds of success.

My third prediction, that English titles stay longer, is not supported, but this data can't test it cleanly. Each language has its own list, ranked separately, so weeks charted aren't directly comparable across lists. The average is higher for non-English TV seasons (3.35 weeks against 2.85 for English), but the medians (2) and 75th percentiles (4) are the same; the difference comes from fewer one-week runs. For films the two are level. Within its own list, non-English TV has the weakest link between launch size and weeks charted (0.41, against 0.56 to 0.70 elsewhere). One possible explanation, not measured here, is slower word of mouth across countries.

What I would tell a content team: don't judge a title by its first charted week alone. Report launch size and decay together, because they measure different things.

Limits: this covers only titles that reached a global Top 10. A run is one season in one list, so a series with several seasons counts more than once. About half the runs have a half-life (41% to 54% per list), and in every list those runs had higher median hours in their first charted week than the rest. A run's first charted week is its first week in the global Top 10, which may come long after the title's release. These are correlations, not causes.
