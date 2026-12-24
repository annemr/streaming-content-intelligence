-- Grain: one row per tconst.
-- From the newest IMDb ingest run (R1): the run's load of this table. The test
-- assert_imdb_newest_run_complete stops the build first if that run did not load all four IMDb
-- tables. IMDb \N is already NULL in raw. Rules R1, R4, R8: dbt/macros/staging.sql.
select
    tconst,
    cast(averagerating as double) as average_rating,
    cast(numvotes as bigint) as num_votes,
    _load_id,
    _loaded_at
from {{ source('raw', 'imdb_title_ratings') }}
where _load_id = {{ imdb_newest_run_load_id('imdb_title_ratings') }}
