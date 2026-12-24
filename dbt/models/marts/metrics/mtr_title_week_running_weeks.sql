-- Metric 2's running count (docs/metrics.md: recomputed from the rows).
-- Grain: one row per (week_end, category,
-- weekly_rank) of the global Top 10. cumulative_weeks_recomputed is the number of weeks the
-- (title, season) run has charted up to and including that week, counted from the rows; Netflix's
-- own field is kept beside it for the difference listing (rpt_cumulative_weeks_differences).
select
    week_end,
    category,
    weekly_rank,
    title_key,
    season_key,
    cast(row_number() over (
        partition by title_key, season_key order by week_end
    ) as integer) as cumulative_weeks_recomputed,
    cumulative_weeks_in_top_10 as cumulative_weeks_netflix
from {{ metric_input('fct_title_week_global') }}
