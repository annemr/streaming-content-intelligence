"""Staying-power analysis: run the saved queries and save their output. Numbers only, no
conclusions.

Every query in docs/analysis/staying-power/queries/ reads two relations:
- `runs`, one row per global Top 10 run, defined by runs.sql;
- `included`, the runs that are neither censored nor merged-work titles.

`compose` puts the two in front of a query as CTEs. The golden test (tests/integration/
test_staying_power_golden.py) swaps runs.sql for a hand-built table.

Run (repo root, stack up, `iceberg.analysis_pinned` made by analysis/pinned.py):
    uv run python -m analysis.staying_power
Each query's output goes to docs/analysis/staying-power/results/<query>.txt. A per-run export for
the independent check and the scatter goes to data/staying-power/runs.tsv (git-ignored).
"""

from __future__ import annotations

import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from analysis.pinned import PINNED

ROOT = Path(__file__).resolve().parent.parent
QUERY_DIR = ROOT / "docs" / "analysis" / "staying-power" / "queries"
OUT_DIR = ROOT / "docs" / "analysis" / "staying-power" / "results"
EXPORT = ROOT / "data" / "staying-power" / "runs.tsv"
PREDICTIONS = "docs/analysis/staying-power-predictions.md"

QUERIES = [
    "q01_population",
    "q02_merged_runs",
    "q03_q1_spearman",
    "q04_q1_kendall",
    "q05_q1_bins",
    "q06_metric_pairs",
    "q07_half_life_status",
    "q08_sensitivity_censored",
    "q09_half_life_subset",
    "q10_weeks_by_list",
    "q11_half_life_top",
    "q12_conclusion_shares",
    "q13_sensitivity_period_spearman",
    "q14_sensitivity_period_bins",
]

# Independent checks, run as written (not composed with runs.sql); compared by staying_power_check.
INDEPENDENT = [
    "x01_independent_base",
    "x02_merged_names",
    "x05_window",
    "x06_load_diff",
    "x07_reunion_rows",
]

INCLUDED = "select * from runs where not censored and not merged_work"

# The columns of runs.sql, in order. The golden table must have the same ones.
RUNS_COLUMNS = [
    "list",
    "title_key",
    "season_key",
    "show_title",
    "language_group",
    "content_type",
    "week_one_hours",
    "peak_hours",
    "total_hours",
    "weeks_charted",
    "half_life_weeks",
    "half_life_status",
    "country_reach",
    "week_one_views",
    "first_week_charted",
    "censored",
    "merged_work",
]

# Merged-work titles excluded from the analysis. Empty since 2026-12-31: the fact tables split a key
# into works where Netflix's running count restarts, so no run holds two works.
MERGED_WORK_TITLES: list[str] = []


def read(name: str) -> str:
    return (QUERY_DIR / f"{name}.sql").read_text(encoding="utf-8")


def _strip_comments(sql: str) -> str:
    """Drop whole-line `--` comments and the trailing semicolon, keeping the statement."""
    lines = [ln for ln in sql.splitlines() if not ln.lstrip().startswith("--")]
    return "\n".join(lines).strip().rstrip(";")


def compose(body: str, runs_sql: str) -> str:
    """Put `runs` and `included` in front of a query, merging with its own WITH if it has one."""
    body = _strip_comments(body)
    prefix = f"with runs as (\n{_strip_comments(runs_sql)}\n),\nincluded as ({INCLUDED})"
    if body[:4].lower() == "with" and body[4:5].isspace():
        return f"{prefix},\n{body[5:]}"
    return f"{prefix}\n{body}"


def execute(cursor, sql: str) -> tuple[list[str], list[tuple]]:
    cursor.execute(sql)
    rows = [tuple(r) for r in cursor.fetchall()]
    return [d[0] for d in cursor.description], rows


def run_query(cursor, name: str, runs_sql: str) -> tuple[list[str], list[tuple]]:
    return execute(cursor, compose(read(name), runs_sql))


def _fmt(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, float):
        return repr(v)
    return str(v)


def write_tsv(path: Path, header: list[str], cols: list[str], rows: list[tuple]) -> None:
    lines = [f"# {h}" for h in header]
    lines.append("\t".join(cols))
    lines += ["\t".join(_fmt(v) for v in r) for r in rows]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_tsv(path: Path) -> tuple[list[str], list[list[str]]]:
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if not ln.startswith("#")]
    return lines[0].split("\t"), [ln.split("\t") for ln in lines[1:]]


def header_common(first_week, last_week, run_date: str) -> list[str]:
    """The data window and run date lines of every result header (after its `query:` line)."""
    return [
        f"data: Netflix global Top 10, weeks ending {first_week} to {last_week}",
        f"run: {run_date}",
    ]


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def connect():
    """The analysis reads only the pinned schema (analysis/pinned.py)."""
    import trino

    return trino.dbapi.connect(
        host="127.0.0.1", port=8080, user="staying-power", catalog="iceberg", schema=PINNED
    ).cursor()


def main() -> int:
    cursor = connect()
    runs_sql = read("runs")
    started = datetime.now(UTC).strftime("%Y-%m-%d")
    _, window = execute(cursor, _strip_comments(read("x05_window")))
    common = header_common(window[0][0], window[0][1], started)
    cols, _ = execute(cursor, compose("select * from runs limit 0", runs_sql))
    if cols != RUNS_COLUMNS:
        raise SystemExit(f"runs.sql columns {cols} differ from RUNS_COLUMNS")
    for name in QUERIES:
        cols, rows = run_query(cursor, name, runs_sql)
        header = [f"query: docs/analysis/staying-power/queries/{name}.sql", *common]
        write_tsv(OUT_DIR / f"{name}.txt", header, cols, rows)
        print(f"{name}: {len(rows)} rows")
    for name in INDEPENDENT:
        cols, rows = execute(cursor, _strip_comments(read(name)))
        header = [f"query: docs/analysis/staying-power/queries/{name}.sql", *common]
        write_tsv(OUT_DIR / f"{name}.txt", header, cols, rows)
        print(f"{name}: {len(rows)} rows")
    cols, rows = execute(
        cursor, compose("select * from runs order by list, title_key, season_key", runs_sql)
    )
    write_tsv(EXPORT, ["query: per-run export (git-ignored)", *common], cols, rows)
    print(f"export: {len(rows)} runs -> {EXPORT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
