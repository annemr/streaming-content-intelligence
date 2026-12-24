-- Grain: one row per (report_period, sheet_name, sheet_row): the title rows of What We Watched,
-- from the newest load of each report period (R1). Header rows, the report title and footnotes are
-- dropped. The "Other Shows" / "Other Movies" total rows stay, flagged by is_other_row (R6c): every
-- downstream title count must exclude them. Rules R1, R4, R6, R6a, R8: dbt/macros/staging.sql.
with periods as (
    select
        *,
        regexp_extract(_source_file, '{{ www_period_regex() }}', 1) as period_year,
        regexp_extract(_source_file, '{{ www_period_regex() }}', 2) as period_half
    from {{ source('raw', 'netflix_www') }}
),

newest as (
    select
        *,
        max(_loaded_at) over (partition by period_year, period_half) as newest_loaded_at
    from periods
),

latest as (
    select * from newest
    where _loaded_at = newest_loaded_at
),

title_rows as (
    select
        *,
        coalesce(col_f, '') as runtime_text,
        strpos(col_b, ' // ') as split_at,
        case period_half when 'Jan-Jun' then 'H1' when 'Jul-Dec' then 'H2' end as half_label,
        case period_half when 'Jan-Jun' then '-01-01' when 'Jul-Dec' then '-07-01' end as start_day,
        case period_half when 'Jan-Jun' then '-06-30' when 'Jul-Dec' then '-12-31' end as end_day
    from latest
    where coalesce(col_b, '') <> '' and regexp_like(coalesce(col_e, ''), '^[0-9]+$')
)

select
    period_year || half_label as report_period,
    cast(period_year || start_day as date) as report_start,
    cast(period_year || end_day as date) as report_end,
    sheet_name,
    cast(sheet_row as integer) as sheet_row,
    case
        when sheet_name in ('Film', 'Movies') then 'film'
        when sheet_name in ('TV', 'Shows') then 'tv'
        when sheet_name = 'Engagement' then null
        else cast({{ fail_on('sheet_name', 'sheet_name', 'integer') }} as varchar)
    end as content_type,
    col_b as title,
    case when split_at > 0 then substr(col_b, 1, split_at - 1) else col_b end as title_english,
    case when split_at > 0 then substr(col_b, split_at + 4) end as title_original,
    col_b in ('Other Shows', 'Other Movies') as is_other_row,
    case col_c
        when 'Yes' then true
        when 'No' then false
        when '*' then null
        else {{ fail_on('available_globally', 'col_c', 'boolean') }}
    end as available_globally,
    case
        when coalesce(col_d, '') in ('', '*') then null
        else cast(col_d as date)
    end as release_date,
    cast(col_e as bigint) as hours_viewed,
    case
        when runtime_text in ('', '*') then null
        when regexp_like(runtime_text, '^[0-9]+:[0-9]{2}\*?$')
            then
                cast(regexp_extract(runtime_text, '^([0-9]+):', 1) as integer) * 60
                + cast(regexp_extract(runtime_text, ':([0-9]{2})', 1) as integer)
        else {{ fail_on('runtime', 'col_f', 'integer') }}
    end as runtime_minutes,
    strpos(runtime_text, '*') > 0 as runtime_flagged,
    case
        when coalesce(col_g, '') in ('', '*') then null
        else cast(col_g as bigint)
    end as views,
    _load_id,
    _loaded_at
from title_rows
