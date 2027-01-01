"""Run the title matcher on staging and write iceberg.matching.

Reads (schema analytics): the Top 10 and WWW staging tables, IMDb basics (non-episode), akas of
those titles and episode season numbers. Writes, rebuilt on every run:
- matching.title_match: one row per Netflix title (grain: netflix_key);
- matching.top10_www_link: one row per Top 10 title (grain: netflix_key).
Each table is written as <name>__new, then swapped in, so a crash never leaves a half table.
"""

import json
import os
import re
import resource
import sys
import time
from collections import defaultdict
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from ingestion import s3
from ingestion.trino_load import LANDING_SCHEMA, Trino
from matching.engine import Decision, ImdbTitle, NetflixTitle, decide, top10_title, www_title
from matching.keys import normalize, strip_suffixes, title_keys


def _schema(variable: str, default: str) -> str:
    """iceberg.<schema>: the schema from the environment variable, else the default. The pinned
    analysis (analysis/pinned.py) points both at its own schemas; normal runs use the defaults."""
    name = os.environ.get(variable, default)
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", name):
        raise SystemExit(f"{variable}={name!r} is not a plain schema name")
    return f"iceberg.{name}"


A = _schema("SIP_MATCHING_INPUT_SCHEMA", "analytics")
OUT_SCHEMA = _schema("SIP_MATCHING_OUTPUT_SCHEMA", "matching")
ROOT = Path(__file__).resolve().parent.parent
OVERRIDES = ROOT / "data/matching-overrides.tsv"  # reviewed decisions, git-ignored


def lit(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int | float):
        return repr(v)
    return "'" + str(v).replace("'", "''") + "'"


def netflix_key(source: str, a: str, b: str | None, ctype: str) -> str:
    return "\x1f".join([source, a, b or "", ctype])


def stale_cutoffs(t: Trino) -> tuple[str, str, object, set[str]]:
    """The IMDb load staging uses, its filter set, the latest Top 10 week the filter saw, and the
    WWW load ids it saw."""
    ((load_id,),) = t.q(f"select distinct _load_id from {A}.stg_imdb_title_basics")
    ((derived,),) = t.q(
        f"select derived_from from iceberg.raw.load_manifest where load_id = '{load_id}'"
    )
    fset = json.loads(derived)["filter_set"]
    stats = ROOT / f"data/derived/imdb/{fset}/filter_stats.json"
    if not stats.exists():
        raise SystemExit(f"MISSING {stats}: needed to tell titles newer than the IMDb refresh")
    inputs = set(json.loads(stats.read_text())["inputs"]["netflix_sha256"])
    rows = t.q(
        "select load_id, source, sha256 from iceberg.raw.load_manifest where kind = 'loaded'"
    )
    seen = {lid: src for lid, src, sha in rows if sha in inputs}
    top_ids = [lid for lid, src in seen.items() if src.startswith("netflix_top10")]
    if not top_ids:
        raise SystemExit("no Top 10 load among the filter set's inputs")
    ids = ", ".join(lit(x) for x in top_ids)
    ((max_week,),) = t.q(
        "select max(cast(week as date)) from ("
        f" select week from iceberg.raw.netflix_top10_global where _load_id in ({ids})"
        " union all"
        f" select week from iceberg.raw.netflix_top10_countries where _load_id in ({ids}))"
    )
    www_ids = {lid for lid, src in seen.items() if src == "netflix_www"}
    return load_id, fset, max_week, www_ids


