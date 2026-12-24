"""`make ingest`: pick up everything in the landing zone and load what is new.

Two stages:
- prepare (no Trino): validate the Netflix Top 10 TSVs against their contracts, convert What We
  Watched .xlsx to TSV, and (IMDb runs only) filter IMDb against the Netflix titles.
  `python -m ingestion prepare` runs only this stage, for everything.
- load: every prepared file into iceberg.raw.<table> through the `landing` Hive catalog. Top 10
  files are first checked against what is already loaded (history only grows).

`make ingest` is Netflix only. IMDb is refreshed on demand with `make ingest-imdb` (Netflix and
IMDb), so a new Top 10 week never re-runs the IMDb filter.

Every file is identified by its sha256; its load_id is "<table>-<first 16 hex of sha256>", so
the same file always gets the same load_id and a rerun loads nothing (D3: a new file is a new
load_id; staging picks the latest).

Every file gets a row in iceberg.raw.load_manifest: kind "loaded" for files whose rows are in
iceberg.raw.<table>, "landed_only" for files kept on disk but not loaded (the .xlsx originals
and the full IMDb .tsv.gz files, which Trino never reads). An IMDb extract
byte-identical to one already loaded gets a "reused" row under the new run, pointing to the
existing load (ingestion/imdb_runs.py).
"""

import fcntl
import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ingestion import imdb_filter, imdb_runs, wap, www_convert
from ingestion.config import DATA, DERIVED, ROOT, Source
from ingestion.contracts import ContractError, check_tsv, check_www_layout
from ingestion.landing import LandedFile, landed_files, sha256_file

TOP10 = {"netflix_top10_global": "global", "netflix_top10_countries": "countries"}


def load_id(table: str, sha256: str) -> str:
    return f"{table}-{sha256[:16]}"


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT))


def log(msg: str) -> None:
    print(f"[{datetime.now(UTC).strftime('%H:%M:%S')}] {msg}", flush=True)


@dataclass(frozen=True)
class ToLoad:
    """One validated TSV to load, plus the landed file to record as landed_only (if any)."""

    source: str
    table: str
    path: Path
    header: str
    rows: int
    derived_from: str | None
    landed_only: LandedFile | None = None
    landed_only_rows: int | None = None
    max_week: str | None = None  # Top 10 only: the latest `week` in the file


def max_week(path: Path) -> str:
    """Latest value of the `week` column (ISO dates, so string order is date order)."""
    with path.open(encoding="utf-8") as f:
        i = next(f).rstrip("\n").split("\t").index("week")
        weeks = [line.rstrip("\n").split("\t")[i] for line in f]
    if not weeks:
        raise ContractError(f"{path.name}: no data rows")
    return max(weeks)


# --- prepare (no Trino) ----------------------------------------------------------------------


def prepare_top10(sources: dict[str, Source]) -> list[ToLoad]:
    out = []
    for name in TOP10:
        src = sources[name]
        for f in landed_files(src):
            # Row range is checked at load time against the previous load (check_top10_history);
            # the sources.toml range applies only to a source's first load. Offline, at least
            # one data row.
            rows = check_tsv(f.path, src.header, 1, sys.maxsize, forbid_null_marker=True,
                             grain=src.grain)  # fmt: skip
            out.append(ToLoad(name, name, f.path, src.header, rows, None,
                              max_week=max_week(f.path)))  # fmt: skip
    return out


def prepare_www(sources: dict[str, Source]) -> list[ToLoad]:
    src = sources["netflix_www"]
    out = []
    for f in landed_files(src):
        # Keyed by the .xlsx hash and the converter (code + openpyxl version), so a changed
        # converter converts again instead of reusing an old TSV.
        out_dir = DERIVED / "netflix_www" / f"{f.sha256[:16]}-{www_convert.CONVERTER_ID}"
        tsv = out_dir / (f.path.stem + ".tsv")
        if not tsv.exists():
            out_dir.mkdir(parents=True, exist_ok=True)
            tmp = tsv.with_name(tsv.name + ".partial")
            www_convert.convert(f.path, tmp)
            tmp.rename(tsv)
            log(f"netflix_www: converted {f.path.name} -> {rel(tsv)}")
        rows = check_tsv(tsv, www_convert.HEADER, src.min_rows, src.max_rows,
                         forbid_null_marker=True, grain=src.grain)  # fmt: skip
        check_www_layout(tsv, [list(x) for x in src.www_layouts],
                         src.www_min_data_rows_per_sheet)  # fmt: skip
        origin = json.dumps({"xlsx_sha256": f.sha256, "xlsx": rel(f.path)})
        out.append(ToLoad("netflix_www", "netflix_www", tsv, www_convert.HEADER, rows, origin,
                          f, rows))  # fmt: skip
    return out


