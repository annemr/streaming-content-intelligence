"""Release-cohort analysis: staying power of new releases against catalog titles, by the IMDb
match. Numbers only, no conclusions; every saved result is an aggregate.

Every query in docs/analysis/release-cohorts/queries/ reads `cohorts`: the staying-power
`included` runs (analysis.staying_power), each with its cohort from `cohort_input` (one row per
run: year of its first charted week, IMDb match status and start year, season number). The cohort,
in this order:
- `unmatched`: the title is not matched to IMDb, or has no start year;
- `later_season`: a TV run whose Netflix season title, after the show title, holds "Season N",
  "Part N", "Volume N" or "Chapter N" with N >= 2, or is the show title followed by a number
  N >= 2 (alone or before a colon); IMDb's start year is the series' year, so it cannot date a
  later season. A number inside the show title itself never counts;
- `before_start`: the first charted week is in a year before the IMDb start year;
- `new_release`: in the start year or the year after;
- `catalog`: 2 or more years after.

Run (repo root, stack up, dbt built). The published results use the staying-power window (weeks
ending up to 2026-12-06): `main` ran on a copy of the analytics facts cut to that week.
    uv run python -m analysis.release_cohorts
Each query's output goes to docs/analysis/release-cohorts/results/<query>.txt. A per-run export
(cohort and Netflix fields only, no IMDb value) goes to data/release-cohorts/runs.tsv
(git-ignored) for the independent check.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

from analysis import staying_power as sp

ROOT = sp.ROOT
QUERY_DIR = ROOT / "docs" / "analysis" / "release-cohorts" / "queries"
OUT_DIR = ROOT / "docs" / "analysis" / "release-cohorts" / "results"
EXPORT = ROOT / "data" / "release-cohorts" / "runs.tsv"

QUERIES = [
    "d01_population",
    "d02_weeks_by_cohort",
    "d03_spearman",
    "d04_bins",
    "d05_sensitivity_definition",
    "d06_sensitivity_period",
]

COHORTS = r"""
select
    i.*,
    case
        when c.match_status is null or c.match_status <> 'matched' or c.imdb_start_year is null
            then 'unmatched'
        when i.list like 'TV%' and (
            coalesce(try_cast(regexp_extract(
                case
                    when starts_with(c.season_title, i.show_title)
                        then substr(c.season_title, length(i.show_title) + 1)
                    else c.season_title
                end,
                '\b(?:Season|Part|Volume|Chapter) (\d+)\b', 1
            ) as integer), 0) >= 2
            or (
                starts_with(c.season_title, i.show_title)
                and coalesce(try_cast(regexp_extract(
                    substr(c.season_title, length(i.show_title) + 1), '^ (\d+)(?::.*)?$', 1
                ) as integer), 0) >= 2
            )
        ) then 'later_season'
        when c.first_charted_year < c.imdb_start_year then 'before_start'
        when c.first_charted_year - c.imdb_start_year <= 1 then 'new_release'
        else 'catalog'
    end as cohort
from included as i
left join cohort_input as c
    on i.title_key = c.title_key and i.season_key = c.season_key
"""


def read(name: str) -> str:
    return (QUERY_DIR / f"{name}.sql").read_text(encoding="utf-8")


def compose(body: str, runs_sql: str, cohort_input_sql: str) -> str:
    """Put `runs`, `included`, `cohort_input` and `cohorts` in front of a query."""
    body = sp._strip_comments(body)
    prefix = (
        f"with runs as (\n{sp._strip_comments(runs_sql)}\n),\n"
        f"included as ({sp.INCLUDED}),\n"
        f"cohort_input as (\n{sp._strip_comments(cohort_input_sql)}\n),\n"
        f"cohorts as ({COHORTS})"
    )
    if body[:4].lower() == "with" and body[4:5].isspace():
        return f"{prefix},\n{body[5:]}"
    return f"{prefix}\n{body}"


def main(schema: str = sp.PINNED, out_dir: Path = OUT_DIR, export: Path = EXPORT) -> int:
    """Run every D query on `schema` (the pinned schema unless a check points it elsewhere);
    write results and the export."""

    def in_schema(sql: str) -> str:
        return sql.replace(f"{sp.PINNED}.", f"{schema}.")

    cursor = sp.connect()
    runs_sql = in_schema(sp.read("runs"))
    cohort_input_sql = in_schema(read("cohort_input"))
    started = datetime.now(UTC).strftime("%Y-%m-%d")
    _, window = sp.execute(cursor, in_schema(sp._strip_comments(sp.read("x05_window"))))
    common = sp.header_common(window[0][0], window[0][1], started)
    for name in QUERIES:
        cols, rows = sp.execute(cursor, compose(read(name), runs_sql, cohort_input_sql))
        header = [f"query: docs/analysis/release-cohorts/queries/{name}.sql", *common]
        sp.write_tsv(out_dir / f"{name}.txt", header, cols, rows)
        print(f"{name}: {len(rows)} rows")
    cols, rows = sp.execute(
        cursor,
        compose(
            "select list, title_key, season_key, week_one_hours, weeks_charted, cohort "
            "from cohorts order by list, title_key, season_key",
            runs_sql,
            cohort_input_sql,
        ),
    )
    sp.write_tsv(export, ["query: per-run export (git-ignored)", *common], cols, rows)
    print(f"export: {len(rows)} runs -> {export}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
