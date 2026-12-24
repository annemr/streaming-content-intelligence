-- Grain: one row per tconst.
-- From the newest IMDb ingest run (R1): the run's load of this table. The test
-- assert_imdb_newest_run_complete stops the build first if that run did not load all four IMDb
-- tables. IMDb \N is already NULL in raw. Rules R1, R4, R8: dbt/macros/staging.sql.
select
    tconst,
    titletype as title_type,
    primarytitle as primary_title,
    originaltitle as original_title,
    case isadult
        when '1' then true
        when '0' then false
        else {{ fail_on('is_adult', 'isadult', 'boolean') }}
    end as is_adult,
    cast(startyear as integer) as start_year,
    cast(endyear as integer) as end_year,
    cast(runtimeminutes as integer) as runtime_minutes,
    genres,
    _load_id,
    _loaded_at
from {{ source('raw', 'imdb_title_basics') }}
where _load_id = {{ imdb_newest_run_load_id('imdb_title_basics') }}
