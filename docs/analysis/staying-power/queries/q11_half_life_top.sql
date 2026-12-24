-- Q2 detail: the half-life values that make up each list's top-10 set, with how many
-- included runs share each value and its competition rank (descending). Explains top-10 sets
-- larger than 10 in q06. Half-life: statuses reached and dropout.
with ranked as (
    select
        list,
        half_life_weeks,
        rank() over (partition by list order by half_life_weeks desc) as top_rank
    from included
    where half_life_status in ('reached', 'dropout')
)

select
    list,
    half_life_weeks,
    count(*) as runs,
    min(top_rank) as top_rank
from ranked
where top_rank <= 10
group by list, half_life_weeks
order by list, top_rank
