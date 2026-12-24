-- The runs excluded as merged-work titles, per title and list.
select
    show_title,
    list,
    count(*) as runs,
    count_if(censored) as censored_runs
from runs
where merged_work
group by show_title, list
order by show_title, list