def read_netflix(t: Trino, max_week, www_ids: set[str]) -> list[tuple[str, NetflixTitle, dict]]:
    out = []
    for show, season, ctype, first, in_g, in_c in t.q(f"""
        with x as (
            select show_title, season_title, content_type, week, 'g' as src
            from {A}.stg_netflix_top10_global
            union all
            select show_title, season_title, content_type, week, 'c'
            from {A}.stg_netflix_top10_countries)
        select show_title, season_title, content_type, min(week),
               bool_or(src = 'g'), bool_or(src = 'c')
        from x group by 1, 2, 3"""):
        nt = top10_title(show, season, ctype, first.year, stale=first > max_week)
        meta = {"in_global": in_g, "in_countries": in_c, "first_week": first, "ctype": ctype}
        out.append((netflix_key("top10", show, season, ctype), nt, meta))
    for eng, orig, ctypes, years, upper, loads in t.q(f"""
        select title_english, title_original,
               array_agg(distinct content_type) filter (where content_type is not null),
               array_agg(distinct year(release_date)) filter (where release_date is not null),
               min(year(report_end)), array_agg(distinct _load_id)
        from {A}.stg_netflix_www_titles where not is_other_row
        group by 1, 2"""):
        ct = frozenset(ctypes or [])
        nt = www_title(eng, orig, ct, frozenset(years or []), upper,
                       stale=not (set(loads) & www_ids))  # fmt: skip
        meta = {"in_global": None, "in_countries": None, "first_week": None,
                "ctype": ",".join(sorted(ct)) or None}  # fmt: skip
        out.append((netflix_key("www", eng, orig, ""), nt, meta))
    return out


def read_imdb(t: Trino, netflix: list) -> tuple[dict[str, ImdbTitle], dict[str, set[str]]]:
    """IMDb titles whose any title shares a loose key with any Netflix string, with only those
    titles kept, and an index loose key -> tconsts."""
    wanted: set[str] = set()
    for _, nt, _m in netflix:
        for s, _r in nt.strings:
            wanted |= title_keys(s)
    meta: dict[str, tuple[str, int | None]] = {}
    hits: dict[str, list[tuple[str, int]]] = defaultdict(list)
    index: dict[str, set[str]] = defaultdict(set)

    def consider(tconst: str, title: str | None, f: int) -> None:
        if not title:
            return
        ks = title_keys(title) & wanted
        if ks:
            hits[tconst].append((title, f))
            for k in ks:
                index[k].add(tconst)

    cur = t.conn.cursor()
    cur.execute(f"""select tconst, title_type, start_year, primary_title, original_title
                    from {A}.stg_imdb_title_basics where title_type <> 'tvEpisode'""")
    while rows := cur.fetchmany(50_000):
        for tc, ttype, start, pt, ot in rows:
            meta[tc] = (ttype, start)
            consider(tc, pt, 0)
            if ot != pt:
                consider(tc, ot, 1)
    cur.execute(f"""select a.title_id, a.title from {A}.stg_imdb_title_akas a
                    join {A}.stg_imdb_title_basics b on b.tconst = a.title_id
                    where b.title_type <> 'tvEpisode'""")
    while rows := cur.fetchmany(100_000):
        for tc, title in rows:
            consider(tc, title, 2)
    votes: dict[str, int] = {}
    cur.execute(f"select tconst, num_votes from {A}.stg_imdb_title_ratings")
    while rows := cur.fetchmany(100_000):
        for tc, n in rows:
            if tc in hits:
                votes[tc] = n  # None stays None: unknown
    series = [tc for tc in hits if meta[tc][0] in ("tvSeries", "tvMiniSeries")]
    seasons: dict[str, set[int]] = defaultdict(set)
    cur.execute(f"""select distinct parent_tconst, season_number from {A}.stg_imdb_title_episode
                    where season_number is not null""")
    want_series = set(series)
    while rows := cur.fetchmany(100_000):
        for parent, sn in rows:
            if parent in want_series:
                seasons[parent].add(sn)
    imdb = {}
    for tc, titles in hits.items():
        ttype, start = meta[tc]
        uniq = tuple(sorted(set(titles), key=lambda x: (x[1], x[0])))
        sn = frozenset(seasons.get(tc, ())) if tc in want_series else None
        imdb[tc] = ImdbTitle(tc, ttype, start, uniq, sn, votes.get(tc))
    return imdb, index


OVERRIDE_HEADER = ["netflix_source", "title_a", "title_b", "content_types", "decision"]


