-- Grain: one row per Netflix title string (title_match.netflix_key): a Top 10 (show, season,
-- content type) or a What We Watched (title_english, title_original) pair, with the dim_title and
-- dim_season keys it belongs to.
-- Top 10 strings take the resolved key of their (show, content type) (int_top10_title_keys).
-- A WWW pair joins a Top 10 title only when its English title has exactly one original
-- title in WWW, every single-target link to that English title comes from one (show, content
-- type), and that show is not split across language groups. Its season is the linking season
-- when there is one, else the title's "not applicable" season. Only single-target links (exact,
-- year_suffixed, normalized, one WWW title) count.
with title_match as (
    select * from {{ source('matching', 'title_match') }}
),

resolved as (
    select * from {{ ref('int_top10_title_keys') }}
    where is_resolved_key
),

single_links as (
    select
        show_title,
        season_title,
        content_type,
        json_extract_scalar(www_titles, '$[0]') as www_title
    from {{ source('matching', 'top10_www_link') }}
    where
        link_kind in ('exact', 'year_suffixed', 'normalized')
        and json_array_length(www_titles) = 1
),

one_original as (
    select title_a as www_title
    from title_match
    where netflix_source = 'www'
    group by title_a
    having count(*) = 1
),

www_link_holder as (
    select
        l.www_title,
        min(l.show_title) as show_title,
        min(l.content_type) as content_type,
        case
            when count(distinct coalesce(l.season_title, '')) = 1 then min(l.season_title)
        end as season_title
    from single_links as l
    inner join one_original as o on l.www_title = o.www_title
    group by l.www_title
    having count(distinct concat(l.show_title, chr(31), l.content_type)) = 1
),

attached as (
    select
        w.www_title,
        w.season_title,
        r.title_key,
        r.show_title
    from www_link_holder as w
    inner join resolved as r
        on w.show_title = r.show_title and w.content_type = r.content_type
    where r.n_language_groups <= 1
),

top10 as (
    select
        t.netflix_key,
        'top10' as string_source,
        'top10' as title_source,
        r.title_key,
        {{ season_key('r.title_key', 't.title_b') }} as season_key,
        t.title_a as title,
        cast(null as varchar) as title_original,
        t.content_types as content_type,
        t.title_a as string_title_a,
        t.title_b as string_title_b,
        t.status,
        t.tconst
    from title_match as t
    inner join resolved as r
        on t.title_a = r.show_title and t.content_types = r.content_type
    where t.netflix_source = 'top10'
),

www as (
    select
        t.netflix_key,
        'www' as string_source,
        case when a.www_title is null then 'www' else 'top10' end as title_source,
        coalesce(a.title_key, {{ www_title_key('t.title_a', 't.title_b') }}) as title_key,
        case
            when a.www_title is null
                then {{ na_season_key(www_title_key('t.title_a', 't.title_b')) }}
            else {{ season_key('a.title_key', 'a.season_title') }}
        end as season_key,
        coalesce(a.show_title, t.title_a) as title,
        case when a.www_title is null then t.title_b end as title_original,
        nullif(t.content_types, '') as content_type,
        t.title_a as string_title_a,
        t.title_b as string_title_b,
        t.status,
        t.tconst
    from title_match as t
    left join attached as a on t.title_a = a.www_title
    where t.netflix_source = 'www'
)

select * from top10
union all
select * from www
