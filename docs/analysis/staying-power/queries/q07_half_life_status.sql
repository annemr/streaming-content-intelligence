-- Survivor-bias handling: half-life status of the included runs, per list.
select
    list,
    half_life_status,
    count(*) as runs
from included
group by list, half_life_status
order by list, half_life_status
