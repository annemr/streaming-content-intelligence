-- Grain: one row per (country_iso2, week, category, weekly_rank), from the newest load of the
-- countries Top 10 (R1). Rules R1 to R5, R8: dbt/macros/staging.sql.
with src as (
    {{ latest_load(source('raw', 'netflix_top10_countries')) }}
)

select
    {{ unquote_csv('country_name') }} as country_name,
    country_iso2,
    cast(week as date) as week,
    category,
    case
        when category like 'Films%' then 'film'
        when category like 'TV%' then 'tv'
    end as content_type,
    cast(weekly_rank as integer) as weekly_rank,
    {{ unquote_csv('show_title') }} as show_title,
    nullif({{ unquote_csv('season_title') }}, 'N/A') as season_title,
    cast(cumulative_weeks_in_top_10 as integer) as cumulative_weeks_in_top_10,
    _load_id,
    _loaded_at
from src
