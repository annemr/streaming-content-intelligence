-- Prediction 3: weeks charted per list, included runs. The four lists are Films and TV,
-- each English and Non-English. Quartiles: linear interpolation, pos = 1 + p (n - 1).
with ordered as (
    select
        list,
        cast(weeks_charted as double) as y,
        row_number() over (partition by list order by weeks_charted) as rn,
        count(*) over (partition by list) as n
    from included
)

select
    list,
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
    ) as weeks_q3
from ordered
group by list
order by list
