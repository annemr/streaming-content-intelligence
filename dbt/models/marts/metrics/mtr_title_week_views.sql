-- Metric 1, runtime-normalized views (docs/metrics.md). Grain: one row per (week_end, category,
-- weekly_rank) of the global Top 10 from the week ending 2023-06-18, that is, one (title, season)
-- in one week of one list. Netflix's weekly_views as published (null only when it is null);
-- runtime_missing flags runtime 0 or null; competition rank within (week, list) over non-null.
select
    week_end,
    category,
    weekly_rank,
    title_key,
    season_key,
    content_type,
    weekly_views as runtime_normalized_views,
    coalesce(runtime_hours = 0, true) as runtime_missing,
    case
        when weekly_views is not null
            then rank() over (
                partition by week_end, category, weekly_views is null
                order by weekly_views desc
            )
    end as views_rank
from {{ metric_input('fct_title_week_global') }}
where week_end >= date '2023-06-18'
