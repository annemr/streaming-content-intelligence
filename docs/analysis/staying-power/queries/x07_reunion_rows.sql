-- Fact: every global Top 10 row of "The Reunion", with Netflix's running count and the
-- recomputed one (mtr_title_week_running_weeks), and the run's weeks charted and half-life
-- status.
select
    f.week_end,
    f.category,
    f.weekly_rank,
    f.runtime_hours,
    f.cumulative_weeks_in_top_10 as netflix_running_count,
    r.cumulative_weeks_recomputed as recomputed_running_count,
    w.weeks_charted,
    h.half_life_status
from analysis_pinned.fct_title_week_global as f
inner join analysis_pinned.mtr_title_week_running_weeks as r
    on
        f.title_key = r.title_key
        and f.season_key = r.season_key
        and f.week_end = r.week_end
inner join analysis_pinned.mtr_run_weeks_charted as w
    on f.title_key = w.title_key and f.season_key = w.season_key
inner join analysis_pinned.mtr_run_half_life as h
    on f.title_key = h.title_key and f.season_key = h.season_key
where f.show_title = 'The Reunion'
order by f.week_end
