-- D: weeks charted by quintile of first-charted-week hours, per (list, cohort), new releases and
-- catalog titles. bin = floor(5 (r - 1) / n) + 1 within (list, cohort), r = competition rank of
-- the hours (ascending), so tied hours share a bin (as q05). Quartiles and the single-week
-- share as d02.
with binned as (
    select
        list,
        cohort,
        week_one_hours as x,
        weeks_charted as y,
        cast(floor(
            5 * (rank() over (partition by list, cohort order by week_one_hours) - 1)
            / cast(count(*) over (partition by list, cohort) as double)
        ) as integer) + 1 as bin
    from cohorts
    where cohort in ('new_release', 'catalog') and week_one_hours is not null
),

ordered as (
    select
        list,
        cohort,
        bin,
        x,
        cast(y as double) as y,
        row_number() over (partition by list, cohort, bin order by y) as rn,
        count(*) over (partition by list, cohort, bin) as n
    from binned
)

select
    list,
    cohort,
    bin,
    max(n) as n,
    min(x) as hours_min,
    max(x) as hours_max,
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
group by list, cohort, bin
order by list, cohort, bin
