-- Metric 4, country reach (docs/metrics.md). Grain: one row per (title_key, season_key) found in
-- the country lists or the global Top 10. country_reach = distinct countries where the run is in a
-- country list, any rank and week (0 for a run only in the global list); countries_listed = rows
-- of dim_country (shown as "n of <countries_listed>").
with
runs as (
    select
        title_key,
        season_key
    from {{ metric_input('fct_title_week_country_rank') }}
    union distinct
    select
        title_key,
        season_key
    from {{ metric_input('fct_title_week_global') }}
),

reach as (
    select
        title_key,
        season_key,
        count(distinct country_iso2) as country_reach
    from {{ metric_input('fct_title_week_country_rank') }}
    group by title_key, season_key
),

listed as (
    select count(*) as countries_listed from {{ metric_input('dim_country') }}
)

select
    r.title_key,
    r.season_key,
    l.countries_listed,
    coalesce(c.country_reach, 0) as country_reach
from runs as r
cross join listed as l
left join reach as c
    on r.title_key = c.title_key and r.season_key = c.season_key
