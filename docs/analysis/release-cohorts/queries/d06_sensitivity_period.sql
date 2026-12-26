-- D sensitivity: split by when the run first charted, before the week ending 2023-06-18 (lists
-- ranked by hours) or from it (ranked by views), as q13; a run that started before the switch
-- counts as before. Main cohort rule. Per (first_charted, list, cohort), new releases and catalog
-- titles: n, Spearman rho of first-charted-week hours against weeks charted (average ranks, as
-- d03), mean weeks charted, and the share of runs charting 1 week only.
with split as (
    select
        k.list,
        k.cohort,
        k.week_one_hours,
        k.weeks_charted,
        case
            when k.first_week_charted < date '2023-06-18' then 'before 2023-06-18'
            else 'from 2023-06-18'
        end as first_charted
    from cohorts as k
    where k.cohort in ('new_release', 'catalog')
),

ranked as (
    select
        first_charted,
        list,
        cohort,
        weeks_charted,
        cast(rank() over (
            partition by first_charted, list, cohort order by week_one_hours
        ) as double)
        + (count(*) over (
            partition by first_charted, list, cohort, week_one_hours
        ) - 1) / 2e0 as rx,
        cast(rank() over (
            partition by first_charted, list, cohort order by weeks_charted
        ) as double)
        + (count(*) over (
            partition by first_charted, list, cohort, weeks_charted
        ) - 1) / 2e0 as ry
    from split
    where week_one_hours is not null and weeks_charted is not null
)

select
    first_charted,
    list,
    cohort,
    count(*) as n,
    corr(rx, ry) as spearman_rho,
    avg(cast(weeks_charted as double)) as weeks_mean,
    avg(case when weeks_charted = 1 then 1e0 else 0e0 end) as share_one_week
from ranked
group by first_charted, list, cohort
order by first_charted, list, cohort
