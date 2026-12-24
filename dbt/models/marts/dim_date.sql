-- Grain: one row per day. Top 10 weeks run Monday to Sunday and the data's `week`
-- is the Sunday, so each day carries week_end (the Sunday ending its
-- week) and week_start (that week's Monday), and its half-year (WWW report period label).
-- Range: the Monday of the first Top 10 week (or the first report_start, if earlier) to the last
-- Top 10 week or report_end, whichever is later.
with top10_weeks as (
    select
        min(week) as min_week,
        max(week) as max_week
    from {{ ref('stg_netflix_top10_global') }}
),

www_periods as (
    select
        min(report_start) as min_start,
        max(report_end) as max_end
    from {{ ref('stg_netflix_www_titles') }}
),

bounds as (
    select
        least(
            coalesce(date_add('day', -6, g.min_week), w.min_start),
            coalesce(w.min_start, date_add('day', -6, g.min_week))
        ) as first_day,
        greatest(coalesce(g.max_week, w.max_end), coalesce(w.max_end, g.max_week)) as last_day
    from top10_weeks as g
    cross join www_periods as w
),

days as (
    select d.date_day
    from bounds
    cross join unnest(sequence(bounds.first_day, bounds.last_day)) as d (date_day)
)

select
    date_day,
    date_add('day', -6, date_add('day', 7 - day_of_week(date_day), date_day)) as week_start,
    date_add('day', 7 - day_of_week(date_day), date_day) as week_end,
    cast(year(date_day) as varchar) || 'H' || if(month(date_day) <= 6, '1', '2') as half_year,
    year(date_day) as calendar_year
from days
