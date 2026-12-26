-- Metric 3, decay half-life (docs/metrics.md). Grain: one row per (title_key, season_key) run in
-- the global Top 10, within its list (a run is in one list). Quantity: weekly_hours_viewed.
-- Status, in this order: censored (charting in the data window's first or last week), too_few_weeks
-- (weeks_charted < 2), reached (linear interpolation), dropout (the exit week), dropout_unknown
-- (otherwise; null). The drop-out test follows how the exit week's list was ranked: by hours up to
-- the week ending 2023-06-11 (rank-10 hours at most half the peak hours), by views from the week
-- ending 2023-06-18 (rank-10 views at most half the run's peak views). A missing value on either
-- side, including a run with any week before 2023-06-18 (no views), gives dropout_unknown.
-- A views drop-out also needs the run's runtime to be one nonzero value in every week (views
-- falling to half shows hours falling to half only then); otherwise dropout_unknown.
with
fact as (
    select * from {{ metric_input('fct_title_week_global') }}
),

data_window as (
    select
        min(week_end) as first_week,
        max(week_end) as last_week
    from fact
),

runs as (
    select
        title_key,
        season_key,
        min(category) as category,
        count(distinct week_end) as weeks_charted,
        min(week_end) as first_week_charted,
        max(week_end) as last_week_charted,
        -- The run's highest weekly views; null when any of its weeks has no views.
        case when count(weekly_views) = count(*) then max(weekly_views) end as peak_views,
        -- True when every week has a runtime, all the same and above 0.
        count(runtime_hours) = count(*)
        and count(distinct runtime_hours) = 1
        and min(runtime_hours) > 0 as runtime_same_every_week
    from fact
    group by title_key, season_key
),

-- The peak: the highest hours; on a tie, the earliest week.
peaks as (
    select
        title_key,
        season_key,
        week_end as peak_week,
        weekly_hours_viewed as peak_hours
    from (
        select
            title_key,
            season_key,
            week_end,
            weekly_hours_viewed,
            row_number() over (
                partition by title_key, season_key
                order by weekly_hours_viewed desc, week_end asc
            ) as rn
        from fact
    ) as ranked
    where rn = 1
),

-- Weeks from the peak on; k = weeks after the peak. A week is in the decay window when every week
-- from the peak to it is charted, that is, its position among the run's weeks from the peak
-- (0-based) equals k. The first gap ends the window.
after_peak as (
    select
        f.title_key,
        f.season_key,
        f.weekly_hours_viewed as hours,
        date_diff('day', p.peak_week, f.week_end) / 7 as k,
        row_number() over (
            partition by f.title_key, f.season_key order by f.week_end
        ) - 1 as pos
    from fact as f
    inner join peaks as p
        on f.title_key = p.title_key and f.season_key = p.season_key
    where f.week_end >= p.peak_week
),

decay_window as (
    select
        title_key,
        season_key,
        k,
        hours
    from after_peak
    where k = pos
),

window_stats as (
    select
        d.title_key,
        d.season_key,
        count(*) as exit_k,  -- the window holds k = 0 .. exit_k - 1, so the exit week is k = exit_k
        min(case when d.k >= 1 and d.hours <= p.peak_hours / 2.0 then d.k end) as first_half_k
    from decay_window as d
    inner join peaks as p
        on d.title_key = p.title_key and d.season_key = p.season_key
    group by d.title_key, d.season_key
),

measured as (
    select
        r.title_key,
        r.season_key,
        r.category,
        r.weeks_charted,
        p.peak_week,
        p.peak_hours,
        r.peak_views,
        r.runtime_same_every_week,
        s.exit_k,
        s.first_half_k,
        hk.hours as hours_at_k,
        hp.hours as hours_before_k,
        r10.weekly_hours_viewed as rank10_hours_exit_week,
        r10.weekly_views as rank10_views_exit_week,
        p.peak_hours / 2.0 as half_hours,
        date_add('day', 7 * s.exit_k, p.peak_week) as exit_week,
        date_add('day', 7 * s.exit_k, p.peak_week) >= date '2023-06-18' as ranked_by_views,
        r.first_week_charted = w.first_week or r.last_week_charted = w.last_week as censored
    from runs as r
    cross join data_window as w
    inner join peaks as p
        on r.title_key = p.title_key and r.season_key = p.season_key
    inner join window_stats as s
        on r.title_key = s.title_key and r.season_key = s.season_key
    left join decay_window as hk
        on
            r.title_key = hk.title_key and r.season_key = hk.season_key
            and s.first_half_k = hk.k
    left join decay_window as hp
        on
            r.title_key = hp.title_key and r.season_key = hp.season_key
            and hp.k = s.first_half_k - 1
    left join fact as r10
        on
            r.category = r10.category and r10.weekly_rank = 10
            and r10.week_end = date_add('day', 7 * s.exit_k, p.peak_week)
),

judged as (
    select
        *,
        case
            when ranked_by_views
                then rank10_views_exit_week <= peak_views / 2.0 and runtime_same_every_week
            else rank10_hours_exit_week <= half_hours
        end as dropped_below_half
    from measured
)

select
    title_key,
    season_key,
    category,
    weeks_charted,
    peak_week,
    peak_hours,
    exit_week,
    rank10_hours_exit_week,
    peak_views,
    rank10_views_exit_week,
    case when ranked_by_views then 'views' else 'hours' end as exit_week_ranked_by,
    case
        when censored then null
        when weeks_charted < 2 then null
        when first_half_k is not null
            then
                (first_half_k - 1)
                + (hours_before_k - half_hours) / cast(hours_before_k - hours_at_k as double)
        when dropped_below_half then cast(exit_k as double)
    end as half_life_weeks,
    case
        when censored then 'censored'
        when weeks_charted < 2 then 'too_few_weeks'
        when first_half_k is not null then 'reached'
        when dropped_below_half then 'dropout'
        else 'dropout_unknown'
    end as half_life_status
from judged
