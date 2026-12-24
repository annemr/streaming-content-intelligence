-- Grain: one row per (title_key, season_key, report_period) where the global Top 10 has at least
-- one week wholly inside the What We Watched half-year. A week that crosses 30 June
-- or 31 December is counted as a boundary week and left out of the sum. Tolerance (per-week
-- units): half the rounding unit of each counted week (10,000 up to the week ending
-- 2023-06-11, 100,000 from 2023-06-18) plus half the WWW
-- unit (100,000). www_rows 0: WWW has no row under this title and season in the period (reported,
-- so the gap is visible). www_rows 2 or more: no WWW hours and no verdict.
with weeks as (
    select
        f.title_key,
        f.season_key,
        p.report_period,
        f.weekly_hours_viewed,
        p.report_start <= date_add('day', -6, f.week_end)
        and f.week_end <= p.report_end as is_inside,
        if(f.week_end >= date '2023-06-18', 100000, 10000) as unit_hours
    from {{ ref('fct_title_week_global') }} as f
    inner join {{ ref('dim_report_period') }} as p
        on
            date_add('day', -6, f.week_end) <= p.report_end
            and f.week_end >= p.report_start
),

summed as (
    select
        title_key,
        season_key,
        report_period,
        coalesce(sum(weekly_hours_viewed) filter (where is_inside), 0) as weekly_hours_sum,
        count_if(is_inside) as charted_weeks,
        count_if(not is_inside) as boundary_weeks,
        coalesce(sum(unit_hours) filter (where is_inside), 0) / 2 + 50000 as tolerance_hours
    from weeks
    group by title_key, season_key, report_period
    having count_if(is_inside) > 0
),

halfyear as (
    select
        title_key,
        season_key,
        report_period,
        count(*) as www_rows,
        if(count(*) = 1, max(hours_viewed)) as www_hours
    from {{ ref('fct_title_halfyear') }}
    group by title_key, season_key, report_period
)

select
    s.title_key,
    s.season_key,
    s.report_period,
    s.weekly_hours_sum,
    s.charted_weeks,
    s.boundary_weeks,
    s.tolerance_hours,
    h.www_hours,
    coalesce(h.www_rows, 0) as www_rows,
    if(h.www_hours > 0, cast(s.weekly_hours_sum as double) / h.www_hours) as coverage,
    if(h.www_hours is not null, s.weekly_hours_sum <= h.www_hours + s.tolerance_hours)
        as within_tolerance
from summed as s
left join halfyear as h
    on
        s.title_key = h.title_key
        and s.season_key = h.season_key
        and s.report_period = h.report_period
