-- A (title_key, season_key) run is in exactly one global Top 10 list. Weeks charted
-- and the half-life take the run's list with min(category), and the half-life's drop-out rule reads
-- that list's rank-10 row, so a run in two lists would silently pick one.
select
    title_key,
    season_key,
    count(distinct category) as lists
from {{ metric_input('fct_title_week_global') }}
group by title_key, season_key
having count(distinct category) > 1
