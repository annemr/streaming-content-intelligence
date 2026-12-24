{{ config(tags=['matcher_output']) }}
-- Data contract, row count: top10_www_link has exactly one row per Top 10 title in staging
-- (show_title, season_title, content_type), and no other rows.
with top10 as (
    select
        show_title,
        season_title,
        content_type
    from {{ ref('stg_netflix_top10_global') }}
    union distinct
    select
        show_title,
        season_title,
        content_type
    from {{ ref('stg_netflix_top10_countries') }}
)

select
    t.show_title as staging_show_title,
    l.show_title as link_show_title
from top10 as t
full outer join {{ source('matching', 'top10_www_link') }} as l
    on
        t.show_title = l.show_title
        and t.season_title is not distinct from l.season_title
        and t.content_type = l.content_type
where t.show_title is null or l.show_title is null
