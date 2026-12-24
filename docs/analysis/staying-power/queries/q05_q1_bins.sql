-- Q1: weeks charted by week-one-hours quintile, per list, included runs.
-- bin = floor(5 (r - 1) / n) + 1, r = competition rank of week-one hours (ascending), so tied
-- hours share a bin. Quartiles: linear interpolation, pos = 1 + p (n - 1) over sorted values.
with binned as (
    select
        list,
        week_one_hours as x,
        weeks_charted as y,
        cast(floor(
            5 * (rank() over (partition by list order by week_one_hours) - 1)
            / cast(count(*) over (partition by list) as double)
        ) as integer) + 1 as bin
    from included
    where week_one_hours is not null
),

ordered as (
    select
        list,
        bin,
        x,
        cast(y as double) as y,
        row_number() over (partition by list, bin order by y) as rn,
        count(*) over (partition by list, bin) as n
    from binned
)

select
    list,
    bin,
    max(n) as n,
    min(x) as week_one_hours_min,
    max(x) as week_one_hours_max,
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
    ) as weeks_q3
from ordered
group by list, bin
order by list, bin
