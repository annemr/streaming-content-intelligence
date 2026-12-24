-- Grain: one row per What We Watched half-year report period.
select distinct
    report_period,
    report_start,
    report_end
from {{ ref('stg_netflix_www_titles') }}
