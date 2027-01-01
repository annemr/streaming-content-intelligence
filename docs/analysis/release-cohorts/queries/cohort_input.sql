-- Cohort inputs: one row per (title_key, season_key) run in the global Top 10. The year of the
-- run's first charted week, the title's IMDb match status and start year (dim_title), and the
-- Netflix season title (dim_season; null for films). IMDb values stay in the query: every saved
-- D result is an aggregate. A later work of a key (work_number > 1) has no start year: the
-- IMDb match is by title and belongs to the first work, so the run is out of D.
select
    w.title_key,
    w.season_key,
    t.match_status,
    s.season_title,
    case when coalesce(s.work_number, 1) = 1 then t.imdb_start_year end as imdb_start_year,
    year(w.first_week_charted) as first_charted_year
from analysis_pinned.mtr_run_weeks_charted as w
inner join analysis_pinned.dim_title as t
    on w.title_key = t.title_key
left join analysis_pinned.dim_season as s
    on w.season_key = s.season_key
