-- Fact: the data window of the global Top 10 used by the run.
select
    min(week_end) as first_week,
    max(week_end) as last_week,
    count(distinct week_end) as weeks,
    count(*) as rows_
from analysis_pinned.fct_title_week_global
