# Metrics

**Summary.**
- **Status:** definitions fixed on 2026-12-13, together with a hand review of the golden rows (`tests/integration/golden_metrics.py`).
- **Metrics:** runtime-normalized views, weeks charted, decay half-life, country reach, catalog share (by title and by content type).
- **Semantic layer:** DataJunction core, with join links only. Each metric equals hand-written SQL on 3 cuts.
- **Facts:** the data facts below come from read-only queries on the full data, run on 2026-12-12.

## Shared facts (full data, schema `analytics`, 2026-12-13)
- **Global Top 10 weeks.**
  - `fct_title_week_global` has 283 weeks, 2021-07-04 to 2026-11-29: 4 categories × 10 ranks = 11,320 rows.
  - It holds 4,130 distinct (title, season) runs.
- **Views.**
  - Netflix's own `weekly_views` and the `runtime_hours` behind it exist only from 2023-06-18: 181 of 283 weeks, 1,810 of 2,830 rows per category.
  - Earlier weeks have hours only.
- **Zero runtime.** 175 rows (49 titles, all TV) have `runtime_hours = 0`.
- **Views vs hours / runtime.** In 207 rows, `weekly_views` differs from `weekly_hours_viewed / runtime_hours` (rounded to 100,000) by more than 100,000.
- **Ties.** Within a (week, category):
  - 212 groups of rows share the same `weekly_hours_viewed`;
  - 652 groups share the same `weekly_views`.
  - Ranks are always distinct (grain test).
- **Censoring.** Of the 4,130 runs:
  - 40 were already charting in the first week;
  - 40 are still charting in the last week;
  - 1,440 charted for one week only;
  - 435 have gaps (they left and came back).
- **Country lists.**
  - `fct_title_week_country_rank` covers 94 countries over 283 weeks (527,080 rows). At least 93 countries are present in every week.
  - 31 global runs never appear in any country list.
  - 10,099 (title, season) pairs appear only in country lists, never in the global Top 10.
- **What We Watched.** `fct_title_halfyear` has 7 half-year reports, 2023H1 to 2026H1, of 15,563 to 18,214 rows each.
  - 2023H1 has no runtime and no views.
  - From 2023H2, 171 to 310 rows per report have `runtime_flagged`, and some have no runtime.
- **Zero runtime with views.** All 175 zero-runtime rows carry a published `weekly_views` (none is 0). Metric 1 keeps those views and sets `runtime_missing`.
- **Every runtime has views, and every view has a runtime:** no row has `runtime_hours` without `weekly_views`, or the reverse.
- **No content type in 2023H1.** `fct_title_halfyear` has no content type for any row of 2023H1 (18,214 rows). No other report has a null content type.
- **Netflix's running count.** Netflix's `cumulative_weeks_in_top_10` differs from the count recomputed from the rows (row number by week within a title and season) in 11 rows.

## Shared rules
- **Lists.** Every metric is computed per Netflix list (category: Films or TV, English or Non-English), never across lists.
- **Works.** Decided 2026-12-31. A run key (title, content type, language group, season) can hold two works with the same title. In the global Top 10, a new work starts in a week where Netflix's `cumulative_weeks_in_top_10` is 1 and the key charted in an earlier week; work 1 keeps the season key, a later work gets its own (`work_season_key`, `dbt/macros/marts.sql`), and `work_number` says which. In the country lists, each country's weeks of a key split into stretches where that country's count is 1 (in one week, a row whose count goes on comes before a row at 1). A stretch goes to the global work that most recently started by the stretch's first week. A stretch that starts before any global work of that name has started goes to work 1. If that work already owns an earlier stretch in the same country, the stretch is a country-only work: `work_number` NULL, its own season key, part of no global run. A key that never charted globally keeps its key. Golden rows: `tests/integration/golden_metrics.py`, case 8.
- **Week.** Monday to Sunday, ending `week_end`.
- **Data window.** The first and last weeks of the global Top 10 in the data: today 2021-07-04 and 2026-11-29.
- **Ranks.**
  - Netflix's lists keep Netflix's published rank (`weekly_rank`).
  - Rankings by our own metrics use competition rank: equal values share a rank, and the next rank is skipped (1, 2, 2, 4). Null values are not ranked.

