-- R1 (IMDb). IMDb staging reads only
-- the newest IMDb ingest run: the one that started last (earliest manifest row), not the one
-- that finished last. That run must name exactly one load for each of the four IMDb tables,
-- either loaded by it or reused from an earlier run (imdb_run_files()). This test returns a row,
-- and so fails, when:
--   - the newest run does not name each of the four tables exactly once;
--   - a load the newest run names is not a loaded manifest row of the same table, or was
--     removed by retention (load_retired): its rows are gone;
--   - the manifest cannot identify the run (no filter set), or two runs started at the same time;
--   - no IMDb run exists at all.
-- dbt build then skips the four IMDb staging models; runs are never mixed.
with files as (
    {{ imdb_run_files() }}
),

runs as (
    select
        filter_set,
        min(loaded_at) as started_at,
        count(*) as named_files,
        count(distinct source) as named_tables
    from files
    group by 1
),

newest as (
    select * from runs
    where started_at = (select max(r.started_at) from runs as r)
),

newest_count as (
    select count(*) as n_runs from newest
),

dangling as (
    select count(*) as n_dangling
    from files as f
    inner join newest as n on f.filter_set = n.filter_set
    where
        not exists (
            select 1
            from {{ source('raw', 'load_manifest') }} as m
            where
                m.kind = 'loaded'
                and m.source = f.source
                and m.load_id = f.target_load_id
        )
        or f.target_load_id in (
            select x.load_id from {{ source('raw', 'load_retired') }} as x
        )
)

select
    newest.filter_set,
    newest.named_files,
    newest.named_tables,
    'newest IMDb run incomplete or unidentified' as problem
from newest
cross join newest_count
cross join dangling
where
    newest.filter_set is null
    or newest.named_files <> 4
    or newest.named_tables <> 4
    or newest_count.n_runs <> 1
    or dangling.n_dangling <> 0
union all
select
    null as filter_set,
    0 as named_files,
    0 as named_tables,
    'no IMDb run loaded' as problem
where not exists (select 1 from runs)
