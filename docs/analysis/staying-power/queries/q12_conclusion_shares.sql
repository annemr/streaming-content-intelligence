-- Conclusion support: per list, the share of included runs with a half-life (status
-- reached or dropout, as in q03) and the share charting exactly one week.
select
    list,
    count(*) as runs,
    count_if(half_life_status in ('reached', 'dropout')) as with_half_life,
    cast(count_if(half_life_status in ('reached', 'dropout')) as double)
    / count(*) as share_with_half_life,
    count_if(weeks_charted = 1) as one_week_runs,
    cast(count_if(weeks_charted = 1) as double) / count(*) as share_one_week
from included
group by list
order by list
