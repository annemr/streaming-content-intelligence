"""`make imdb-retention` (rule revised 2026-12-05): keep the
IMDb extract loads the newest 2 complete IMDb runs name, and only the latest raw IMDb download
in data/raw/.

Which loads go (ingestion/imdb_runs.py): every loaded,
not yet retired IMDb load that none of the kept runs names. Kept runs are the newest KEEP complete
runs (by start) and any run started after the newest complete one. A load an unchanged extract
still reuses is therefore kept, however old. With no complete run nothing is removed.
For each IMDb raw table that loses loads:
  1. DELETE their rows (Iceberg writes a delete file; the data files stay);
  2. optimize: rewrites every data file of the table smaller than its file_size_threshold
     (default 100MB), so in practice the kept loads too, and drops the deleted rows;
  3. expire_snapshots(retention_threshold => '0s');
  4. remove_orphan_files(retention_threshold => '0s'), which is what removes the old files
     from Garage (measured: expire_snapshots alone
     left every file in place on this stack).
Steps 3 and 4 need the session properties iceberg.expire_snapshots_min_retention and
iceberg.remove_orphan_files_min_retention lowered to 0s (the catalog minimum is 7 days; names
from the installed Trino 483 Iceberg plugin). A 0 s orphan cleanup deletes any file not yet
committed, so this runs under the ingestion lock and only for tables that lost a load.

Retired load_ids are recorded in iceberg.raw.load_retired; their manifest rows stay as history.
Raw IMDb files older than the latest landed one per source are deleted from data/raw/ and their
landed_only manifest rows retired the same way. Prints before/after counts.
"""

import sys

from ingestion import imdb_filter, imdb_runs
from ingestion import trino_load as tl
from ingestion.config import Source
from ingestion.landing import landed_files
from ingestion.pipeline import ingest_lock, load_id, log, rel

KEEP = 2
IMDB_TABLES = list(imdb_filter.IMDB_FILES.values())
ZERO_RETENTION = {
    "iceberg.expire_snapshots_min_retention": "0s",
    "iceberg.remove_orphan_files_min_retention": "0s",
}


def live_loads(t, table: str) -> list[str]:
    """Loaded, not retired load_ids of a table, newest first."""
    return [
        r[0]
        for r in t.q(
            f"SELECT load_id FROM {tl.MANIFEST} WHERE source = {tl.lit(table)} AND kind = 'loaded'"
            f" AND load_id NOT IN (SELECT load_id FROM {tl.RETIRED})"
            " ORDER BY loaded_at DESC, load_id DESC"
        )
    ]


def existing_tables(t) -> set[str]:
    return {r[0] for r in t.q(f"SHOW TABLES FROM {tl.RAW_SCHEMA}")}


def counts(t) -> list[tuple[str, str, int]]:
    """(table, _load_id, rows) for every IMDb raw table that exists (none before the first
    make ingest-imdb)."""
    out = []
    have = existing_tables(t)
    for table in IMDB_TABLES:
        if table not in have:
            out.append((table, "(table not created yet)", 0))
            continue
        name = f"{tl.RAW_SCHEMA}.{tl.ident(table)}"
        for lid, n in t.q(f"SELECT _load_id, count(*) FROM {name} GROUP BY 1 ORDER BY 1"):
            out.append((table, lid, n))
    return out


def show_counts(label: str, t) -> None:
    print(f"== {label}: rows per IMDb raw table and _load_id")
    for table, lid, n in counts(t):
        print(f"{table}\t{lid}\t{n}")


def retire(t, lid: str, reason: str) -> None:
    t.q(f"INSERT INTO {tl.RETIRED} VALUES ({tl.lit(lid)}, current_timestamp(6), {tl.lit(reason)})")


def drop_old_loads(t, maint, keep: int = KEEP) -> dict[str, list[str]]:
    """Remove every IMDb load no kept run names (module docstring). `maint` is a Trino
    connection with the zero-retention session properties. Returns the retired load_ids per
    table."""
    retired: dict[str, list[str]] = {}
    kept = imdb_runs.keep_load_ids(imdb_runs.runs(imdb_runs.fetch(t)), keep)
    if kept is None:
        log("no complete IMDb run in the manifest: no load removed")
        return retired
    for table in IMDB_TABLES:
        old = [lid for lid in live_loads(t, table) if lid not in kept]
        if not old:
            continue
        name = f"{tl.RAW_SCHEMA}.{tl.ident(table)}"
        ids = ", ".join(tl.lit(x) for x in old)
        log(f"{table}: DELETE {len(old)} old loads")
        t.q(f"DELETE FROM {name} WHERE _load_id IN ({ids})")
        log(f"{table}: optimize")
        t.q(f"ALTER TABLE {name} EXECUTE optimize")
        log(f"{table}: expire_snapshots(0s)")
        maint.q(f"ALTER TABLE {name} EXECUTE expire_snapshots(retention_threshold => '0s')")
        log(f"{table}: remove_orphan_files(0s)")
        maint.q(f"ALTER TABLE {name} EXECUTE remove_orphan_files(retention_threshold => '0s')")
        for lid in old:
            retire(
                t, lid, f"imdb retention: named by none of the kept runs (newest {keep} complete)"
            )
        retired[table] = old
        log(f"{table}: removed {len(old)} old loads: {old}")
    return retired


def drop_old_raw_files(t, sources: dict[str, Source]) -> list[str]:
    """Delete every landed raw IMDb file but the latest per source. Returns their paths."""
    known = {r[0] for r in t.q(f"SELECT load_id FROM {tl.MANIFEST}")}
    gone = []
    for name in IMDB_TABLES:
        for f in landed_files(sources[name])[:-1]:
            lid = load_id(f.source, f.sha256)
            if lid in known:
                retire(t, lid, "imdb retention: raw download deleted, a newer one is kept")
            f.path.unlink()
            for d in f.path.parents:  # remove the emptied download/<time>/ folder
                if d == sources[name].landing_dir or any(d.iterdir()):
                    break
                d.rmdir()
            gone.append(rel(f.path))
            log(f"{name}: deleted old raw file {rel(f.path)}")
    return gone


def raw_files_summary(sources: dict[str, Source]) -> None:
    for name in IMDB_TABLES:
        files = landed_files(sources[name])
        print(f"{name}\t{len(files)} files\t{sum(f.size for f in files)} bytes")


def run(sources: dict[str, Source], keep: int = KEEP) -> int:
    with ingest_lock() as locked:
        if not locked:
            return 3
        t = tl.Trino()
        tl.ensure_schemas(t)
        show_counts("before", t)
        print("== before: raw IMDb files in data/raw/")
        raw_files_summary(sources)
        retired = drop_old_loads(t, tl.Trino(ZERO_RETENTION), keep)
        gone = drop_old_raw_files(t, sources)
        show_counts("after", t)
        print("== after: raw IMDb files in data/raw/")
        raw_files_summary(sources)
        n = sum(len(v) for v in retired.values())
        print(f"RESULT: {n} extract loads removed, {len(gone)} raw files deleted")
    return 0


if __name__ == "__main__":
    sys.exit("use: python -m ingestion imdb-retention")
