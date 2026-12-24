{{ config(tags=['matcher_output']) }}
-- Data contract, row count: title_match has exactly one row per Netflix title in
-- staging, and no other rows. Top 10 titles are (show_title, season_title, content_type); What We
-- Watched titles are (title_english, title_original) pairs, is_other_row excluded. Returns every
-- title missing on either side, and every title_match row that is not a staging title.
with netflix as (
    select
        'top10' as netflix_source,
        show_title as title_a,
        season_title as title_b,
        content_type
    from {{ ref('stg_netflix_top10_global') }}
    union distinct
    select
        'top10' as netflix_source,
        show_title as title_a,
        season_title as title_b,
        content_type
    from {{ ref('stg_netflix_top10_countries') }}
    union distinct
    select
        'www' as netflix_source,
        title_english as title_a,
        title_original as title_b,
        cast(null as varchar) as content_type
    from {{ ref('stg_netflix_www_titles') }}
    where not is_other_row
),

matched as (
    select
        netflix_source,
        title_a,
        title_b,
        case when netflix_source = 'top10' then content_types end as content_type,
        count(*) over (
            partition by
                netflix_source,
                title_a,
                title_b,
                case when netflix_source = 'top10' then content_types end
        ) as rows_per_title
    from {{ source('matching', 'title_match') }}
)

select
    n.netflix_source as staging_source,
    n.title_a as staging_title_a,
    m.netflix_source as match_source,
    m.title_a as match_title_a,
    m.rows_per_title
from netflix as n
full outer join matched as m
    on
        n.netflix_source = m.netflix_source
        and n.title_a = m.title_a
        and n.title_b is not distinct from m.title_b
        and n.content_type is not distinct from m.content_type
where n.title_a is null or m.title_a is null or m.rows_per_title <> 1
