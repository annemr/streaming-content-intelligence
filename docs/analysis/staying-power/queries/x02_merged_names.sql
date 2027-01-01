-- Cross-check of the merged-work exclusion: the show titles of every run that has a row
-- where Netflix's running count differs from the recomputed one (rpt_cumulative_weeks_differences,
-- the source of the 6 names in docs/limitations.md), with the number of such rows.
select
    f.show_title,
    f.category as list,
    count(*) as difference_rows
from analysis_pinned.rpt_cumulative_weeks_differences as d
inner join analysis_pinned.fct_title_week_global as f
    on
        d.title_key = f.title_key
        and d.season_key = f.season_key
        and d.week_end = f.week_end
group by f.show_title, f.category
order by f.show_title, f.category