def prepare_imdb(sources: dict[str, Source], netflix: list[ToLoad]) -> list[ToLoad]:
    latest: dict[str, LandedFile] = {}
    for key, name in imdb_filter.IMDB_FILES.items():
        files = landed_files(sources[name])
        if not files:
            raise ContractError(f"{name}: no file in {sources[name].landing_dir}")
        # Latest landed file (landing.landed_at: download folder time, else modification time
        # for a file added by hand). landed_files() returns oldest first.
        latest[key] = files[-1]
    netflix_hashes = [sha256_file(t.path) for t in netflix]
    headers = {k: sources[n].header for k, n in imdb_filter.IMDB_FILES.items()}
    sid = imdb_filter.set_id({k: f.sha256 for k, f in latest.items()}, netflix_hashes, headers)
    out_dir = DERIVED / "imdb" / sid
    if out_dir.exists():
        stats = json.loads((out_dir / "filter_stats.json").read_text())
        log(f"imdb: filter set {sid} exists, reused")
    else:
        log(f"imdb: filtering into {rel(out_dir)}")
        nt = imdb_filter.netflix_titles(
            [t.path for t in netflix if t.table in TOP10],
            [t.path for t in netflix if t.table == "netflix_www"],
        )
        inputs = {
            "imdb": {k: {"path": rel(f.path), "sha256": f.sha256} for k, f in latest.items()},
            "netflix_sha256": sorted(netflix_hashes),
        }
        res = imdb_filter.run_filter({k: f.path for k, f in latest.items()}, headers, nt,
                                     out_dir, inputs)  # fmt: skip
        stats = res.stats
        log(f"imdb: filter done; raw rows {res.raw_rows}; extract rows {res.rows}")
    derived_from = json.dumps({"filter_set": sid})
    out = []
    for key, name in imdb_filter.IMDB_FILES.items():
        src = sources[name]
        raw_rows = stats["raw_rows"][key]
        if not src.min_rows <= raw_rows <= src.max_rows:
            raise ContractError(
                f"{name}: {raw_rows} data rows, contract range [{src.min_rows}, {src.max_rows}]"
            )
        if src.extract_min_rows is None or src.extract_max_rows is None:
            raise ContractError(f"{name}: no extract_min_rows/extract_max_rows in sources.toml")
        path = out_dir / imdb_filter.OUT_NAMES[key]
        rows = check_tsv(path, src.header, src.extract_min_rows, src.extract_max_rows,
                         grain=src.grain, grain_sorted=src.grain_sorted)  # fmt: skip
        out.append(ToLoad(name, name, path, src.header, rows, derived_from, latest[key],
                          raw_rows))  # fmt: skip
    return out


def prepare(sources: dict[str, Source], imdb: bool = True) -> list[ToLoad]:
    netflix = prepare_top10(sources) + prepare_www(sources)
    return netflix + prepare_imdb(sources, netflix) if imdb else netflix


def check_top10_history(t, items: list[ToLoad], sources: dict[str, Source]) -> None:
    """Before anything loads. A Top 10 file is the whole history, so a new one
    must have at least as many rows as the previous load of its source and at most 1.5x, and
    its latest week must not be older than the latest week already loaded (a hand-added old
    snapshot would otherwise become "latest"). The first load of a source uses the
    sources.toml range. Files of one run are checked in landed order, each against the one
    before it."""
    from ingestion import trino_load as tl

    known = tl.known_load_ids(t)
    for name in TOP10:
        src = sources[name]
        prev_rows = tl.latest_loaded_rows(t, name)
        latest_week = tl.max_value(t, name, "week") if prev_rows is not None else None
        for it in items:
            if it.table != name or load_id(it.table, sha256_file(it.path)) in known:
                continue
            if prev_rows is None:
                lo, hi, why = src.min_rows, src.max_rows, "first-load range in sources.toml"
            else:
                lo, hi, why = prev_rows, prev_rows * 3 // 2, f"previous load had {prev_rows}"
            if not lo <= it.rows <= hi:
                raise ContractError(
                    f"{name}: {rel(it.path)} has {it.rows} rows, allowed [{lo}, {hi}] ({why})"
                )
            if latest_week is not None and it.max_week < latest_week:
                raise ContractError(
                    f"{name}: {rel(it.path)} ends at week {it.max_week}, older than week "
                    f"{latest_week} already loaded. Remove the file from data/raw/{name}/."
                )
            prev_rows = it.rows
            latest_week = max(latest_week or it.max_week, it.max_week)


