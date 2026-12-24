-- Grain: one row per (week, category, weekly_rank), from the newest load of the global Top 10 (R1).
-- Rules R1 to R5, R8: dbt/macros/staging.sql.
with src as (
    {{ latest_load(source('raw', 'netflix_top10_global')) }}
)

select
    cast(week as date) as week,
    category,
    case
        when category like 'Films%' then 'film'
        when category like 'TV%' then 'tv'
    end as content_type,
    case
        when category like '%(English)' then 'English'
        when category like '%(Non-English)' then 'Non-English'
    end as language_group,
    cast(weekly_rank as integer) as weekly_rank,
    {{ unquote_csv('show_title') }} as show_title,
    nullif({{ unquote_csv('season_title') }}, 'N/A') as season_title,
    cast(weekly_hours_viewed as bigint) as weekly_hours_viewed,
    cast(nullif(runtime, '') as double) as runtime_hours,
    cast(nullif(weekly_views, '') as bigint) as weekly_views,
    cast(cumulative_weeks_in_top_10 as integer) as cumulative_weeks_in_top_10,
    _load_id,
    _loaded_at
from src
