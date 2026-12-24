"""Audits of a load's branch before it is published. Each audit is one Trino query on
the branch (`FOR VERSION AS OF '<branch>'`, Trino 483 Iceberg connector docs) that returns the
number of violations; 0 passes.

Every table:
- rows_match_file: the branch holds exactly the file's rows under this load_id.
- rows_carry_file_hash: every row of the load carries this file's sha256.
- other_loads_unchanged: every other load_id has the same row count as on main.

Netflix Top 10 (the weekly drop), on the load's rows. Facts checked on the 2026-12-03 file before
these were written:
- weeks_are_sundays: `week` is an ISO date and a Sunday (a week ends on Sunday).
- weeks_contiguous: every week after the first has the week 7 days before it (no gap, no
  off-cycle week).
- categories_known: only the categories the source has ever had.
- ranks_complete: each list (week, category; per country for countries) has ranks 1 to 10 once.
- categories_complete: each week (and country) has every category.
- numbers_valid: hours, views, runtime and weeks-in-top-10 are non-negative numbers (views and
  runtime may be empty: the first weeks have none).
- history_kept: every list key (week; country and week for countries) of the load just before
  this one is still in it (the file is the whole history, so it only grows). "Just before" is
  the latest other load on main with an earlier _loaded_at, so a backfill of an older file is
  compared with the load before it, not with a newer one. It passes when there is no earlier
  load (a table's first load, or a backfill of its oldest file).
"""

from dataclasses import dataclass
from datetime import datetime

from ingestion.trino_load import RAW_SCHEMA, Trino, ident, lit, ts_lit

TOP10 = {
    "netflix_top10_global": {
        "keys": ["week"],
        "categories": [
            "Films (English)",
            "Films (Non-English)",
            "TV (English)",
            "TV (Non-English)",
        ],  # fmt: skip
        "numbers": {
            "weekly_hours_viewed": "^[0-9]+$",
            "weekly_views": "^([0-9]+)?$",
            "runtime": r"^([0-9]+(\.[0-9]+)?)?$",
            "cumulative_weeks_in_top_10": "^[1-9][0-9]*$",
        },
    },
    "netflix_top10_countries": {
        "keys": ["country_iso2", "week"],
        "categories": ["Films", "TV"],
        "numbers": {"cumulative_weeks_in_top_10": "^[1-9][0-9]*$"},
    },
}


@dataclass(frozen=True)
class Check:
    name: str
    sql: str  # returns one row, one column: the number of violations


def checks(
    table: str, *, branch: str, base_snapshot_id: int | None, load_id: str, sha256: str,
    expected_rows: int, loaded_at: datetime, schema: str = RAW_SCHEMA,
) -> list[Check]:  # fmt: skip
    t = f"{schema}.{ident(table)}"
    on_branch = f"{t} FOR VERSION AS OF {lit(branch)}"
    lid = lit(load_id)
    load = f"(SELECT * FROM {on_branch} WHERE _load_id = {lid})"
    out = [
        Check("rows_match_file", f"SELECT abs(count(*) - {int(expected_rows)}) FROM {load}"),
        Check(
            "rows_carry_file_hash",
            f"SELECT count_if(_file_sha256 IS DISTINCT FROM {lit(sha256)}) FROM {load}",
        ),
    ]
    if base_snapshot_id is None:
        out.append(
            Check(
                "other_loads_unchanged",
                f"SELECT count(*) FROM {on_branch} WHERE _load_id <> {lid}",
            )
        )
    else:
        on_main = f"{t} FOR VERSION AS OF {int(base_snapshot_id)}"
        out.append(
            Check(
                "other_loads_unchanged",
                f"WITH b AS (SELECT _load_id, count(*) AS n FROM {on_branch}"
                f" WHERE _load_id <> {lid} GROUP BY _load_id),"
                f" m AS (SELECT _load_id, count(*) AS n FROM {on_main}"
                f" WHERE _load_id <> {lid} GROUP BY _load_id)"
                " SELECT count(*) FROM b FULL OUTER JOIN m ON b._load_id = m._load_id"
                " WHERE b.n IS DISTINCT FROM m.n",
            )
        )
    spec = TOP10.get(table)
    if spec is None:
        return out
    keys = ", ".join(spec["keys"])
    cats = ", ".join(lit(c) for c in spec["categories"])
    n_cats = len(spec["categories"])
    bad_number = " OR ".join(
        f"NOT coalesce(regexp_like({ident(c)}, {lit(rx)}), false)"
        for c, rx in spec["numbers"].items()
    )
    out += [
        Check(
            "weeks_are_sundays",
            "SELECT count_if(try_cast(week AS date) IS NULL"
            f" OR day_of_week(try_cast(week AS date)) <> 7) FROM {load}",
        ),
        Check(
            "weeks_contiguous",
            # Every week after the first has the week 7 days before it.
            f"WITH d AS (SELECT DISTINCT try_cast(week AS date) AS w FROM {load}"
            " WHERE try_cast(week AS date) IS NOT NULL)"
            " SELECT count(*) FROM d WHERE w > (SELECT min(w) FROM d)"
            " AND date_add('day', -7, w) NOT IN (SELECT w FROM d)",
        ),
        Check(
            "categories_known",
            f"SELECT count_if(category IS NULL OR category NOT IN ({cats})) FROM {load}",
        ),
        Check(
            "ranks_complete",
            f"SELECT count(*) FROM (SELECT {keys}, category FROM {load}"
            f" GROUP BY {keys}, category HAVING count(*) <> 10"
            " OR count(DISTINCT weekly_rank) <> 10"
            " OR coalesce(min(try_cast(weekly_rank AS integer)), 0) <> 1"
            " OR coalesce(max(try_cast(weekly_rank AS integer)), 0) <> 10)",
        ),
        Check(
            "categories_complete",
            f"SELECT count(*) FROM (SELECT {keys} FROM {load}"
            f" GROUP BY {keys} HAVING count(DISTINCT category) <> {n_cats})",
        ),
        Check("numbers_valid", f"SELECT count_if({bad_number}) FROM {load}"),
    ]
    if base_snapshot_id is not None:
        on_main = f"{t} FOR VERSION AS OF {int(base_snapshot_id)}"
        out.append(
            Check(
                "history_kept",
                f"WITH prev AS (SELECT _load_id FROM {on_main} WHERE _load_id <> {lid}"
                f" GROUP BY _load_id HAVING max(_loaded_at) < {ts_lit(loaded_at)}"
                " ORDER BY max(_loaded_at) DESC, _load_id DESC LIMIT 1),"
                f" pw AS (SELECT DISTINCT {keys} FROM {on_main}"
                " WHERE _load_id IN (SELECT _load_id FROM prev)),"
                f" nw AS (SELECT DISTINCT {keys} FROM {load})"
                f" SELECT count(*) FROM (SELECT {keys} FROM pw EXCEPT SELECT {keys} FROM nw)",
            )
        )
    return out


def run(t: Trino, checks_: list[Check]) -> list[str]:
    """Run every check (no short cut, so a report names all failures). Returns the failures as
    "<name>: <n> violations"."""
    failures = []
    for c in checks_:
        (n,) = t.q(c.sql)[0]
        if n != 0:
            failures.append(f"{c.name}: {n} violations")
    return failures
