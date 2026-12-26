-- D sensitivity: the new-release boundary moved. Among the runs D compares (new releases and
-- catalog titles), gap = year of the first charted week - IMDb start year, regrouped three ways:
-- same year only (new release gap 0, catalog gap >= 1), the main rule (gap 0 or 1, catalog
-- >= 2), and up to 2 years (gap 0 to 2, catalog >= 3). Per (rule, list, cohort): n, Spearman rho
-- of first-charted-week hours against weeks charted (average ranks, as d03), mean weeks charted,
-- and the share of runs charting 1 week only.
with gapped as (
    select
        k.list,
        k.week_one_hours,
        k.weeks_charted,
        c.first_charted_year - c.imdb_start_year as gap
    from cohorts as k
    inner join cohort_input as c
        on k.title_key = c.title_key and k.season_key = c.season_key
    where k.cohort in ('new_release', 'catalog')
),

regrouped as (
    select
        '1 same year' as new_release_rule,
        list,
        week_one_hours,
        weeks_charted,
        case when gap = 0 then 'new_release' else 'catalog' end as cohort
    from gapped
    union all
    select
        '2 main: gap 0 or 1' as new_release_rule,
        list,
        week_one_hours,
        weeks_charted,
        case when gap <= 1 then 'new_release' else 'catalog' end as cohort
    from gapped
    union all
    select
        '3 up to 2 years' as new_release_rule,
        list,
        week_one_hours,
        weeks_charted,
        case when gap <= 2 then 'new_release' else 'catalog' end as cohort
    from gapped
),

ranked as (
    select
        new_release_rule,
        list,
        cohort,
        weeks_charted,
        cast(rank() over (
            partition by new_release_rule, list, cohort order by week_one_hours
        ) as double)
        + (count(*) over (
            partition by new_release_rule, list, cohort, week_one_hours
        ) - 1) / 2e0 as rx,
        cast(rank() over (
            partition by new_release_rule, list, cohort order by weeks_charted
        ) as double)
        + (count(*) over (
            partition by new_release_rule, list, cohort, weeks_charted
        ) - 1) / 2e0 as ry
    from regrouped
    where week_one_hours is not null and weeks_charted is not null
)

select
    new_release_rule,
    list,
    cohort,
    count(*) as n,
    corr(rx, ry) as spearman_rho,
    avg(cast(weeks_charted as double)) as weeks_mean,
    avg(case when weeks_charted = 1 then 1e0 else 0e0 end) as share_one_week
from ranked
group by new_release_rule, list, cohort
order by new_release_rule, list, cohort
