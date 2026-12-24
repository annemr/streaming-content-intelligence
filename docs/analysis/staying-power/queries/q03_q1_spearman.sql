-- Q1: Spearman rho between week-one hours and staying power, per list, included runs.
-- Staying power: weeks_charted (main), half_life_weeks (second; statuses reached and dropout).
-- Spearman = Pearson correlation of average ranks (ties share the mean of their positions).
with pairs as (
    select
        list,
        'weeks_charted' as staying,
        cast(week_one_hours as double) as x,
        cast(weeks_charted as double) as y
    from included
    union all
    select
        list,
        'half_life_weeks' as staying,
        cast(week_one_hours as double) as x,
        half_life_weeks as y
    from included
    where half_life_status in ('reached', 'dropout')
),

ranked as (
    select
        list,
        staying,
        cast(rank() over (partition by list, staying order by x) as double)
        + (count(*) over (partition by list, staying, x) - 1) / 2e0 as rx,
        cast(rank() over (partition by list, staying order by y) as double)
        + (count(*) over (partition by list, staying, y) - 1) / 2e0 as ry
    from pairs
    where x is not null and y is not null
)

select
    list,
    staying,
    count(*) as n,
    corr(rx, ry) as spearman_rho
from ranked
group by list, staying
order by list, staying
