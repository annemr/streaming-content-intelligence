-- Independent check of the population (not composed with runs.sql). Per list:
-- runs, censored, merged-work and included runs, then sums over the included runs of every
-- runs.sql column the analysis uses.
-- Straight from the fact tables, without the metric models:
--   week-one hours and week-one views (first charted week, by row_number), weeks charted
--   (distinct weeks), peak and total hours, country reach (distinct countries in
--   fct_title_week_country_rank).
-- From the metric model itself (metric 3 has its own golden test): half-life status
-- counts and the sum of half-life over reached and dropout.
with data_window as (
    select
        min(week_end) as first_week,
        max(week_end) as last_week
    from analysis_pinned.fct_title_week_global
),

numbered as (
    select
        category,
        title_key,
        season_key,
        show_title,
        week_end,
        weekly_hours_viewed,
        weekly_views,
        row_number() over (
            partition by title_key, season_key order by week_end
        ) as week_number
    from analysis_pinned.fct_title_week_global
),

reach as (
    select
        title_key,
        season_key,
        count(distinct country_iso2) as countries
    from analysis_pinned.fct_title_week_country_rank
    group by title_key, season_key
),

per_run as (
    select
        n.title_key,
        n.season_key,
        arbitrary(n.category) as list,
        count(distinct n.week_end) as weeks,
        sum(case when n.week_number = 1 then n.weekly_hours_viewed end) as first_hours,
        count_if(n.week_number = 1 and n.weekly_views is not null) as first_views_present,
        max(n.weekly_hours_viewed) as peak,
        sum(n.weekly_hours_viewed) as total,
        min(n.week_end) = arbitrary(d.first_week)
        or max(n.week_end) = arbitrary(d.last_week) as censored,
        -- No merged works since 2026-12-31: the fact tables split a name's works where
        -- Netflix's running count restarts at 1 (checked apart from this query).
        bool_or(false) as merged
    from numbered as n
    cross join data_window as d
    group by n.title_key, n.season_key
),

checked as (
    select
        p.list,
        p.weeks,
        p.first_hours,
        p.first_views_present,
        p.peak,
        p.total,
        p.censored,
        p.merged,
        h.half_life_status,
        h.half_life_weeks,
        coalesce(r.countries, 0) as countries,
        not p.censored and not p.merged as included
    from per_run as p
    left join analysis_pinned.mtr_run_half_life as h
        on p.title_key = h.title_key and p.season_key = h.season_key
    left join reach as r
        on p.title_key = r.title_key and p.season_key = r.season_key
)

select
    list,
    count(*) as runs,
    count_if(censored) as censored,
    count_if(merged) as merged_work,
    count_if(included) as included,
    sum(case when included then first_hours end) as included_week_one_hours,
    sum(case when included then weeks end) as included_weeks_charted,
    sum(case when included then peak end) as included_peak_hours,
    sum(case when included then total end) as included_total_hours,
    sum(case when included then countries end) as included_country_reach,
    count_if(included and first_views_present = 1) as included_week_one_views,
    count_if(included and half_life_status = 'reached') as included_reached,
    count_if(included and half_life_status = 'dropout') as included_dropout,
    count_if(included and half_life_status = 'dropout_unknown') as included_dropout_unknown,
    count_if(included and half_life_status = 'too_few_weeks') as included_too_few_weeks,
    sum(
        case when included and half_life_status in ('reached', 'dropout') then half_life_weeks end
    ) as included_half_life_sum
from checked
group by list
order by list
