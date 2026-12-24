-- Survivor-bias sensitivity: Q1 (week-one hours vs weeks charted) with censored runs
-- included; merged-work titles still excluded. A censored run's weeks charted is a lower bound.
-- Same formulas as q03 (Spearman, average ranks) and q04 (Kendall tau-b).
with base as (
    select
        list,
        title_key,
        season_key,
        cast(week_one_hours as double) as x,
        cast(weeks_charted as double) as y
    from runs
    where not merged_work and week_one_hours is not null
),

ranked as (
    select
        list,
        x,
        y,
        cast(rank() over (partition by list order by x) as double)
        + (count(*) over (partition by list, x) - 1) / 2e0 as rx,
        cast(rank() over (partition by list order by y) as double)
        + (count(*) over (partition by list, y) - 1) / 2e0 as ry,
        row_number() over (partition by list order by title_key, season_key) as id
    from base
),

spearman as (
    select
        list,
        count(*) as n,
        corr(rx, ry) as spearman_rho
    from ranked
    group by list
),

kendall as (
    select
        a.list,
        sum(sign(a.x - b.x) * sign(a.y - b.y))
        / sqrt(
            cast((count(*) - count_if(a.x = b.x)) as double)
            * (count(*) - count_if(a.y = b.y))
        ) as kendall_tau_b
    from ranked as a
    inner join ranked as b
        on a.list = b.list and a.id < b.id
    group by a.list
)

select
    s.list,
    s.n,
    s.spearman_rho,
    k.kendall_tau_b
from spearman as s
inner join kendall as k
    on s.list = k.list
order by s.list
