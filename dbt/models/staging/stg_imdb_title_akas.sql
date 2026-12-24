-- Grain: one row per (title_id, ordering), within the one load it holds.
-- From the newest IMDb ingest run (R1): the run's load of this table. The test
-- assert_imdb_newest_run_complete stops the build first if that run did not load all four IMDb
-- tables. IMDb \N is already NULL in raw. Rules R1, R4, R8: dbt/macros/staging.sql.
select
    titleid as title_id,
    cast(ordering as integer) as ordering,
    title,
    region,
    language,
    types,
    attributes,
    case isoriginaltitle
        when '1' then true
        when '0' then false
        else {{ fail_on('is_original_title', 'isoriginaltitle', 'boolean') }}
    end as is_original_title,
    _load_id,
    _loaded_at
from {{ source('raw', 'imdb_title_akas') }}
where _load_id = {{ imdb_newest_run_load_id('imdb_title_akas') }}
