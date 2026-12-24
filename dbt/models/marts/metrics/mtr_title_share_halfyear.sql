-- Metric 5, catalog share by title (docs/metrics.md). Grain: one row per (report_period, title_key)
-- of What We Watched with a title link. title_share = the title's hours (all its rows) / all hours
-- of the period (rows with no title link count in the denominator only); competition rank within
-- the period. Every report period, 2023H1 included.
with
totals as (
    select
        report_period,
        sum(hours_viewed) as period_hours
    from {{ metric_input('fct_title_halfyear') }}
    group by report_period
),

titles as (
    select
        report_period,
        title_key,
        sum(hours_viewed) as title_hours
    from {{ metric_input('fct_title_halfyear') }}
    where title_key is not null
    group by report_period, title_key
)

select
    t.report_period,
    t.title_key,
    t.title_hours,
    p.period_hours,
    cast(t.title_hours as double) / p.period_hours as title_share,
    rank() over (partition by t.report_period order by t.title_hours desc) as title_share_rank
from titles as t
inner join totals as p on t.report_period = p.report_period
