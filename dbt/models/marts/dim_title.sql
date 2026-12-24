-- Grain: one row per title_key: every Top 10 key in int_top10_title_keys
-- (global, unresolved, country_only), plus each What We Watched title with no Top 10 attachment.
-- Show-level match status from the Top 10 strings of the (show, content type): matched (with its
-- tconst) only when every string is matched to one tconst; mixed when some are matched but not all
-- or not to one tconst; else ambiguous if any is; else unmatched. A show with two global language
-- groups is split: its global keys get status split and its unresolved key unresolved, with no
-- tconst. IMDb attributes only for matched titles.
with keys as (
    select * from {{ ref('int_top10_title_keys') }}
),

top10_strings as (
    select
        string_title_a as show_title,
        content_type,
        count(*) as n_strings,
        count_if(status = 'matched') as n_matched,
        count(distinct tconst) filter (where status = 'matched') as n_tconst,
        min(tconst) filter (where status = 'matched') as any_tconst,
        count_if(status = 'ambiguous') as n_ambiguous
    from {{ ref('int_title_map') }}
    where string_source = 'top10'
    group by string_title_a, content_type
),

www_strings as (
    select
        title_key,
        min(title) as title,
        min(title_original) as title_original,
        min(content_type) as content_type,
        count(*) as n_strings,
        count_if(status = 'matched') as n_matched,
        count(distinct tconst) filter (where status = 'matched') as n_tconst,
        min(tconst) filter (where status = 'matched') as any_tconst,
        count_if(status = 'ambiguous') as n_ambiguous
    from {{ ref('int_title_map') }}
    where title_source = 'www'
    group by title_key
),

top10_status as (
    select
        k.title_key,
        'top10' as title_source,
        k.show_title as title,
        cast(null as varchar) as title_original,
        k.content_type,
        k.language_group,
        k.key_kind,
        case
            when k.n_language_groups > 1 and k.key_kind = 'unresolved' then 'unresolved'
            when k.n_language_groups > 1 then 'split'
            when s.n_matched = s.n_strings and s.n_tconst = 1 then 'matched'
            when s.n_matched > 0 then 'mixed'
            when s.n_ambiguous > 0 then 'ambiguous'
            else 'unmatched'
        end as match_status,
        case
            when k.n_language_groups <= 1 and s.n_matched = s.n_strings and s.n_tconst = 1
                then s.any_tconst
        end as tconst
    from keys as k
    left join top10_strings as s
        on k.show_title = s.show_title and k.content_type = s.content_type
),

www_status as (
    select
        title_key,
        'www' as title_source,
        title,
        title_original,
        content_type,
        cast(null as varchar) as language_group,
        'www' as key_kind,
        case
            when n_matched = n_strings and n_tconst = 1 then 'matched'
            when n_matched > 0 then 'mixed'
            when n_ambiguous > 0 then 'ambiguous'
            else 'unmatched'
        end as match_status,
        case when n_matched = n_strings and n_tconst = 1 then any_tconst end as tconst
    from www_strings
),

titles as (
    select * from top10_status
    union all
    select * from www_status
)

select
    t.title_key,
    t.title_source,
    t.title,
    t.title_original,
    t.content_type,
    t.language_group,
    t.key_kind,
    t.match_status,
    t.tconst,
    b.title_type as imdb_title_type,
    b.primary_title as imdb_primary_title,
    b.start_year as imdb_start_year
from titles as t
left join {{ ref('stg_imdb_title_basics') }} as b on t.tconst = b.tconst