# --- load ------------------------------------------------------------------------------------


def load_all(items: list[ToLoad], sources: dict[str, Source] | None = None) -> int:
    """Load every item not yet in the manifest. Returns the number of new loads."""
    from ingestion import trino_load as tl

    t = tl.Trino()
    tl.ensure_schemas(t)
    if sources is not None:
        check_top10_history(t, items, sources)
    known = tl.known_load_ids(t)
    imdb_rows = list(imdb_runs.fetch(t))
    retired = tl.retired_load_ids(t)
    log(f"load start, {len(known)} manifest rows")
    new = 0
    last = tl.max_loaded_at(t)

    def next_loaded_at() -> datetime:
        # One timestamp per file, strictly increasing across runs, so that "latest load" is
        # well defined. Items arrive oldest-landed first (prepare()).
        nonlocal last
        now = datetime.now(UTC)
        last = now if last is None or now > last else last + timedelta(microseconds=1)
        return last

    for it in items:
        sha = sha256_file(it.path)
        lid = load_id(it.table, sha)
        sid = imdb_runs.filter_set(it.derived_from) if it.table in imdb_runs.TABLES else None
        run = imdb_runs.runs(imdb_rows).get(sid) if sid else None
        if lid in known:
            if sid is None or (run is not None and it.table in run.files):
                log(f"{it.table}: {it.path.name} already loaded ({lid}), skipped")
            else:
                # Same bytes as a loaded extract, new run: record the reuse, copy no rows.
                imdb_runs.check_can_add(imdb_runs.runs(imdb_rows), sid)
                if lid in retired:
                    raise imdb_runs.RetiredLoadError(
                        f"{it.table}: {it.path.name} is identical to load {lid}, which "
                        "make imdb-retention removed, so its rows are gone and it cannot be "
                        "reused; it cannot be loaded again under the same load_id either"
                        ". Refusing to load."
                    )
                loaded_at = next_loaded_at()
                rid = f"{lid}-reused-{sid}"
                derived = json.dumps({"filter_set": sid, "reuses": lid})
                tl.write_manifest(t, tl.ManifestRow(
                    rid, it.source, "reused", it.path.name, rel(it.path), sha,
                    it.path.stat().st_size, it.rows, None, None, derived), loaded_at)  # fmt: skip
                imdb_rows.append([rid, it.table, "reused", derived, loaded_at])
                known.add(rid)
                log(f"{it.table}: {it.path.name} identical to loaded {lid}; recorded as reused "
                    f"by run {sid} ({rid})")  # fmt: skip
        else:
            if sid is not None:
                imdb_runs.check_can_add(imdb_runs.runs(imdb_rows), sid)
            loaded_at = next_loaded_at()
            columns = it.header.split("\t")
            tl.ensure_raw_table(t, it.table, columns)
            n, uri = tl.load_tsv(
                t, table=it.table, columns=columns, local=it.path, load_id=lid,
                landed_path=rel(it.path), sha256=sha, expected_rows=it.rows,
                loaded_at=loaded_at,
            )  # fmt: skip
            tl.write_manifest(t, tl.ManifestRow(
                lid, it.source, "loaded", it.path.name, rel(it.path), sha,
                it.path.stat().st_size, it.rows, n, uri, it.derived_from), loaded_at)  # fmt: skip
            if sid is not None:
                imdb_rows.append([lid, it.table, "loaded", it.derived_from, loaded_at])
            known.add(lid)
            new += 1
            log(f"{it.table}: loaded {it.path.name} as {lid}: {it.rows} rows in file, {n} in "
                f"Iceberg")  # fmt: skip
        if it.landed_only is not None:
            f = it.landed_only
            olid = load_id(f.source, f.sha256)
            if olid not in known:
                loaded_at = next_loaded_at()
                tl.write_manifest(t, tl.ManifestRow(
                    olid, f.source, "landed_only", f.path.name, rel(f.path), f.sha256, f.size,
                    it.landed_only_rows, None, None, it.derived_from), loaded_at)  # fmt: skip
                known.add(olid)
                log(f"{f.source}: recorded {f.path.name} as landed only ({olid})")
    tl.check_manifest_grain(t)
    return new


