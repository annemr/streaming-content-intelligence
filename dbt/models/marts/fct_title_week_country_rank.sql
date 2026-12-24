-- Grain: one row per (country_iso2, week_end, category, weekly_rank), the Top 10
-- countries staging grain. The country lists have no hours or language group: a row takes the
-- resolved key of its (show, content type): the single global key, else the unresolved key
-- (listed by test assert_unresolved_top10_titles), else the country-only key.
select
    c.country_iso2,
    c.week as week_end,
    date_add('day', -6, c.week) as week_start,
    c.category,
    c.weekly_rank,
    r.title_key,
    {{ season_key('r.title_key', 'c.season_title') }} as season_key,
    c.content_type,
    c.show_title,
    c.season_title,
    c.cumulative_weeks_in_top_10
from {{ ref('stg_netflix_top10_countries') }} as c
inner join {{ ref('int_top10_title_keys') }} as r
    on
        c.show_title = r.show_title
        and c.content_type = r.content_type
        and r.is_resolved_key