## 1. Runtime-normalized views
| Choice | Rule |
|---|---|
| Source of the number | Netflix's `weekly_views` as published |
| Weeks before 2023-06-18 | excluded: the metric starts with the week ending 2023-06-18 |
| Missing or zero runtime | Published views are kept. Rows with runtime 0 or null are flagged `runtime_missing`. |
| `runtime_flagged` WWW rows | shown, but marked |
| Rounding | Netflix's rounding (nearest 100,000), as published |
| Grain | per (title, season, week) |

**Definition.**
- **Grain.** One value per row of `fct_title_week_global` with `week_end >= 2023-06-18`, that is, per (week, list, rank), which is one (title, season) in one week.
- **Value.** `weekly_views` as published. It is null only when `weekly_views` is null.
- **Flag.** `runtime_missing` is true when `runtime_hours` is 0 or null.
- **Rank.** `views_rank` is the competition rank of the value within (week, list), over non-null values only.
- **Before 2023-06-18.** Weeks before 2023-06-18 have no row.
- **Flagged runtimes.** Where a What We Watched runtime is shown beside the metric, a row with `runtime_flagged = true` is shown with a mark. At this grain the metric itself does not read What We Watched.

## 2. Weeks charted
| Choice | Rule |
|---|---|
| Which list | global Top 10 only |
| Unit | (title, season) run |
| Which weeks count | all weeks charted, gaps included |
| Netflix's `cumulative_weeks_in_top_10` | recomputed from the rows, with a test comparing it with Netflix's field and listing the differences |
| Censoring | counted as is, and flagged |

**Definition.**
- **Grain.** One row per (title_key, season_key) in `fct_title_week_global`.
- **Value.** `weeks_charted` is the number of distinct weeks the run is in the global Top 10, with gaps included: weeks off the chart in between are not counted, but the weeks on either side are.
- **Flags.**
  - `charting_in_first_week`: the run is in the list in the first week of the data window.
  - `charting_in_last_week`: the run is in the list in the last week of the data window.
- **Running count.**
  - `cumulative_weeks_recomputed`: per row, the number of weeks the run has charted up to and including that week.
  - A test lists every row where it differs from Netflix's `cumulative_weeks_in_top_10` (11 rows today). The metric uses the recomputed value.

## 3. Decay half-life
| Choice | Rule |
|---|---|
| Quantity that decays | `weekly_hours_viewed` |
| Start point | the peak week |
| Method | linear interpolation between the two weeks around half |
| Drop-out | Judged the way the exit week's list was ranked. By hours up to the week ending 2023-06-11: the 10th-place hours are at most half the peak hours. By views from the week ending 2023-06-18: the 10th-place views are at most half the run's peak views, and the run's runtime is one nonzero value in every week. If so, the half-life is the exit week; otherwise, or if a value is missing, it is null. |
| Gaps | stop at the first exit |
| Minimum weeks to report | 2 |
| Censored runs | excluded |

**Definition**, per (title_key, season_key) run in the global Top 10, within its list:
1. **Censored.** A run charting in the first or the last week of the data window is excluded: `half_life_weeks` is null and the status is `censored`.
2. **Too few weeks.** A run with `weeks_charted` < 2 is not reported: null, status `too_few_weeks`.
3. **Peak.**
   - Let P be the run's highest `weekly_hours_viewed`, reached in its peak week, and H = P / 2.
   - On a tie, the peak week is the earliest of them.
4. **The decay window.** It runs from the peak week through the following weeks while the run stays in the list. The first week after the peak in which the run is not in the list is the exit week. Weeks after a gap are not used.
5. **Reached.** If a week in the window has hours ≤ H:
   - let k be the first such week, counted in weeks after the peak, with hours h_k, and h_(k-1) the week before;
   - `half_life_weeks` = (k − 1) + (h_(k-1) − H) / (h_(k-1) − h_k), with status `reached`.
