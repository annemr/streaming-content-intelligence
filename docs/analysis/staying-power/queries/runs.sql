-- Population: one row per (title_key, season_key) run in the global Top 10, in its list.
-- Netflix fields only (no IMDb values). Columns must equal analysis.staying_power.RUNS_COLUMNS.
-- week_one_hours: hours in the run's first charted week. week_one_views: metric 1 in that week
-- (null before 2023-06-18). half_life_weeks: metric 3. country_reach: metric 4.
-- censored: charting in the first or last week of the data window (metric 2 flags).
-- merged_work: false for every run since 2026-12-31: the fact tables split a key's works (Netflix's
-- running count restarting at 1), so no run holds two works. Kept so the exclusion stays visible.
-- first_week_charted: the run's first charted week (metric 2), for the sensitivity split.
with run_hours as (
    select
        title_key,
        season_key,
        max(weekly_hours_viewed) as peak_hours,
        sum(weekly_hours_viewed) as total_hours
    from analysis_pinned.fct_title_week_global
    group by title_key, season_key
)

-- merged_work is a constant kept last, so the columns keep the order of RUNS_COLUMNS.
select  -- noqa: ST06
    w.category as list,
    w.title_key,
    w.season_key,
    f1.show_title,
    f1.language_group,
    w.content_type,
    f1.weekly_hours_viewed as week_one_hours,
    a.peak_hours,
    a.total_hours,
    w.weeks_charted,
    h.half_life_weeks,
    h.half_life_status,
    c.country_reach,
    v.runtime_normalized_views as week_one_views,
    w.first_week_charted,
    (w.charting_in_first_week or w.charting_in_last_week) as censored,
    cast(false as boolean) as merged_work
from analysis_pinned.mtr_run_weeks_charted as w
inner join analysis_pinned.fct_title_week_global as f1
    on
        w.title_key = f1.title_key
        and w.season_key = f1.season_key
        and w.first_week_charted = f1.week_end
inner join run_hours as a
    on w.title_key = a.title_key and w.season_key = a.season_key
inner join analysis_pinned.mtr_run_half_life as h
    on w.title_key = h.title_key and w.season_key = h.season_key
inner join analysis_pinned.mtr_run_country_reach as c
    on w.title_key = c.title_key and w.season_key = c.season_key
left join analysis_pinned.mtr_title_week_views as v
    on
        w.title_key = v.title_key
        and w.season_key = v.season_key
        and w.first_week_charted = v.week_end
