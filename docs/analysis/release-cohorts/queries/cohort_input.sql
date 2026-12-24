-- Cohort inputs: one row per (title_key, season_key) run in the global Top 10. The year of the
-- run's first charted week, the title's IMDb match status and start year (dim_title), and the
-- Netflix season title (dim_season; null for films). IMDb values stay in the query: every saved
-- D result is an aggregate.
select
    w.title_key,
    w.season_key,
    t.match_status,
    t.imdb_start_year,
    s.season_title,
    year(w.first_week_charted) as first_charted_year
from analytics.mtr_run_weeks_charted as w
inner join analytics.dim_title as t
    on w.title_key = t.title_key
left join analytics.dim_season as s
    on w.season_key = s.season_key
