with typed as (
    select
        title_id,
        week_start,
        hours_viewed,
        trim(title) as title,
        case
            when trim(runtime_hours) = 'N/A' then null
            else cast(runtime_hours as double)
        end as runtime_hours
    from {{ ref('sample_title_weeks') }}
)

select
    title_id,
    title,
    week_start,
    hours_viewed,
    runtime_hours,
    cast(title_id as varchar) || '|' || cast(week_start as varchar) as title_week_key,
    round(hours_viewed / runtime_hours, 1) as views
from typed
