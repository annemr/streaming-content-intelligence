-- D: weeks charted per (list, cohort), new releases and catalog titles. Quartiles: linear
-- interpolation, pos = 1 + p (n - 1) over sorted values (as q10). share_one_week: runs with
-- weeks_charted = 1.
with ordered as (
    select
        list,
        cohort,
        cast(weeks_charted as double) as y,
        row_number() over (partition by list, cohort order by weeks_charted) as rn,
        count(*) over (partition by list, cohort) as n
    from cohorts
    where cohort in ('new_release', 'catalog')
)

select
    list,
    cohort,
    max(n) as n,
    avg(y) as weeks_mean,
    max(case when rn = floor(1 + 0.25e0 * (n - 1)) then y end)
    + (1 + 0.25e0 * (max(n) - 1) - floor(1 + 0.25e0 * (max(n) - 1)))
    * coalesce(
        max(case when rn = floor(1 + 0.25e0 * (n - 1)) + 1 then y end)
        - max(case when rn = floor(1 + 0.25e0 * (n - 1)) then y end), 0
    ) as weeks_q1,
    max(case when rn = floor(1 + 0.5e0 * (n - 1)) then y end)
    + (1 + 0.5e0 * (max(n) - 1) - floor(1 + 0.5e0 * (max(n) - 1)))
    * coalesce(
        max(case when rn = floor(1 + 0.5e0 * (n - 1)) + 1 then y end)
        - max(case when rn = floor(1 + 0.5e0 * (n - 1)) then y end), 0
    ) as weeks_median,
    max(case when rn = floor(1 + 0.75e0 * (n - 1)) then y end)
    + (1 + 0.75e0 * (max(n) - 1) - floor(1 + 0.75e0 * (max(n) - 1)))
    * coalesce(
        max(case when rn = floor(1 + 0.75e0 * (n - 1)) + 1 then y end)
        - max(case when rn = floor(1 + 0.75e0 * (n - 1)) then y end), 0
    ) as weeks_q3,
    count_if(y = 1) / cast(max(n) as double) as share_one_week
from ordered
group by list, cohort
order by list, cohort
