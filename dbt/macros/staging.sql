{#- Staging helpers. The staging rules: R1 latest load (IMDb: the newest complete ingest run);
    R2 unquoting of Top 10 text; R3 N/A and empty to NULL; R4 types and names; R5 Top 10
    derived columns; R6 What We Watched data rows (R6a: the report period comes from the file
    name; R6c: the other-row totals stay, flagged); R7 freshness; R8 grain and keys. -#}

{#- R1: the rows of the newest load of a raw table (highest _loaded_at). Top 10 files are full
    snapshots, so the newest load is the whole current history. -#}
{% macro latest_load(relation) -%}
    select * from {{ relation }}
    where _loaded_at = (select max(_loaded_at) from {{ relation }})
{%- endmacro %}

{#- R2: CSV unquoting of a Top 10 text value. A value that starts and ends with a double quote loses
    the outer quotes, and each doubled quote inside becomes one. Other values pass unchanged. The
    source test well_formed_csv_quotes fails the build first if a quoted value is malformed. -#}
{% macro unquote_csv(col) -%}
    case
        when {{ col }} like '"%"'
            then replace(substr({{ col }}, 2, length({{ col }}) - 2), '""', '"')
        else {{ col }}
    end
{%- endmacro %}

{#- R4: a value no rule covers fails the query, naming the column and the value (a cast of the
    message to the target type always fails; NULL is shown as <NULL>). -#}
{% macro fail_on(label, col, data_type) -%}
    cast('staging: unexpected {{ label }}: ' || coalesce({{ col }}, '<NULL>') as {{ data_type }})
{%- endmacro %}

{#- R6a: the What We Watched report period in a file name, such as 2025Jul-Dec. Anchored to the
    file name (after the last slash); whatever follows the period (a re-download suffix like __6_)
    does not matter. The source test on _source_file fails the build if a name does not match. -#}
{% macro www_period_regex() -%}
    (20[0-9]{2})(Jan-Jun|Jul-Dec)[^/]*$
{%- endmacro %}

{#- R1 (IMDb): the four IMDb raw tables loaded together by one ingest run. -#}
{% macro imdb_tables() -%}
    'imdb_title_basics', 'imdb_title_episode', 'imdb_title_ratings', 'imdb_title_akas'
{%- endmacro %}

{#- R1 (IMDb): the files of every IMDb ingest run, one
    row per manifest row. A run is a filter set (derived_from.filter_set). A `loaded` row names
    its own load; a `reused` row (extract byte-identical to a loaded one, no rows copied) names
    the existing load in derived_from.reuses. Same rules as ingestion/imdb_runs.py. -#}
{% macro imdb_run_files() -%}
    select
        json_extract_scalar(rf.derived_from, '$.filter_set') as filter_set,
        rf.source,
        rf.kind,
        case
            when rf.kind = 'reused' then json_extract_scalar(rf.derived_from, '$.reuses')
            else rf.load_id
        end as target_load_id,
        rf.loaded_at
    from {{ source('raw', 'load_manifest') }} as rf
    where rf.kind in ('loaded', 'reused') and rf.source in ({{ imdb_tables() }})
{%- endmacro %}

{#- R1 (IMDb): the load_id staging reads for one IMDb table: the one the newest run names, even
    when that is an older load. Runs are ordered by when they started (earliest manifest row),
    so finishing an older run later never makes it newest. The test
    assert_imdb_newest_run_complete fails the build, before these models run, if that run does
    not name exactly one existing load per table, so runs are never mixed. Retired loads are
    excluded here too: that keeps load_retired a parent of the models, which dbt needs to run
    that test before them (it orders a test before a model only when all of the test's parents
    are the model's ancestors). -#}
{% macro imdb_newest_run_load_id(table_name) -%}
    (
        select f.target_load_id
        from ({{ imdb_run_files() }}) as f
        where
            f.source = '{{ table_name }}'
            and f.target_load_id not in (
                select x.load_id from {{ source('raw', 'load_retired') }} as x
            )
            and f.filter_set = (
                select g.filter_set
                from ({{ imdb_run_files() }}) as g
                group by g.filter_set
                order by min(g.loaded_at) desc
                limit 1
            )
    )
{%- endmacro %}