@contextmanager
def ingest_lock() -> Iterator[bool]:
    """One ingestion or retention run at a time: two concurrent runs could both miss a load_id
    in the manifest and load it twice, and retention's 0 s orphan-file cleanup must never run
    beside a write. Yields False if another run holds the lock. Closing the file releases it."""
    DATA.mkdir(exist_ok=True)
    with (DATA / ".ingest.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("ERROR: another ingestion run holds data/.ingest.lock", file=sys.stderr)
            yield False
            return
        yield True


def run(sources: dict[str, Source], load: bool = True, imdb: bool = True) -> int:
    with ingest_lock() as locked:
        if not locked:
            return 3
        try:
            items = prepare(sources, imdb=imdb)
            log(f"prepared {len(items)} files")
            if load:
                log(f"run end: {load_all(items, sources)} new loads")
        except (ContractError, www_convert.ConversionError) as exc:
            print(f"CONTRACT BREACH: {exc}", file=sys.stderr)
            return 2
        except imdb_runs.Refused as exc:
            print(f"REFUSED: {exc}", file=sys.stderr)
            return 2
        except wap.AuditFailed as exc:
            print(f"AUDIT FAILED: {exc}", file=sys.stderr)
            return 2
    return 0


# --- backfill --------------------------------------------------------------------------------


def backfill(sources: dict[str, Source], table: str, load_ids: list[str] | None = None) -> int:
    """`python -m ingestion backfill <table> [<load_id> ...]`: reload loaded files of a
    raw table through write-audit-publish, with their original load_id and loaded_at, so the
    published rows do not depend on when the backfill ran. Default: every loaded, not retired
    load of the table, oldest first. The file is the one the manifest names (landed_path); its
    sha256, header and row count must match the manifest and its contract."""
    from ingestion import trino_load as tl

    if table not in sources:
        print(f"ERROR: unknown table {table!r}", file=sys.stderr)
        return 2
    src = sources[table]
    with ingest_lock() as locked:
        if not locked:
            return 3
        t = tl.Trino()
        rows = t.q(
            f"SELECT load_id, landed_path, sha256, row_count, loaded_at FROM {tl.MANIFEST}"
            f" WHERE source = {tl.lit(table)} AND kind = 'loaded' ORDER BY loaded_at, load_id"
        )
        retired = tl.retired_load_ids(t)
        rows = [r for r in rows if r[0] not in retired]
        if load_ids:
            unknown = sorted(set(load_ids) - {r[0] for r in rows})
            if unknown:
                print(f"ERROR: not a loaded, unretired load of {table}: {unknown}", file=sys.stderr)
                return 2
            rows = [r for r in rows if r[0] in load_ids]
        if not rows:
            print(f"ERROR: {table} has no loaded file to backfill", file=sys.stderr)
            return 2
        try:
            for lid, landed_path, sha, n_rows, loaded_at in rows:
                path = ROOT / landed_path
                if not path.is_file():
                    raise ContractError(f"{lid}: {landed_path} is not on disk")
                if sha256_file(path) != sha:
                    raise ContractError(f"{lid}: {landed_path} sha256 differs from the manifest")
                with path.open(encoding="utf-8") as f:
                    header = f.readline().rstrip("\n")
                # Netflix files may not contain \\N (prepare_top10, prepare_www); IMDb uses it.
                netflix = not table.startswith("imdb_")
                check_tsv(path, header, n_rows, n_rows, forbid_null_marker=netflix,
                          grain=src.grain, grain_sorted=src.grain_sorted)  # fmt: skip
                columns = header.split("\t")
                tl.ensure_raw_table(t, table, columns)
                n, _ = tl.load_tsv(
                    t, table=table, columns=columns, local=path, load_id=lid,
                    landed_path=landed_path, sha256=sha, expected_rows=n_rows,
                    loaded_at=loaded_at,
                )  # fmt: skip
                log(f"{table}: backfilled {lid}: {n} rows, loaded_at {loaded_at.isoformat()}")
        except ContractError as exc:
            print(f"CONTRACT BREACH: {exc}", file=sys.stderr)
            return 2
        except wap.AuditFailed as exc:
            print(f"AUDIT FAILED: {exc}", file=sys.stderr)
            return 2
    return 0
