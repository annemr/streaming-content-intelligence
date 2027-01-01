-- Grain: one row per season_key: each (Top 10 title_key, season title), plus one
-- "not applicable" member per dim_title row, so no fact has a NULL season key. Global rows use
-- their language-group key; country rows use the resolved key. season_number is parsed
-- from a trailing ": Season N", else NULL. work_number is 1 for these; a later work of a key
-- (Netflix's running count restarted) is one more member with its own season key, and so
-- is a country-only work (work_number NULL: a country stretch that counts toward no global run).
with resolved as (
    select * from {{ ref('int_top10_title_keys') }}
    where is_resolved_key
),

seasons as (
    select
        {{ top10_title_key('show_title', 'content_type', 'language_group') }} as title_key,
        season_title
    from {{ ref('stg_netflix_top10_global') }}
    where season_title is not null
    union distinct
    select
        r.title_key,
        c.season_title
    from {{ ref('stg_netflix_top10_countries') }} as c
    inner join resolved as r
        on c.show_title = r.show_title and c.content_type = r.content_type
    where c.season_title is not null
    union distinct
    select
        title_key,
        string_title_b as season_title
    from {{ ref('int_title_map') }}
    where string_source = 'top10' and string_title_b is not null
)

select
    {{ season_key('title_key', 'season_title') }} as season_key,
    title_key,
    season_title,
    try_cast(regexp_extract(season_title, ': Season (\d+)$', 1) as integer) as season_number,
    false as is_not_applicable,
    1 as work_number
from seasons
union all
select
    {{ na_season_key('title_key') }} as season_key,
    title_key,
    cast(null as varchar) as season_title,
    cast(null as integer) as season_number,
    true as is_not_applicable,
    1 as work_number
from {{ ref('dim_title') }}
union all
select
    season_key,
    title_key,
    season_title,
    season_number,
    is_not_applicable,
    work_number
from (
    select distinct
        season_key,
        title_key,
        season_title,
        try_cast(regexp_extract(season_title, ': Season (\d+)$', 1) as integer) as season_number,
        season_title is null as is_not_applicable,
        work_number
    from (
        select
            season_key,
            title_key,
            season_title,
            work_number
        from {{ ref('fct_title_week_global') }}
        where work_number > 1
        union all
        select
            season_key,
            title_key,
            season_title,
            work_number
        from {{ ref('fct_title_week_country_rank') }}
        where work_number > 1 or work_number is null
    ) as later
) as works
