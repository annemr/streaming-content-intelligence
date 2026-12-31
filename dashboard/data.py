"""Dashboard data access. No Streamlit here, so it is testable without the app.

Metric pages read only governed metrics: `governed()` asks DataJunction (the client in
`semantic/datajunction.py`) for a metric's SQL, then runs exactly that SQL on Trino. Nothing
else in the dashboard sends SQL (tests/test_dashboard.py). A query above a metric's grain is
used only to list filter options (weeks, report periods); its values are never shown.

The Findings page reads only the saved analysis outputs (`findings_tsv`, `findings_figure`), never
Trino. No IMDb value is read anywhere: the dimensions used are Netflix fields only.
"""

from __future__ import annotations

import os
from pathlib import Path

import trino

from semantic.datajunction import NS, Client

ROOT = Path(__file__).resolve().parent.parent
FINDINGS_TSV = ROOT / "docs" / "analysis" / "staying-power" / "results"
# The dashboard shows the dark copies of the figures (analysis.staying_power_figures --dashboard).
FINDINGS_FIGURES = ROOT / "docs" / "analysis" / "staying-power" / "figures" / "dashboard"

# The Trino user names the caller in Trino's query log (the spot checks use their own).
TRINO_USER = os.environ.get("DASHBOARD_TRINO_USER", "dashboard")

LISTS = ("Films (English)", "Films (Non-English)", "TV (English)", "TV (Non-English)")
# A run's identity and its Netflix labels (dim_title, dim_season).
RUN_DIMS = ["title.title_key", "title.title", "season.season_key", "season.season_title"]

_client: Client | None = None
_cursor = None


def eq(dimension: str, value: str) -> str:
    """A DataJunction filter. Dates use CAST: DataJunction 0.0.287 rejects DATE '...' literals."""
    if dimension == "week.week_end":
        return f"{NS}.{dimension} = CAST('{value}' AS DATE)"
    return f"{NS}.{dimension} = '{value}'"


def dj_sql(metric: str, dimensions: list[str], filters: list[str]) -> str:
    global _client
    if _client is None:
        _client = Client()
        _client.login()
    return _client.sql(metric, dimensions, filters)


def run_sql(sql: str) -> list[list]:
    global _cursor
    if _cursor is None:
        _cursor = trino.dbapi.connect(
            host="127.0.0.1", port=8080, user=TRINO_USER, catalog="iceberg", schema="analytics"
        ).cursor()
    _cursor.execute(sql)
    return _cursor.fetchall()


def governed(metric: str, dimensions: list[str], filters: list[str] = ()) -> list[list]:
    """Rows of (dimensions in the order asked, then the metric), from DataJunction's SQL."""
    return run_sql(dj_sql(metric, list(dimensions), list(filters)))


def options(metric: str, dimension: str) -> list:
    """Distinct values of one dimension where the metric has data, newest first. The metric
    value in these rows is above its grain and is dropped."""
    return sorted({r[0] for r in governed(metric, [dimension])}, reverse=True)


def _inside(path: Path, folder: Path) -> Path:
    path = path.resolve()
    if folder.resolve() not in path.parents:
        raise ValueError(f"{path} is not a saved analysis output")
    return path


def findings_tsv(name: str) -> tuple[list[str], list[list[str]]]:
    """A saved analysis output (`docs/analysis/staying-power/results/<name>.txt`): header lines
    start with
    '#', then a tab-separated table."""
    lines = [
        ln
        for ln in _inside(FINDINGS_TSV / f"{name}.txt", FINDINGS_TSV).read_text().splitlines()
        if ln and not ln.startswith("#")
    ]
    cols = lines[0].split("\t")
    return cols, [ln.split("\t") for ln in lines[1:]]


def findings_figure(name: str) -> str:
    return str(_inside(FINDINGS_FIGURES / f"{name}.svg", FINDINGS_FIGURES))
