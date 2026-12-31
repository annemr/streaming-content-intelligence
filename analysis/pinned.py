"""The pinned analysis schema: the published analysis reads only iceberg.analysis_pinned.

    uv run python -m analysis.pinned build-inputs   # raw as of RAW_AS_OF -> staging, match, marts
    uv run python -m analysis.pinned create         # one-time copy into analysis_pinned, tagged
    uv run python -m analysis.pinned verify         # compare analysis_pinned with the manifest

Why: the live `analytics` tables are dropped and built again by every weekly refresh, and the
title matcher rewrites its tables, so a published number could change with no change to the
analysis (it did on 2026-12-31). The approach follows the evaluation project's frozen copy:
a one-time CTAS copy in its own schema, an Iceberg tag on every copy, and a committed
manifest that `verify` compares against. The tag does not block writes; `verify` detects drift.

build-inputs: views of every raw table as it was before RAW_AS_OF (schema RAW), then the dbt
build of staging and the marts that need only staging into BUILD, the title matcher on BUILD into
MATCH, and the dbt build of the matching models into BUILD. Netflix's newest load before RAW_AS_OF
is the one the published analysis used (2026-12-21); IMDb and What We Watched had no later load.

create: stops if PINNED exists or the working tree has changes. Copies the analysis inputs from
BUILD (the two Top 10 facts cut to WINDOW_END), the two raw loads x06_load_diff compares, builds
the metric models on the copies into PINNED (dbt, var metric_inputs), checks rows and checksum
of every copy against its source, tags every table (pyiceberg 0.12.0; Trino 483 documents reading
a tag but not creating one) and writes MANIFEST. One table at a time.

verify: a table is changed if its columns, newest snapshot id, tag (in "<table>$refs"), or rows
and checksum, now or read FOR VERSION AS OF the tag, differ from MANIFEST.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PINNED = "analysis_pinned"
RAW = "analysis_pin_raw"
BUILD = "analysis_pin_build"
MATCH = "analysis_pin_matching"
RAW_AS_OF = "2026-12-22 00:00:00 UTC"
WINDOW_END = "2026-12-06"
TAG = "pinned_2026_12_06"
MANIFEST = ROOT / "docs" / "analysis" / "pinned.json"
USER = "analysis-pin"

RAW_TABLES = [
    "netflix_top10_global",
    "netflix_top10_countries",
    "netflix_www",
    "imdb_title_basics",
    "imdb_title_episode",
    "imdb_title_ratings",
    "imdb_title_akas",
]
# Copied from BUILD, with the row filter.
INPUTS = {
    "fct_title_week_global": f"week_end <= date '{WINDOW_END}'",
    "fct_title_week_country_rank": f"week_end <= date '{WINDOW_END}'",
    "dim_country": "true",
    "fct_title_halfyear": "true",
    "dim_title": "true",
    "dim_season": "true",
}
# The two loads docs/analysis/staying-power/queries/x06_load_diff.sql compares.
RAW_LOADS = (
    "raw_netflix_top10_global",
    "netflix_top10_global",
    ("netflix_top10_global-37fbd92dcf9b8c43", "netflix_top10_global-678d351229928c6f"),
)
# Built on the copies by dbt: the metric models the analysis queries read.
METRICS = [
    "mtr_run_half_life",
    "mtr_run_weeks_charted",
    "mtr_title_week_running_weeks",
    "mtr_title_week_views",
    "rpt_cumulative_weeks_differences",
    "mtr_run_country_reach",
]


def connect():
    import trino

    return trino.dbapi.connect(host="127.0.0.1", port=8080, user=USER, catalog="iceberg").cursor()


def q(cur, sql: str) -> list:
    cur.execute(sql)
    return cur.fetchall()


def _dbt(args: list[str], schema: str, vars_: dict) -> None:
    v = "{" + ", ".join(f"{k}: {val}" for k, val in vars_.items()) + "}"
    cmd = [str(Path(sys.executable).parent / "dbt"), *args, "--no-use-colors", "--project-dir",
           "dbt", "--profiles-dir", "dbt", "--vars", v]  # fmt: skip
    r = subprocess.run(cmd, cwd=ROOT, env={**os.environ, "DBT_SCHEMA": schema}, text=True,
                       capture_output=True)  # fmt: skip
    lines = r.stdout.splitlines()
    print(next((ln for ln in reversed(lines) if "Done." in ln), r.stderr[-500:]))
    if r.returncode:
        print(r.stdout[-4000:])
        raise SystemExit(f"dbt {args[0]} failed")


def build_inputs() -> int:
    cur = connect()
    q(cur, f"create schema if not exists iceberg.{RAW}")
    for t in RAW_TABLES:
        q(cur, f"create or replace view iceberg.{RAW}.{t} as select * from iceberg.raw.{t} "
               f"where _loaded_at < timestamp '{RAW_AS_OF}'")  # fmt: skip
    q(cur, f"create or replace view iceberg.{RAW}.load_manifest as select * from "
           f"iceberg.raw.load_manifest where loaded_at < timestamp '{RAW_AS_OF}'")  # fmt: skip
    q(cur, f"create or replace view iceberg.{RAW}.load_retired as select * from "
           f"iceberg.raw.load_retired where retired_at < timestamp '{RAW_AS_OF}'")  # fmt: skip
    print(f"raw views in {RAW}, as of {RAW_AS_OF}")
    for t in ("netflix_top10_global", "netflix_top10_countries"):
        ((load,),) = q(cur, f"select _load_id from iceberg.{RAW}.{t} "
                            f"order by _loaded_at desc limit 1")  # fmt: skip
        print(f"  newest {t} load: {load}")
    _dbt(["build", "--exclude", "tag:sample", "tag:fixture", "source:matching+"], BUILD,
         {"raw_schema": RAW})  # fmt: skip
    r = subprocess.run([sys.executable, "-m", "matching", "run"], cwd=ROOT, text=True,
                       env={**os.environ, "SIP_MATCHING_INPUT_SCHEMA": BUILD,
                            "SIP_MATCHING_OUTPUT_SCHEMA": MATCH})  # fmt: skip
    if r.returncode:
        raise SystemExit("matcher failed")
    _dbt(["build", "--select", "source:matching+", "--exclude", "tag:sample", "tag:fixture"], BUILD,
         {"raw_schema": RAW, "matching_schema": MATCH})  # fmt: skip
    return 0


def columns(cur, table: str) -> list[str]:
    return [c for (c,) in q(cur, f"select column_name from iceberg.information_schema.columns "
                                 f"where table_schema = '{PINNED}' and table_name = '{table}' "
                                 f"order by ordinal_position")]  # fmt: skip


def row_items(cur, table: str) -> list[str]:
    """The table's columns for the checksum row. Trino 483 cannot cast a timestamp with time zone
    to json ("Unsupported type"), so those columns go in as their text."""
    types = q(cur, f"select column_name, data_type from iceberg.information_schema.columns "
                   f"where table_schema = '{PINNED}' and table_name = '{table}' "
                   f"order by ordinal_position")  # fmt: skip
    return [f'cast("{c}" as varchar)' if "with time zone" in ty else f'"{c}"' for c, ty in types]


def fingerprint(cur, relation: str, items: list[str], version: str = "") -> tuple[int, str]:
    row = ", ".join(items)
    ((n, h),) = q(cur, f"select count(*), to_hex(checksum(cast(row({row}) as json))) "
                       f"from {relation}{version}")  # fmt: skip
    return n, h


def newest_snapshot(cur, table: str) -> int:
    ((sid,),) = q(cur, f'select snapshot_id from iceberg.{PINNED}."{table}$snapshots" '
                       f"order by committed_at desc limit 1")  # fmt: skip
    return sid


def tables(cur) -> list[str]:
    return sorted(t for (t,) in q(cur, f"show tables from iceberg.{PINNED}"))


def create() -> int:
    if subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True,
                      text=True).stdout.strip():  # fmt: skip
        raise SystemExit("the working tree has changes: commit first, so the manifest's commit "
                         "describes the code that built the copy")  # fmt: skip
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                            text=True, check=True).stdout.strip()  # fmt: skip
    cur = connect()
    if q(cur, f"show schemas from iceberg like '{PINNED}'"):
        raise SystemExit(f"iceberg.{PINNED} exists: the pinned copy is made once")
    q(cur, f"create schema iceberg.{PINNED}")
    sources = {}
    for t, where in INPUTS.items():
        q(cur, f"create table iceberg.{PINNED}.{t} as select * from iceberg.{BUILD}.{t} "
               f"where {where}")  # fmt: skip
        sources[t] = f"(select * from iceberg.{BUILD}.{t} where {where})"
        print(f"copied {t}")
    name, raw, loads = RAW_LOADS
    in_list = ", ".join(f"'{x}'" for x in loads)
    q(cur, f"create table iceberg.{PINNED}.{name} as select * from iceberg.raw.{raw} "
           f"where _load_id in ({in_list})")  # fmt: skip
    sources[name] = f"(select * from iceberg.raw.{raw} where _load_id in ({in_list}))"
    print(f"copied {name}")
    for t, src in sources.items():
        items = row_items(cur, t)
        if fingerprint(cur, f"iceberg.{PINNED}.{t}", items) != fingerprint(cur, src + " s", items):
            raise SystemExit(f"{t}: the copy differs from its source")
    _dbt(["run", "--select", *METRICS], PINNED, {"metric_inputs": PINNED})
    from ingestion.wap import catalog

    cat = catalog()
    manifest = {"schema": PINNED, "tag": TAG, "commit": commit, "raw_as_of": RAW_AS_OF,
                "window_end": WINDOW_END, "tables": {}}  # fmt: skip
    for t in tables(cur):
        cols = columns(cur, t)
        sid = newest_snapshot(cur, t)
        cat.load_table((PINNED, t)).manage_snapshots().create_tag(sid, TAG).commit()
        n, h = fingerprint(cur, f"iceberg.{PINNED}.{t}", row_items(cur, t))
        manifest["tables"][t] = {"rows": n, "checksum": h, "snapshot_id": sid, "columns": cols}
        print(f"tagged {t}: {n} rows, snapshot {sid}")
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"manifest: {MANIFEST.relative_to(ROOT)}")
    return 0


def verify() -> int:
    m = json.loads(MANIFEST.read_text())
    cur = connect()
    bad = []
    if tables(cur) != sorted(m["tables"]):
        bad.append(f"tables: {tables(cur)} against {sorted(m['tables'])}")
    for t, want in m["tables"].items():
        cols = columns(cur, t)
        if cols != want["columns"]:
            bad.append(f"{t}: columns differ")
            continue
        if newest_snapshot(cur, t) != want["snapshot_id"]:
            bad.append(f"{t}: newest snapshot is not the tagged one")
        refs = q(cur, f'select type, snapshot_id from iceberg.{PINNED}."{t}$refs" '
                      f"where name = '{m['tag']}'")  # fmt: skip
        if refs != [["TAG", want["snapshot_id"]]] and refs != [("TAG", want["snapshot_id"])]:
            bad.append(f"{t}: tag {m['tag']} is {refs}")
        rel = f"iceberg.{PINNED}.{t}"
        for label, ver in (("now", ""), ("at the tag", f" for version as of '{m['tag']}'")):
            if list(fingerprint(cur, rel, row_items(cur, t), ver)) != [
                want["rows"],
                want["checksum"],
            ]:
                bad.append(f"{t}: rows or checksum {label} differ")
    for b in bad:
        print("CHANGED", b)
    print(
        f"{len(m['tables'])} tables checked: " + ("no change" if not bad else f"{len(bad)} changes")
    )
    return 1 if bad else 0


if __name__ == "__main__":
    commands = {"build-inputs": build_inputs, "create": create, "verify": verify}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(f"usage: python -m analysis.pinned {{{'|'.join(commands)}}}")
    if not re.fullmatch(r"[a-z_]+", PINNED):
        sys.exit("bad schema name")
    sys.exit(commands[sys.argv[1]]())