def read_overrides(path: Path = OVERRIDES) -> dict[str, str]:
    """Reviewed decisions, keyed like title_match.netflix_key. Fails loudly on a
    bad header, a bad line, a decision that is neither a tconst nor 'none', or a repeated key."""
    if not path.exists():
        return {}
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].split("\t") != OVERRIDE_HEADER:
        raise SystemExit(f"{path}: header must be {OVERRIDE_HEADER}")
    out = {}
    for n, line in enumerate(lines[1:], start=2):
        f = line.split("\t")
        if len(f) != 5 or f[0] not in ("top10", "www") or not re.fullmatch(r"tt\d+|no_match", f[4]):
            raise SystemExit(
                f"{path} line {n}: expected 5 fields, source top10 or www, ending in a tconst or"
                " 'no_match'"
            )
        if f[0] == "www" and f[3]:
            raise SystemExit(f"{path} line {n}: leave content_types empty on a www line")
        # The WWW unit is the (title_english, title_original) pair.
        key = netflix_key(f[0], f[1], f[2] or None, f[3] if f[0] == "top10" else "")
        if key in out:
            raise SystemExit(f"{path} line {n}: repeated title")
        out[key] = f[4]
    return out


def www_link(top10: list, www_titles: set[str]) -> dict[str, tuple[str, list[str]]]:
    """Top 10 title -> (link kind, WWW title_english list): exact, year_suffixed, normalized,
    none. Several normalized hits are kept as a list (kind normalized_multiple)."""
    by_norm: dict[str, set[str]] = defaultdict(set)
    for e in www_titles:
        by_norm[normalize(strip_suffixes(e)[0])].add(e)
    out = {}
    for key, nt, _m in top10:
        k = nt.title_b or nt.title_a
        if k in www_titles:
            out[key] = ("exact", [k])
            continue
        show, season = nt.title_a, nt.title_b
        sm = re.search(r": Season \d+$", season or "")
        if season is None:
            rx = re.escape(show) + r" \((?:19|20)\d\d\)"
        elif sm and season.startswith(show + ":"):
            rx = re.escape(show) + r" \((?:19|20)\d\d\)" + re.escape(sm.group(0))
        else:
            rx = None
        yr = sorted(
            e for e in www_titles if rx and e.startswith(show + " (") and re.fullmatch(rx, e)
        )
        if yr:
            out[key] = ("year_suffixed", yr)
            continue
        n = sorted(by_norm.get(normalize(strip_suffixes(k)[0]), ()))
        if len(n) == 1:
            out[key] = ("normalized", n)
        elif n:
            out[key] = ("normalized_multiple", n)
        else:
            out[key] = ("none", [])
    return out


def with_linked_years(netflix: list, links: dict) -> list:
    """The WWW release year is a year source (soft). A Top 10 title gets the
    release years, and the year suffix, of the one WWW title it links to; none when the link is
    missing or names several WWW titles. It also gets that WWW title's original titles (a
    ranking signal), when all its WWW pairs give the same ones, and the
    age check's scope when any pair has a differing original (the stricter reading)."""
    years: dict[str, set[int]] = defaultdict(set)
    originals: dict[str, set[tuple[str, ...]]] = defaultdict(set)
    differs: dict[str, bool] = defaultdict(bool)
    for _k, nt, _m in netflix:
        if nt.source == "www":
            years[nt.title_a] |= nt.release_years
            if nt.year_suffix:
                years[nt.title_a].add(nt.year_suffix)
            originals[nt.title_a].add(nt.original_titles)
            differs[nt.title_a] |= nt.differing_original
    out = []
    for key, nt, m in netflix:
        if nt.source == "top10" and len(links[key][1]) == 1 and links[key][0] != "none":
            www = links[key][1][0]
            req = originals.get(www, set())
            nt = replace(
                nt,
                release_years=frozenset(years.get(www, ())),
                original_titles=next(iter(req)) if len(req) == 1 else (),
                differing_original=differs.get(www, False),
            )
        out.append((key, nt, m))
    return out


NULL_TEXT = "\\N"  # Hive TEXTFILE's null marker
WORK_DIR = ROOT / "data/derived/matching"


