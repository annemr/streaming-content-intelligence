"""The result header the query run writes is the one the saved results carry.

The saved files were written by an earlier version of the writer and given this header by hand,
so a rerun must produce the same three lines (query file, data window, run date).
"""

from pathlib import Path

from analysis.staying_power import header_common

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "docs" / "analysis" / "staying-power" / "results"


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
            *header_common("2021-07-04", "2026-12-06", "2026-12-14"),
        ], name


def test_the_window_in_the_header_is_the_window_query_result():
    rows = [ln for ln in (RESULTS / "x05_window.txt").read_text().splitlines() if ln[:1] != "#"]
    first, last = rows[1].split("\t")[:2]
    assert header_common(first, last, "2026-12-14")[0] == header(RESULTS / "x05_window.txt")[1]
