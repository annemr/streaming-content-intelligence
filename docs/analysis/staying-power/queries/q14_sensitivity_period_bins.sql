-- Sensitivity: the Q1 quintile bins (q05) split by when the run first charted, before the week
-- ending 2023-06-18 or from it (as q13). Bins within (first_charted, list):
-- bin = floor(5 (r - 1) / n) + 1, r = competition rank of week-one hours (ascending). Median:
-- linear interpolation, pos = 1 + 0.5 (n - 1) over sorted values.
with split as (
    select
        i.list,
        i.week_one_hours,
        i.weeks_charted,
        case
            when i.first_week_charted < date '2023-06-18' then 'before 2023-06-18'
            else 'from 2023-06-18'
        end as first_charted
    from included as i
    where i.week_one_hours is not null
),

binned as (
    select
        first_charted,
        list,
        week_one_hours as x,
        weeks_charted as y,
        cast(floor(
            5 * (rank() over (partition by first_charted, list order by week_one_hours) - 1)
            / cast(count(*) over (partition by first_charted, list) as double)
        ) as integer) + 1 as bin
    from split
),

ordered as (
    select
        first_charted,
        list,
        bin,
        x,
        cast(y as double) as y,
        row_number() over (partition by first_charted, list, bin order by y) as rn,
        count(*) over (partition by first_charted, list, bin) as n
    from binned
)

select
    first_charted,
    list,
    bin,
    max(n) as n,
    min(x) as week_one_hours_min,
    max(x) as week_one_hours_max,
    max(case when rn = floor(1 + 0.5e0 * (n - 1)) then y end)
    + (1 + 0.5e0 * (max(n) - 1) - floor(1 + 0.5e0 * (max(n) - 1)))
    * coalesce(
        max(case when rn = floor(1 + 0.5e0 * (n - 1)) + 1 then y end)
        - max(case when rn = floor(1 + 0.5e0 * (n - 1)) then y end), 0
    ) as weeks_median
from ordered
group by first_charted, list, bin
order by first_charted, list, bin
