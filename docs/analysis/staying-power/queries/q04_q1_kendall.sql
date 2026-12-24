-- Q1: Kendall tau-b between week-one hours and staying power, per list, included runs.
-- tau-b = (concordant - discordant) / sqrt((n0 - tied_x)(n0 - tied_y)), n0 = n(n - 1)/2,
-- over every unordered pair of runs (self-join on id_a < id_b).
with pairs as (
    select
        list,
        'weeks_charted' as staying,
        cast(week_one_hours as double) as x,
        cast(weeks_charted as double) as y,
        title_key,
        season_key
    from included
    union all
    select
        list,
        'half_life_weeks' as staying,
        cast(week_one_hours as double) as x,
        half_life_weeks as y,
        title_key,
        season_key
    from included
    where half_life_status in ('reached', 'dropout')
),

numbered as (
    select
        list,
        staying,
        x,
        y,
        row_number() over (partition by list, staying order by title_key, season_key) as id
    from pairs
    where x is not null and y is not null
),

counted as (
    select
        list,
        staying,
        count(*) as n
    from numbered
    group by list, staying
),

pair_sums as (
    select
        a.list,
        a.staying,
        count(*) as n0,
        sum(sign(a.x - b.x) * sign(a.y - b.y)) as s,
        count_if(a.x = b.x) as tied_x,
        count_if(a.y = b.y) as tied_y
    from numbered as a
    inner join numbered as b
        on a.list = b.list and a.staying = b.staying and a.id < b.id
    group by a.list, a.staying
)

select
    c.list,
    c.staying,
    c.n,
    p.s / sqrt(cast((p.n0 - p.tied_x) as double) * (p.n0 - p.tied_y)) as kendall_tau_b
from counted as c
inner join pair_sums as p
    on c.list = p.list and c.staying = p.staying
order by c.list, c.staying
