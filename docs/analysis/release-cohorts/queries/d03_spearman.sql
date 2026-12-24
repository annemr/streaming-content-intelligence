-- D: Spearman rho between first-charted-week hours and weeks charted, per (list, cohort), new
-- releases and catalog titles. Average ranks (ties share the mean of their positions), as q03.
with ranked as (
    select
        list,
        cohort,
        cast(rank() over (partition by list, cohort order by week_one_hours) as double)
        + (count(*) over (partition by list, cohort, week_one_hours) - 1) / 2e0 as rx,
        cast(rank() over (partition by list, cohort order by weeks_charted) as double)
        + (count(*) over (partition by list, cohort, weeks_charted) - 1) / 2e0 as ry
    from cohorts
    where
        cohort in ('new_release', 'catalog')
        and week_one_hours is not null
        and weeks_charted is not null
)

select
    list,
    cohort,
    count(*) as n,
    corr(rx, ry) as spearman_rho
from ranked
group by list, cohort
order by list, cohort
