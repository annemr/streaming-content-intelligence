-- Sensitivity: Q1 split by when the run first charted, before the week ending 2023-06-18 (the
-- lists were ranked by hours) or from it (ranked by views). A run that started before the switch
-- and ran past it counts as before. Per (first_charted, list), included runs: Spearman rho of
-- week-one hours against weeks charted (main) and against half-life (statuses reached and
-- dropout), as q03 (average ranks).
with split as (
    select
        i.list,
        i.week_one_hours,
        i.weeks_charted,
        i.half_life_weeks,
        i.half_life_status,
        case
            when i.first_week_charted < date '2023-06-18' then 'before 2023-06-18'
            else 'from 2023-06-18'
        end as first_charted
    from included as i
),

pairs as (
    select
        first_charted,
        list,
        'weeks_charted' as staying,
        cast(week_one_hours as double) as x,
        cast(weeks_charted as double) as y
    from split
    union all
    select
        first_charted,
        list,
        'half_life_weeks' as staying,
        cast(week_one_hours as double) as x,
        half_life_weeks as y
    from split
    where half_life_status in ('reached', 'dropout')
),

ranked as (
    select
        first_charted,
        list,
        staying,
        cast(rank() over (partition by first_charted, list, staying order by x) as double)
        + (count(*) over (partition by first_charted, list, staying, x) - 1) / 2e0 as rx,
        cast(rank() over (partition by first_charted, list, staying order by y) as double)
        + (count(*) over (partition by first_charted, list, staying, y) - 1) / 2e0 as ry
    from pairs
    where x is not null and y is not null
)

select
    first_charted,
    list,
    staying,
    count(*) as n,
    corr(rx, ry) as spearman_rho
from ranked
group by first_charted, list, staying
order by first_charted, list, staying
