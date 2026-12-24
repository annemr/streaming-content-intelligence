-- Metric 2 (docs/metrics.md): Netflix's cumulative_weeks_in_top_10 compared with
-- the count recomputed from the rows. Warn, not error: the metric uses the recomputed count, and
-- every difference is listed in rpt_cumulative_weeks_differences.
{{ config(severity='warn') }}
select
    week_end,
    title_key,
    season_key,
    category,
    netflix,
    recomputed
from {{ ref('rpt_cumulative_weeks_differences') }}
