-- Fact: rows of past weeks (up to 2026-11-29, the last week of the earlier load) that
-- differ between the two Netflix Top 10 loads, counted both ways, per list.
-- earlier = netflix_top10_global-37fbd92dcf9b8c43 (to 2026-11-29),
-- later = netflix_top10_global-678d351229928c6f (to 2026-12-06, loaded by the weekly refresh).
with earlier as (
    select
        week,
        category,
        weekly_rank,
        show_title,
        season_title,
        weekly_hours_viewed,
        runtime,
        weekly_views,
        cumulative_weeks_in_top_10
    from analysis_pinned.raw_netflix_top10_global
    where _load_id = 'netflix_top10_global-37fbd92dcf9b8c43'
),

later as (
    select
        week,
        category,
        weekly_rank,
        show_title,
        season_title,
        weekly_hours_viewed,
        runtime,
        weekly_views,
        cumulative_weeks_in_top_10
    from analysis_pinned.raw_netflix_top10_global
    where
        _load_id = 'netflix_top10_global-678d351229928c6f'
        and week <= '2026-11-29'
),

only_later as (
    select * from later
    except
    select * from earlier
),

only_earlier as (
    select * from earlier
    except
    select * from later
)

select
    'in later load only' as direction,
    category,
    count(*) as rows_
from only_later
group by category
union all
select
    'in earlier load only' as direction,
    category,
    count(*) as rows_
from only_earlier
group by category
order by direction, category