6. **Drop-out.** Otherwise, let e be the exit week counted in weeks after the peak. A title that leaves the list had less of the ranking quantity than the rank-10 row, so the test uses that quantity:
   - **Exit week ending on or before 2023-06-11 (ranked by hours):** let R10 be the hours of the list's rank-10 row in the exit week. If R10 ≤ H: `half_life_weeks` = e, status `dropout`.
   - **Exit week ending on or after 2023-06-18 (ranked by views):** let V be the run's highest `weekly_views` (missing if any of the run's weeks has no views, as every week before 2023-06-18 does) and R10v the views of the rank-10 row in the exit week. If R10v ≤ V / 2, and the run's `runtime_hours` is present, above 0 and the same in every one of its weeks: `half_life_weeks` = e, status `dropout`.
   - Otherwise, or if R10, R10v or V is missing: null, status `dropout_unknown`.
   - **Why:** the drop-out test infers that the run's own value fell to half or below from the rank-10 value. That holds only in the quantity the list was ranked by. In a views-ranked week, a title with fewer views than rank 10 can still have more hours than rank 10, if its runtime is longer.
   - **Why the runtime check:** the half-life is in hours, and the views test shows that views fell to half. Views are hours ÷ runtime, so views falling to half means hours fell to half only when the runtime stays the same. A TV season's runtime grows when episodes are added during the run. A runtime of 0 means the views are not hours ÷ runtime. Added 2026-12-24; in the published window (to 2026-12-06), 53 of 398 views drop-outs fail the check (48 with a runtime that varies, 5 with runtime 0 in every week; 54 of 399 before the works split of 2026-12-31), all TV, and become `dropout_unknown`.
   - **The switch:** Netflix's lists are "ranked by views" from the lists published 2023-06-20, for the week ending 2023-06-18 (https://about.netflix.com/en/news/top-10-week-of-june-12-chris-hemsworths-extraction-2-is-the-weeks-most). In the data every list is ordered by hours through the week ending 2023-06-11, and by views from 2023-06-18.

## 4. Country reach
| Choice | Rule |
|---|---|
| Numerator | distinct countries over the whole run |
| Denominator | none: a count, shown as "of 94" |
| Rank cut-off | any rank 1 to 10 |
| Unit | (title, season) |
| Titles only in country lists | included |
| Title matching across lists | as keyed in the model (country-only keys) |

**Definition.**
- **Grain.** One row per (title_key, season_key) found in `fct_title_week_country_rank` or `fct_title_week_global`.
- **Value.** `country_reach` is the number of distinct `country_iso2` in which the run appears in the country lists, at any rank and in any week. A run that is only in the global list has 0.
- **Works.** A run's country rows are the stretches assigned to its work ("Works" in the shared rules). A country-only work is its own key in the country fact and adds nothing to a global run's reach.
- **Display.** `countries_listed` is the number of rows in `dim_country` (94 today), shown as "n of 94".

## 5. Catalog share
| Choice | Rule |
|---|---|
| Source | What We Watched half-year hours |
| Numerator | a title and (b) a content type: two metrics |
| Denominator | total What We Watched hours for the period (sum of rows) |
| Period | per half-year report |
| Rows with no title link | Title share: in the denominator only. Content-type share: counted, using the content type from the What We Watched sheet, so a period's shares sum to 1. |
| `available_globally = false` | included |
| Ties | same rank, then skip (competition rank) |

**Definition**, per `report_period` of `fct_title_halfyear`:
- **Denominator.** D is the sum of `hours_viewed` over all rows of the period.
- **Title share.**
  - One row per (report_period, title_key) with a non-null `title_key`.
  - `title_share` = sum of the title's `hours_viewed` (all its seasons) / D.
  - `title_share_rank` is the competition rank within the period.
- **Content-type share.**
  - One row per (report_period, content_type).
  - `content_type_share` = sum of `hours_viewed` of all rows with that content type / D. Rows with no title link count too, so a period's shares sum to 1.
  - 2023H1 has no content type on any row, so there is no content-type share for that period. Title share still applies (`docs/limitations.md`).

