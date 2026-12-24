-- Metric 2, weeks charted (docs/metrics.md). Grain: one row per (title_key, season_key) run in the
-- global Top 10. All weeks charted, gaps included; flags for the first and last week of the data
-- window (the first and last week_end of the global Top 10).
with
fact as (
    select * from {{ metric_input('fct_title_week_global') }}
),

data_window as (
    select
        min(week_end) as first_week,
        max(week_end) as last_week
    from fact
)

select
    f.title_key,
    f.season_key,
    min(f.category) as category,
    min(f.content_type) as content_type,
    count(distinct f.week_end) as weeks_charted,
    min(f.week_end) as first_week_charted,
    max(f.week_end) as last_week_charted,
    min(f.week_end) = min(w.first_week) as charting_in_first_week,
    max(f.week_end) = min(w.last_week) as charting_in_last_week
from fact as f
cross join data_window as w
group by f.title_key, f.season_key
