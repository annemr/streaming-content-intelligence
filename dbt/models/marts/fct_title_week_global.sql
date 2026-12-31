-- Grain: one row per (week_end, category, weekly_rank), the global Top 10 staging
-- grain. week_end is the Sunday that ends the Monday-to-Sunday week.
-- title_key adds the language group, so two works with one show title are kept apart.
-- work_number splits one (title, season) key into works: a new work starts in a week where
-- Netflix's running count is 1 after the key's first week (docs/metrics.md, "Works"). Work 1
-- keeps the season key; a later work gets its own, so every run model splits by it.
with source as (
    select
        week as week_end,
        date_add('day', -6, week) as week_start,
        category,
        weekly_rank,
        {{ top10_title_key('show_title', 'content_type', 'language_group') }} as title_key,
        {{ season_key(
            top10_title_key('show_title', 'content_type', 'language_group'), 'season_title'
        ) }} as season_key_base,
        content_type,
        language_group,
        show_title,
        season_title,
        weekly_hours_viewed,
        runtime_hours,
        weekly_views,
        cumulative_weeks_in_top_10
    from {{ metric_input('stg_netflix_top10_global') }}
),

flagged as (
    select
        *,
        case
            when
                cumulative_weeks_in_top_10 = 1
                and row_number() over (
                    partition by title_key, season_key_base order by week_end
                ) > 1
                then 1
            else 0
        end as starts_work
    from source
),

numbered as (
    select
        *,
        1 + sum(starts_work) over (
            partition by title_key, season_key_base
            order by week_end
            rows between unbounded preceding and current row
        ) as work_number
    from flagged
)

select
    week_end,
    week_start,
    category,
    weekly_rank,
    title_key,
    {{ work_season_key('season_key_base', 'work_number') }} as season_key,
    work_number,
    content_type,
    language_group,
    show_title,
    season_title,
    weekly_hours_viewed,
    runtime_hours,
    weekly_views,
    cumulative_weeks_in_top_10
from numbered
