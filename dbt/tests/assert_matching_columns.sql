{{ config(tags=['matcher_output']) }}
-- Data contract, schema: the matcher's two tables have exactly these columns and types (the
-- matcher writes them, so dbt cannot enforce a contract on them; this test fails on any drift).
{%- set tm = source('matching', 'title_match') %}
{%- set link = source('matching', 'top10_www_link') %}
with expected (table_name, column_name, data_type) as (
    values
    ('title_match', 'netflix_key', 'varchar'),
    ('title_match', 'netflix_source', 'varchar'),
    ('title_match', 'title_a', 'varchar'),
    ('title_match', 'title_b', 'varchar'),
    ('title_match', 'content_types', 'varchar'),
    ('title_match', 'in_global', 'boolean'),
    ('title_match', 'in_countries', 'boolean'),
    ('title_match', 'first_week', 'date'),
    ('title_match', 'status', 'varchar'),
    ('title_match', 'reason', 'varchar'),
    ('title_match', 'tconst', 'varchar'),
    ('title_match', 'stage', 'integer'),
    ('title_match', 'matched_field', 'varchar'),
    ('title_match', 'score', 'double'),
    ('title_match', 'season_number', 'integer'),
    ('title_match', 'season_in_imdb', 'boolean'),
    ('title_match', 'candidates', 'varchar'),
    ('title_match', 'imdb_load_id', 'varchar'),
    ('title_match', 'matched_at', 'timestamp(6) with time zone'),
    ('top10_www_link', 'netflix_key', 'varchar'),
    ('top10_www_link', 'show_title', 'varchar'),
    ('top10_www_link', 'season_title', 'varchar'),
    ('top10_www_link', 'content_type', 'varchar'),
    ('top10_www_link', 'link_kind', 'varchar'),
    ('top10_www_link', 'www_titles', 'varchar')
),

actual as (
    select
        table_name,
        column_name,
        data_type
    from {{ tm.database }}.information_schema.columns
    where
        table_schema = '{{ tm.schema }}'
        and table_name in ('{{ tm.identifier }}', '{{ link.identifier }}')
)

select
    e.table_name as expected_table,
    e.column_name as expected_column,
    e.data_type as expected_type,
    a.table_name as actual_table,
    a.column_name as actual_column,
    a.data_type as actual_type
from expected as e
full outer join actual as a
    on e.table_name = a.table_name and e.column_name = a.column_name
where e.data_type is distinct from a.data_type