def to_text(v) -> str:
    if v is None:
        return NULL_TEXT
    t = ("true" if v else "false") if isinstance(v, bool) else str(v)
    if t == NULL_TEXT or any(ch in t for ch in "\t\n\r"):
        raise SystemExit(f"value cannot be written to the TSV as is: {t!r}")
    return t


def table_exists(t: Trino, schema: str, name: str) -> bool:
    cat, sch = schema.split(".")
    rows = t.q(
        f"select count(*) from {cat}.information_schema.tables"
        f" where table_schema = {lit(sch)} and table_name = {lit(name)}"
    )
    return rows[0][0] == 1


def recover_table(t: Trino, schema: str, name: str) -> None:
    """A run that failed between its two renames left <name>__old and no <name>: rename it back."""
    if not table_exists(t, schema, name) and table_exists(t, schema, f"{name}__old"):
        t.q(f"alter table {schema}.{name}__old rename to {schema}.{name}")
        print(f"recovered {schema}.{name} from {name}__old")


def check_override_tconsts(t: Trino, overrides: dict[str, str]) -> None:
    """Every tconst in the overrides file must exist in IMDb staging (not tvEpisode)."""
    ids = sorted({v for v in overrides.values() if v != "no_match"})
    if not ids:
        return
    found = {
        r[0]
        for r in t.q(
            f"select tconst from {A}.stg_imdb_title_basics where title_type <> 'tvEpisode'"
            f" and tconst in ({', '.join(lit(i) for i in ids)})"
        )
    }
    if missing := set(ids) - found:
        raise SystemExit(f"{len(missing)} override tconst(s) not in IMDb staging: {OVERRIDES}")


def write_table(
    t: Trino, name: str, columns: list[tuple[str, str]], rows: list[tuple], schema: str = OUT_SCHEMA
) -> None:
    """Load the rows in one step, the way ingestion loads raw files
    (ingestion/trino_load.py load_tsv): a TSV uploaded to Garage, read by a TEXTFILE external table,
    copied with CREATE TABLE AS into <name>__new, then swapped in. No large VALUES statement is
    planned on Trino's heap (the run-2 out-of-memory error)."""
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    local = WORK_DIR / f"{name}.tsv"
    with local.open("w", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(c for c, _ in columns) + "\n")
        for r in rows:
            f.write("\t".join(to_text(v) for v in r) + "\n")
    folder = f"landing/matching/{name}/{run_id}"
    key = f"{folder}/{name}.tsv"
    s3.put(local, key)
    if s3.size(key) != local.stat().st_size:
        raise SystemExit(f"upload of {local} is not whole")
    ext = f"{LANDING_SCHEMA}.matching_{name}_{run_id.lower()}"
    new, final = f"{schema}.{name}__new", f"{schema}.{name}"
    try:
        t.q(f"drop table if exists {ext}")
        t.q(
            f"create table {ext} ({', '.join(f'{c} varchar' for c, _ in columns)})"
            " with (format = 'TEXTFILE', textfile_field_separator = U&'\\0009',"
            f" skip_header_line_count = 1, external_location = 's3://warehouse/{folder}/')"
        )
        t.q(f"drop table if exists {new}")
        select = ", ".join(f"cast({c} as {ty}) as {c}" for c, ty in columns)
        t.q(f"create table {new} as select {select} from {ext}")
    finally:
        t.q(f"drop table if exists {ext}")
        s3.delete(key)
    ((n,),) = t.q(f"select count(*) from {new}")
    if n != len(rows):
        raise SystemExit(f"{new}: wrote {n} rows, expected {len(rows)}")
    # Trino cannot replace a table in one step. The old table is renamed to <name>__old first and
    # dropped only after the new one has its final name, so a failure in between leaves the old
    # rows in <name>__old (recover_table puts them back on the next run).
    old = f"{schema}.{name}__old"
    t.q(f"drop table if exists {old}")
    if table_exists(t, schema, name):
        t.q(f"alter table {final} rename to {old}")
    t.q(f"alter table {new} rename to {final}")
    t.q(f"drop table if exists {old}")


