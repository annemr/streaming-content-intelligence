-- Metric 2, the test listing (docs/metrics.md: recomputed from the rows).
-- Grain: one row per (week_end,
-- title_key, season_key) where Netflix's cumulative_weeks_in_top_10 differs from the recomputed
-- count. A warn-level test (assert_cumulative_weeks_match_netflix) reports how many there are.
select
    week_end,
    title_key,
    season_key,
    category,
    cumulative_weeks_netflix as netflix,
    cumulative_weeks_recomputed as recomputed
from {{ ref('mtr_title_week_running_weeks') }}
where cumulative_weeks_netflix is distinct from cumulative_weeks_recomputed
