-- Survivor-bias handling: week-one hours of included runs with a half-life (reached or
-- dropout) and without one (too_few_weeks, dropout_unknown), per list.
-- Quartiles: linear interpolation, pos = 1 + p (n - 1) over sorted values.
with ordered as (
    select
        list,
        cast(week_one_hours as double) as x,
        half_life_status in ('reached', 'dropout') as has_half_life,
        row_number() over (
            partition by list, half_life_status in ('reached', 'dropout')
            order by week_one_hours
        ) as rn,
        count(*) over (partition by list, half_life_status in ('reached', 'dropout')) as n
    from included
    where week_one_hours is not null
)

select
    list,
    has_half_life,
    max(n) as n,
    max(case when rn = floor(1 + 0.25e0 * (n - 1)) then x end)
    + (1 + 0.25e0 * (max(n) - 1) - floor(1 + 0.25e0 * (max(n) - 1)))
    * coalesce(
        max(case when rn = floor(1 + 0.25e0 * (n - 1)) + 1 then x end)
        - max(case when rn = floor(1 + 0.25e0 * (n - 1)) then x end), 0
    ) as hours_q1,
    max(case when rn = floor(1 + 0.5e0 * (n - 1)) then x end)
    + (1 + 0.5e0 * (max(n) - 1) - floor(1 + 0.5e0 * (max(n) - 1)))
    * coalesce(
        max(case when rn = floor(1 + 0.5e0 * (n - 1)) + 1 then x end)
        - max(case when rn = floor(1 + 0.5e0 * (n - 1)) then x end), 0
    ) as hours_median,
    max(case when rn = floor(1 + 0.75e0 * (n - 1)) then x end)
    + (1 + 0.75e0 * (max(n) - 1) - floor(1 + 0.75e0 * (max(n) - 1)))
    * coalesce(
        max(case when rn = floor(1 + 0.75e0 * (n - 1)) + 1 then x end)
        - max(case when rn = floor(1 + 0.75e0 * (n - 1)) then x end), 0
    ) as hours_q3
from ordered
group by list, has_half_life
order by list, has_half_life
