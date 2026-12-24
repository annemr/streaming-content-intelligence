"""Build iceberg.raw_dev: about 3% of Netflix title families chosen by hash, the golden-set titles,
and the IMDb candidates of those titles.

A family is one Top 10 show title (all seasons, both Top 10 sources) plus the What We Watched
titles the matcher links to it; an unlinked What We Watched title is its own family. Rows are
copied from iceberg.raw unchanged (every load), so staging on raw_dev applies the same rules.
Reads the full staging in iceberg.analytics: run `make transform` first.
"""

import hashlib
import sys
from datetime import date
from pathlib import Path

from ingestion.trino_load import Trino
from matching.run import lit, read_imdb, read_netflix, www_link

RAW = "iceberg.raw"
DEV = "iceberg.raw_dev"
ROOT = Path(__file__).resolve().parent.parent
# Show titles of the golden-set rows (sets 1 and 2), one per line: always kept in the sample.
GOLDEN_SHOWS = ROOT / "devsample" / "golden_shows.txt"
BUCKETS, KEEP = 10_000, 300  # 3%
CHUNK = 500


def in_hash_sample(family: str) -> bool:
    h = int.from_bytes(hashlib.sha256(family.encode("utf-8")).digest()[:8], "big")
    return h % BUCKETS < KEEP


def golden_shows(path: Path = GOLDEN_SHOWS) -> set[str]:
    """Show titles of the golden rows (sets 1 and 2), from devsample/golden_shows.txt."""
    return {line for line in path.read_text(encoding="utf-8").splitlines() if line}


def select(shows: set[str], links: dict[str, set[str]], www: set[str], golden: set[str]):
    """Sampled Top 10 show titles and What We Watched titles.

    shows: every Top 10 show title; links: show title -> WWW titles the matcher links to it;
    www: every WWW title_english; golden: show titles always kept."""
    if missing := golden - shows:
        raise SystemExit(f"{len(missing)} golden show title(s) not in staging")
    top = {s for s in shows if s in golden or in_hash_sample("top10\x1f" + s)}
    linked = set().union(*links.values()) if links else set()
    w = {e for s in top for e in links.get(s, ())}
    w |= {e for e in www - linked if in_hash_sample("www\x1f" + e)}
    return top, w


def keys_table(t: Trino, name: str, cols: str, rows: list[tuple]) -> None:
    t.q(f"drop table if exists {DEV}.{name}")
    t.q(f"create table {DEV}.{name} ({cols})")
    for i in range(0, len(rows), CHUNK):
        vals = ", ".join("(" + ", ".join(lit(v) for v in r) + ")" for r in rows[i : i + CHUNK])
        t.q(f"insert into {DEV}.{name} values {vals}")


def unquote(col: str) -> str:
    """The SQL of dbt macro unquote_csv (dbt/macros/staging.sql)."""
    return (f"case when {col} like '\"%\"' then replace(substr({col}, 2, length({col}) - 2),"
            f" '\"\"', '\"') else {col} end")  # fmt: skip


# raw table -> filter on alias r (keys tables in raw_dev)
SHOW_FILTER = f"{unquote('r.show_title')} in (select show_title from {DEV}.keys_show)"
FILTERS = {
    "netflix_top10_global": SHOW_FILTER,
    "netflix_top10_countries": SHOW_FILTER,
    # staging's title-row test (stg_netflix_www_titles): keep every other row of every load
    "netflix_www": (
        "not (coalesce(r.col_b, '') <> '' and regexp_like(coalesce(r.col_e, ''), '^[0-9]+$'))"
        f" or exists (select 1 from {DEV}.keys_www k where k._load_id = r._load_id"
        " and k.sheet_name = r.sheet_name and k.sheet_row = cast(r.sheet_row as integer))"
    ),
    "imdb_title_basics": f"r.tconst in (select tconst from {DEV}.keys_tconst)",
    "imdb_title_ratings": f"r.tconst in (select tconst from {DEV}.keys_tconst)",
    "imdb_title_akas": f"r.titleid in (select tconst from {DEV}.keys_tconst)",
    "imdb_title_episode": f"r.parenttconst in (select tconst from {DEV}.keys_tconst)",
    "load_manifest": "true",
    "load_retired": "true",
}


def main() -> int:
    t = Trino()
    a = "iceberg.analytics"
    try:
        t.q(f"select 1 from {a}.stg_netflix_www_titles limit 1")
    except Exception as e:  # noqa: BLE001
        raise SystemExit(f"staging not found in {a} ({e}). run make transform first") from e
    netflix = read_netflix(t, date.max, set())
    top10 = [x for x in netflix if x[1].source == "top10"]
    www = {nt.title_a for _k, nt, _m in netflix if nt.source == "www"}
    links: dict[str, set[str]] = {}
    by_key = {k: nt.title_a for k, nt, _m in top10}
    for key, (_kind, titles) in www_link(top10, www).items():
        links.setdefault(by_key[key], set()).update(titles)
    shows = set(by_key.values())
    top, w = select(shows, links, www, golden_shows())
    sampled = [x for x in netflix if (x[1].source == "top10" and x[1].title_a in top)
               or (x[1].source == "www" and x[1].title_a in w)]  # fmt: skip
    imdb, _index = read_imdb(t, sampled)
    tconsts = sorted(imdb)
    www_rows = t.q(f"select _load_id, sheet_name, sheet_row, title_english, is_other_row"
                   f" from {a}.stg_netflix_www_titles")  # fmt: skip
    # the Other Shows / Other Movies total rows (R6c) are kept whole, like the header rows
    www_keys = sorted({(lid, sn, sr) for lid, sn, sr, e, other in www_rows if other or e in w})
    t.q(f"create schema if not exists {DEV}")
    keys_table(t, "keys_show", "show_title varchar", [(s,) for s in sorted(top)])
    keys_table(t, "keys_www", "_load_id varchar, sheet_name varchar, sheet_row integer", www_keys)
    keys_table(t, "keys_tconst", "tconst varchar", [(c,) for c in tconsts])
    print(f"families: Top 10 shows {len(top)} of {len(shows)}, WWW titles {len(w)} of "
          f"{len(www)}; Netflix titles {len(sampled)} of {len(netflix)}; IMDb candidates "
          f"{len(tconsts)}")  # fmt: skip
    for table, where in FILTERS.items():
        t.q(f"drop table if exists {DEV}.{table}")
        t.q(f"create table {DEV}.{table} as select r.* from {RAW}.{table} r where {where}")
        ((n,),) = t.q(f"select count(*) from {DEV}.{table}")
        print(f"{DEV}.{table}\t{n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
