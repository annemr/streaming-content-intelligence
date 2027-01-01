-- Grain: one row per (country_iso2, week_end, category, weekly_rank), the Top 10
-- countries staging grain. The country lists have no hours or language group: a row takes the
-- resolved key of its (show, content type): the single global key, else the unresolved key
-- (listed by test assert_unresolved_top10_titles), else the country-only key.
-- Works (docs/metrics.md, "Works"): a country's weeks of a key split into stretches at that
-- country's own restarts (running count 1 after the country's first week of the key; in one week
-- a row whose count goes on comes before a row at 1, then the better rank). A stretch goes to the
-- global work that most recently started by the stretch's first week (work 1 if none has started
-- yet), and takes that work's season key. If that work already owns an earlier stretch in the
-- same country, the stretch is a country-only work: work_number NULL and its own season key, so it
-- counts toward no global run. A key that never charts globally keeps its season key (work 1).
with source as (
    select
        c.country_iso2,
        c.week as week_end,
        date_add('day', -6, c.week) as week_start,
        c.category,
        c.weekly_rank,
        r.title_key,
        {{ season_key('r.title_key', 'c.season_title') }} as season_key_base,
        c.content_type,
        c.show_title,
        c.season_title,
        c.cumulative_weeks_in_top_10,
        case when c.cumulative_weeks_in_top_10 = 1 then 1 else 0 end as within_week_order
    from {{ metric_input('stg_netflix_top10_countries') }} as c
    inner join {{ metric_input('int_top10_title_keys') }} as r
        on
            c.show_title = r.show_title
            and c.content_type = r.content_type
            and r.is_resolved_key
),

flagged as (
    select
        *,
        case
            when
                cumulative_weeks_in_top_10 = 1
                and row_number() over (
                    partition by country_iso2, title_key, season_key_base
                    order by week_end, within_week_order, weekly_rank
                ) > 1
                then 1
            else 0
        end as starts_stretch
    from source
),

stretched as (
    select
        *,
        1 + sum(starts_stretch) over (
            partition by country_iso2, title_key, season_key_base
            order by week_end, within_week_order, weekly_rank
            rows between unbounded preceding and current row
        ) as stretch
    from flagged
),

stretch_start as (
    select
        country_iso2,
        title_key,
        season_key_base,
        stretch,
        min(week_end) as first_week
    from stretched
    group by country_iso2, title_key, season_key_base, stretch
),

-- Global works of each key and their first weeks (the global fact as built in this run).
global_works as (
    select
        title_key,
        {{ season_key('title_key', 'season_title') }} as season_key_base,
        work_number,
        min(week_end) as first_week
    from {{ ref('fct_title_week_global') }}
    group by
        title_key,
        {{ season_key('title_key', 'season_title') }},
        work_number
),

keys_charted_globally as (
    select distinct
        title_key,
        season_key_base
    from global_works
),

assigned as (
    select
        s.country_iso2,
        s.title_key,
        s.season_key_base,
        s.stretch,
        k.title_key is not null as charted_globally,
        coalesce(max(g.work_number), 1) as global_work
    from stretch_start as s
    left join keys_charted_globally as k
        on s.title_key = k.title_key and s.season_key_base = k.season_key_base
    left join global_works as g
        on
            s.title_key = g.title_key
            and s.season_key_base = g.season_key_base
            and s.first_week >= g.first_week
    group by s.country_iso2, s.title_key, s.season_key_base, s.stretch, k.title_key
),

owned as (
    select
        *,
        row_number() over (
            partition by country_iso2, title_key, season_key_base, global_work
            order by stretch
        ) = 1 as owns_work
    from assigned
)

select
    t.country_iso2,
    t.week_end,
    t.week_start,
    t.category,
    t.weekly_rank,
    t.title_key,
    case
        when not o.charted_globally then t.season_key_base
        when o.owns_work then {{ work_season_key('t.season_key_base', 'o.global_work') }}
        else {{ sip_key(["'country work'", 't.season_key_base', 't.country_iso2', 't.stretch']) }}
    end as season_key,
    case
        when not o.charted_globally then 1
        when o.owns_work then o.global_work
    end as work_number,
    t.content_type,
    t.show_title,
    t.season_title,
    t.cumulative_weeks_in_top_10
from stretched as t
inner join owned as o
    on
        t.country_iso2 = o.country_iso2
        and t.title_key = o.title_key
        and t.season_key_base = o.season_key_base
        and t.stretch = o.stretch
