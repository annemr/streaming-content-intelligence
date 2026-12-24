-- Grain: one row per Netflix title to review (netflix_key). The review queue,
-- with first and last seen from staging: Top 10 weeks (global and countries), or What We
-- Watched report periods (is_other_row excluded, as in the matcher).
with top10_seen as (
    select
        show_title,
        season_title,
        content_type,
        min(week) as first_seen,
        max(week) as last_seen
    from (
        select
            show_title,
            season_title,
            content_type,
            week
        from {{ ref('stg_netflix_top10_global') }}
        union all
        select
            show_title,
            season_title,
            content_type,
            week
        from {{ ref('stg_netflix_top10_countries') }}
    ) as weeks
    group by show_title, season_title, content_type
),

www_seen as (
    select
        title_english,
        title_original,
        min(report_start) as first_seen,
        max(report_end) as last_seen
    from {{ ref('stg_netflix_www_titles') }}
    where not is_other_row
    group by title_english, title_original
),

-- Not matched, except titles already reviewed as no_match (an override); plus
-- matched seasons whose season number IMDb has no episodes for (a review flag, not a reject).
review as (
    select
        *,
        case when status = 'matched' then 'season_not_in_imdb' else reason end as review_reason
    from {{ source('matching', 'title_match') }}
    where
        (status <> 'matched' and reason <> 'reviewed_no_match')
        or (status = 'matched' and season_in_imdb = false)
)

select
    r.netflix_key,
    r.netflix_source,
    r.title_a,
    r.title_b,
    r.content_types,
    r.status,
    r.review_reason as reason,
    r.season_number,
    r.candidates,
    r.imdb_load_id,
    coalesce(t.first_seen, w.first_seen) as first_seen,
    coalesce(t.last_seen, w.last_seen) as last_seen
from review as r
left join top10_seen as t
    on
        r.netflix_source = 'top10'
        and r.title_a = t.show_title
        and r.title_b is not distinct from t.season_title
        and r.content_types = t.content_type
left join www_seen as w
    on
        r.netflix_source = 'www'
        and r.title_a = w.title_english
        and r.title_b is not distinct from w.title_original