def decision_row(key, nt: NetflixTitle, m: dict, d: Decision, load_id: str, at: str) -> tuple:
    cands = json.dumps([[c.tconst, c.stage, c.field, c.score] for c in d.candidates])
    return (
        key, nt.source, nt.title_a, nt.title_b, m["ctype"], m["in_global"], m["in_countries"],
        m["first_week"].isoformat() if m["first_week"] else None, d.status, d.reason, d.tconst,
        d.stage, d.matched_field, d.score, d.season_number, d.season_in_imdb, cands, load_id, at,
    )  # fmt: skip


MATCH_COLUMNS = [
    ("netflix_key", "varchar"), ("netflix_source", "varchar"), ("title_a", "varchar"),
    ("title_b", "varchar"), ("content_types", "varchar"), ("in_global", "boolean"),
    ("in_countries", "boolean"), ("first_week", "date"), ("status", "varchar"),
    ("reason", "varchar"), ("tconst", "varchar"), ("stage", "integer"),
    ("matched_field", "varchar"), ("score", "double"), ("season_number", "integer"),
    ("season_in_imdb", "boolean"), ("candidates", "varchar"), ("imdb_load_id", "varchar"),
    ("matched_at", "timestamp(6) with time zone"),
]  # fmt: skip
LINK_COLUMNS = [
    ("netflix_key", "varchar"), ("show_title", "varchar"), ("season_title", "varchar"),
    ("content_type", "varchar"), ("link_kind", "varchar"), ("www_titles", "varchar"),
]  # fmt: skip


def run() -> int:
    t0 = time.monotonic()
    t = Trino()
    load_id, fset, max_week, www_ids = stale_cutoffs(t)
    print(f"IMDb load {load_id}, filter set {fset}; Top 10 weeks after {max_week} are stale")
    netflix = read_netflix(t, max_week, www_ids)
    print(f"Netflix titles: {len(netflix)}")
    imdb, index = read_imdb(t, netflix)
    print(f"IMDb candidate titles: {len(imdb)}")
    overrides = read_overrides()
    check_override_tconsts(t, overrides)
    at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    top10 = [x for x in netflix if x[1].source == "top10"]
    www_set = {nt.title_a for _k, nt, _m in netflix if nt.source == "www"}
    links = www_link(top10, www_set)
    netflix = with_linked_years(netflix, links)
    rows = []
    for key, nt, m in netflix:
        cand_ids = set()
        for s, _r in nt.strings:
            for k in title_keys(s):
                cand_ids |= index.get(k, set())
        d = decide(nt, (imdb[c] for c in sorted(cand_ids)), overrides.get(key))
        rows.append(decision_row(key, nt, m, d, load_id, at))
    keys = [r[0] for r in rows]
    if len(set(keys)) != len(keys):
        raise SystemExit("duplicate netflix_key")
    if unknown := set(overrides) - set(keys):
        raise SystemExit(f"{len(unknown)} override(s) name no current Netflix title: {OVERRIDES}")
    t.q(f"create schema if not exists {OUT_SCHEMA}")
    for name in ("title_match", "top10_www_link"):
        recover_table(t, OUT_SCHEMA, name)
    write_table(t, "title_match", MATCH_COLUMNS, rows)
    link_rows = [
        (k, nt.title_a, nt.title_b, m["ctype"], links[k][0], json.dumps(links[k][1]))
        for k, nt, m in top10
    ]
    write_table(t, "top10_www_link", LINK_COLUMNS, link_rows)
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    counts = defaultdict(int)
    for r in rows:
        counts[(r[1], r[8], r[9])] += 1
    for k in sorted(counts, key=str):
        print(f"  {k[0]}\t{k[1]}\t{k[2]}\t{counts[k]}")
    print(f"wrote {len(rows)} title_match rows, {len(link_rows)} link rows; "
          f"{time.monotonic() - t0:.1f} s; peak RSS {rss} KB")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(run())
