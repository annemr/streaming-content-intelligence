-- Grain: one row per Top 10 title_key:
--   global:       a (show_title, content_type, language_group) in the global Top 10;
--   unresolved:   one per (show_title, content_type) with two global language groups;
--   country_only: a (show_title, content_type) only in the country lists (no language group).
-- is_resolved_key marks the one key per (show_title, content_type) that country rows and matcher
-- strings use: the single global key, else the unresolved key, else the country_only key.
with global_titles as (
    select distinct
        show_title,
        content_type,
        language_group
    from {{ ref('stg_netflix_top10_global') }}
),

language_counts as (
    select
        show_title,
        content_type,
        count(*) as n_language_groups
    from global_titles
    group by show_title, content_type
),

country_only as (
    select distinct
        c.show_title,
        c.content_type
    from {{ ref('stg_netflix_top10_countries') }} as c
    left join language_counts as n
        on c.show_title = n.show_title and c.content_type = n.content_type
    where n.show_title is null
)

select
    {{ top10_title_key('g.show_title', 'g.content_type', 'g.language_group') }} as title_key,
    g.show_title,
    g.content_type,
    g.language_group,
    'global' as key_kind,
    n.n_language_groups = 1 as is_resolved_key,
    n.n_language_groups
from global_titles as g
inner join language_counts as n
    on g.show_title = n.show_title and g.content_type = n.content_type
union all
select
    {{ top10_unresolved_key('show_title', 'content_type') }} as title_key,
    show_title,
    content_type,
    cast(null as varchar) as language_group,
    'unresolved' as key_kind,
    true as is_resolved_key,
    n_language_groups
from language_counts
where n_language_groups > 1
union all
select
    {{ top10_title_key('show_title', 'content_type', 'cast(null as varchar)') }} as title_key,
    show_title,
    content_type,
    cast(null as varchar) as language_group,
    'country_only' as key_kind,
    true as is_resolved_key,
    0 as n_language_groups
from country_only