## Analysis grouping: release cohort (new release or catalog)
Not a semantic-layer metric: a grouping of staying-power runs used only by
`analysis/release_cohorts.py` (results: `docs/analysis/release-cohorts-results.md`). "Catalog"
here means an old title by its IMDb start year; it is unrelated to metric 5, catalog share.

| Choice | Rule |
|---|---|
| Population | the staying-power included runs: not charting in the first or last week of the window (a name with two works is two runs, see "Works") |
| Unit | one run (title_key, season_key) in its list |
| Year compared | year of the run's first charted week against the matched title's IMDb start year |
| Groups, in order | unmatched (no IMDb match or no start year); later TV season; before start (first charted week in an earlier year); new release (same year or the next); catalog (2 or more years later) |
| Later TV season | a TV run whose Netflix season title, after the show title (the whole season title when it does not start with the show title), holds "Season N", "Part N", "Volume N" or "Chapter N" with N of 2 or more, or is the show title followed by a number N of 2 or more (alone or before a colon). A number inside the show title itself does not count; N = 1 stays a first season. Films are never later seasons. |
| Compared | new release against catalog, per list; IMDb values stay inside the queries, only aggregates are saved |

Known gap: later seasons named in other forms (Collection N, Class N, Roman numerals, named arcs)
count as first seasons (`docs/limitations.md`).

## Where each metric lives
| Metric | dbt model (`analytics`) | DataJunction metric (`streaming.`) | Grain it is defined at |
|---|---|---|---|
| Runtime-normalized views | `mtr_title_week_views` | `runtime_normalized_views` | title, season, week |
| Weeks charted | `mtr_run_weeks_charted` (running count: `mtr_title_week_running_weeks`; differences: `rpt_cumulative_weeks_differences`) | `weeks_charted` | title, season |
| Decay half-life | `mtr_run_half_life` | `decay_half_life_weeks` | title, season |
| Country reach | `mtr_run_country_reach` | `country_reach` | title, season |
| Catalog share by title | `mtr_title_share_halfyear` | `title_catalog_share` | title, report period |
| Catalog share by content type | `mtr_content_type_share_halfyear` | `content_type_catalog_share` | content type, report period |
| Weekly hours viewed (dashboard) | `mtr_title_week_hours` | `weekly_hours_viewed` | title, season, week (one list per run) |

**Weekly hours viewed (dashboard).** The decay line on the half-life page uses `streaming.weekly_hours_viewed` = `SUM(weekly_hours_viewed)` over the dbt model `mtr_title_week_hours`, linked to title, season, week and list. The model has one row per (week, list, rank), that is, one run in one week, with Netflix's published `weekly_hours_viewed` as is, for every week; a week a run is not in the list has no row. Its golden case (`tests/integration/golden_metrics.py`, `WEEKLY_HOURS`) was written and seen failing before the model; two mutants fail it. Dashboard = DataJunction = hand-written SQL on 8 runs. It is not one of the five metrics above.

## How the definitions read
1. **Metric 3, minimum weeks.** "Minimum 2" means `weeks_charted` ≥ 2 for the whole run, gaps included.
2. **Metric 3, peak ties.** A tie for the peak takes the earliest week.
3. **Metric 3, exit week.** The exit week is counted in weeks from the peak.
4. **Metric 4, "of 94".** It is the row count of `dim_country` (94 today). A run only in the global list has reach 0.
5. **Metric 5, 2023H1.** No content-type share for that period.

## Edge cases
1. **Metric 5, "no title link":** kept as defined (`title_key IS NULL`). It is a guard that never fires today; its golden row and test stay.
2. **Metric 3, no rank-10 row in the exit week, or no views where views are needed:** null, status `dropout_unknown`.
3. **Golden additions:** added to `tests/integration/golden_metrics.py`: J (drop-out with e = 1), N (missing rank-10 row) and 2023H1 in SHARE (a period with no content type). Each has a mutant that fails.
