"""The result header the query run writes is the one the saved results carry.

The writer's three lines (query file, data window, run date) must be what every saved query
result carries.
"""

from pathlib import Path

from analysis.staying_power import header_common

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "docs" / "analysis" / "staying-power" / "results"
# The run date (UTC) of the saved results: the rerun on the pinned schema after the works split,
# on the window of the first run.
RUN_DATE = "2026-12-31"


def header(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [ln[2:] for ln in lines if ln.startswith("# ")][:3]


def test_every_query_result_has_the_writers_header():
    names = sorted(p.stem for p in (ROOT / "docs/analysis/staying-power/queries").glob("[qx]*.sql"))
    assert "q01_population" in names and "x05_window" in names
    for name in names:
        got = header(RESULTS / f"{name}.txt")
        assert got == [
            f"query: docs/analysis/staying-power/queries/{name}.sql",
            *header_common("2021-07-04", "2026-12-06", RUN_DATE),
        ], name


def test_the_window_in_the_header_is_the_window_query_result():
    rows = [ln for ln in (RESULTS / "x05_window.txt").read_text().splitlines() if ln[:1] != "#"]
    first, last = rows[1].split("\t")[:2]
    assert header_common(first, last, RUN_DATE)[0] == header(RESULTS / "x05_window.txt")[1]
