-- Metric 5, catalog share by content type (docs/metrics.md). Grain: one row per (report_period,
-- content_type) of What We Watched. content_type_share = hours of all rows of that content type
-- (rows with no title link included) / all hours of the period, so a period's shares sum to 1.
-- A period whose rows have no content type at all (2023H1) has no content-type share; a period
-- with only some rows missing one fails the test assert_content_type_complete_or_absent.
with
rows_in as (
    select * from {{ metric_input('fct_title_halfyear') }}
),

periods as (
    select
        report_period,
        sum(hours_viewed) as period_hours
    from rows_in
    group by report_period
    having count(content_type) > 0
)

select
    r.report_period,
    r.content_type,
    sum(r.hours_viewed) as content_type_hours,
    min(p.period_hours) as period_hours,
    cast(sum(r.hours_viewed) as double) / min(p.period_hours) as content_type_share
from rows_in as r
inner join periods as p on r.report_period = p.report_period
group by r.report_period, r.content_type
