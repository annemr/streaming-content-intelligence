-- Survivor-bias handling: runs per list, and how many each exclusion removes.
select
    list,
    count(*) as runs,
    count_if(censored) as censored,
    count_if(merged_work) as merged_work,
    count_if(censored and merged_work) as censored_and_merged,
    count_if(not censored and not merged_work) as included
from runs
group by list
order by list
