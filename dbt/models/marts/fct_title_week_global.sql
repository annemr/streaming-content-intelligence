-- Grain: one row per (week_end, category, weekly_rank), the global Top 10 staging
-- grain. week_end is the Sunday that ends the Monday-to-Sunday week.
-- title_key adds the language group, so two works with one show title are kept apart.
select
    week as week_end,
    date_add('day', -6, week) as week_start,
    category,
    weekly_rank,
    {{ top10_title_key('show_title', 'content_type', 'language_group') }} as title_key,
    {{ season_key(
        top10_title_key('show_title', 'content_type', 'language_group'), 'season_title'
    ) }} as season_key,
    content_type,
    language_group,
    show_title,
    season_title,
    weekly_hours_viewed,
    runtime_hours,
    weekly_views,
    cumulative_weeks_in_top_10
from {{ ref('stg_netflix_top10_global') }}
