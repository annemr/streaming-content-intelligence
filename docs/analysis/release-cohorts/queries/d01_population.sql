-- D: how many included runs fall in each cohort, per list. usable = new_release + catalog, the
-- runs the cohort results use.
select
    list,
    count(*) as included,
    count_if(cohort = 'unmatched') as unmatched_runs,
    count_if(cohort = 'later_season') as later_season,
    count_if(cohort = 'before_start') as before_start,
    count_if(cohort = 'new_release') as new_release,
    count_if(cohort = 'catalog') as catalog_titles,
    count_if(cohort in ('new_release', 'catalog')) as usable
from cohorts
group by list
order by list
