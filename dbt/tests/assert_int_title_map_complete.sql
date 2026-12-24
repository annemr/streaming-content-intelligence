-- int_title_map keeps every matcher string: its Top 10 part is an inner join
-- to the resolved title keys, so a string whose (show, content type) has no key would vanish.
-- Returns a row when the counts differ.
-- warn on the dev sample (raw_dev): it reads the full matcher output, so Top 10
-- strings of shows outside the sample have no key there by design; the count is still reported.
-- Dagster: attached to int_title_map (dagster-dbt 0.29.30 meta.dagster.ref, asset_utils
-- get_asset_check_key_for_test), so it runs after int_title_map is rebuilt, not inside the matcher
-- step, where a new Netflix week made it compare the new matcher output with the old map.
{{ config(
    severity=('error' if var('raw_schema') == 'raw' else 'warn'),
    meta={'dagster': {'ref': {'name': 'int_title_map'}}}
) }}
with expected as (
    select count(*) as n from {{ source('matching', 'title_match') }}
),

built as (
    select count(*) as n from {{ ref('int_title_map') }}
)

select
    e.n as title_match_rows,
    b.n as int_title_map_rows
from expected as e
cross join built as b
where e.n <> b.n
