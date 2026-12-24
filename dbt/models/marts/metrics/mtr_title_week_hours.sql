-- Weekly hours viewed. Grain: one row per (week_end, category, weekly_rank)
-- of the global Top 10, that is, one (title, season) in one week of one list. Netflix's published
-- weekly_hours_viewed as is, for every week; a week a run is not in the list has no row.
select
    week_end,
    category,
    weekly_rank,
    title_key,
    season_key,
    content_type,
    weekly_hours_viewed
from {{ metric_input('fct_title_week_global') }}
