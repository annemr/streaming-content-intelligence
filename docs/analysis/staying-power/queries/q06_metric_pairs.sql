-- Q2: how the choice of metric changes the ranking, per list, included runs.
-- For each pair of metrics, over the runs that have both values:
--   spearman_rho: Pearson correlation of average ranks;
--   top_a, top_b: runs with competition rank <= 10 (descending) by each metric;
--   top_both: runs in both top-10 sets.
-- Metrics: week-one hours, weeks charted, half-life (reached or
-- dropout), peak weekly hours, total hours over the run, country reach, week-one views.
with long_values as (
    select
        list,
        title_key,
        season_key,
        1 as mi,
        'week_one_hours' as metric,
        cast(week_one_hours as double) as v
    from included
    union all
    select
        list,
        title_key,
        season_key,
        2 as mi,
        'weeks_charted' as metric,
        cast(weeks_charted as double) as v
    from included
    union all
    select
        list,
        title_key,
        season_key,
        3 as mi,
        'half_life_weeks' as metric,
        half_life_weeks as v
    from included
    where half_life_status in ('reached', 'dropout')
    union all
    select
        list,
        title_key,
        season_key,
        4 as mi,
        'peak_hours' as metric,
        cast(peak_hours as double) as v
    from included
    union all
    select
        list,
        title_key,
        season_key,
        5 as mi,
        'total_hours' as metric,
        cast(total_hours as double) as v
    from included
    union all
    select
        list,
        title_key,
        season_key,
        6 as mi,
        'country_reach' as metric,
        cast(country_reach as double) as v
    from included
    union all
    select
        list,
        title_key,
        season_key,
        7 as mi,
        'week_one_views' as metric,
        cast(week_one_views as double) as v
    from included
),

pairs as (
    select
        a.list,
        a.mi as idx_a,
        b.mi as idx_b,
        a.metric as metric_a,
        b.metric as metric_b,
        a.v as va,
        b.v as vb
    from long_values as a
    inner join long_values as b
        on
            a.list = b.list
            and a.title_key = b.title_key
            and a.season_key = b.season_key
            and a.mi < b.mi
    where a.v is not null and b.v is not null
),

ranked as (
    select
        list,
        idx_a,
        idx_b,
        metric_a,
        metric_b,
        cast(rank() over (partition by list, idx_a, idx_b order by va) as double)
        + (count(*) over (partition by list, idx_a, idx_b, va) - 1) / 2e0 as ra,
        cast(rank() over (partition by list, idx_a, idx_b order by vb) as double)
        + (count(*) over (partition by list, idx_a, idx_b, vb) - 1) / 2e0 as rb,
        rank() over (partition by list, idx_a, idx_b order by va desc) as top_rank_a,
        rank() over (partition by list, idx_a, idx_b order by vb desc) as top_rank_b
    from pairs
)

select
    list,
    metric_a,
    metric_b,
    count(*) as n,
    corr(ra, rb) as spearman_rho,
    count_if(top_rank_a <= 10) as top_a,
    count_if(top_rank_b <= 10) as top_b,
    count_if(top_rank_a <= 10 and top_rank_b <= 10) as top_both
from ranked
group by list, idx_a, idx_b, metric_a, metric_b
order by list, idx_a, idx_b
