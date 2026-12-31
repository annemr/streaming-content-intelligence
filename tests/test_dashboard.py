"""Dashboard, offline: metric pages send only DataJunction's SQL; the Findings page reads only
saved analysis outputs; no IMDb field anywhere. DataJunction and Trino are replaced by fakes, so the
expected values below are set by hand, not taken from the dashboard."""

import ast
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
import trino
from streamlit.testing.v1 import AppTest

from dashboard import data, ui

ROOT = Path(__file__).resolve().parent.parent
APP = str(ROOT / "dashboard" / "app.py")
METRIC_PAGES = {
    "screens/views.py": "runtime_normalized_views",
    "screens/weeks_charted.py": "weeks_charted",
    "screens/half_life.py": "decay_half_life_weeks",
    "screens/country_reach.py": "country_reach",
    "screens/title_share.py": "title_catalog_share",
    "screens/content_type_share.py": "content_type_catalog_share",
}


class Fake:
    """DataJunction returns a tagged SQL string; Trino returns hand-set rows for it."""

    def __init__(self):
        self.issued: list[str] = []
        self.executed: list[str] = []

    def dj_sql(self, metric, dimensions, filters):
        sql = f"DJ|{metric}|{','.join(dimensions)}|{';'.join(filters)}"
        self.issued.append(sql)
        return sql

    def run_sql(self, sql):
        self.executed.append(sql)
        _, metric, dims, _ = sql.split("|")
        dims = dims.split(",")
        if dims == ["week.week_end"]:
            return [["2026-11-29", 1], ["2026-12-06", 2]]
        if dims == ["report_period.report_period"]:
            return [["2025H1", 1.0], ["2025H2", 1.0]]
        # Two rows per query: values 3 and 5, so the page must sort 5 first.
        return [[f"{d}-a" for d in dims] + [3], [f"{d}-b" for d in dims] + [5]]


@pytest.fixture
def fake(monkeypatch):
    f = Fake()
    monkeypatch.setattr(data, "dj_sql", f.dj_sql)
    monkeypatch.setattr(data, "run_sql", f.run_sql)

    def no_direct_connection(*a, **k):
        raise AssertionError("the dashboard opened a Trino connection of its own")

    monkeypatch.setattr(trino.dbapi, "connect", no_direct_connection)
    monkeypatch.setattr(trino.dbapi, "Connection", no_direct_connection)
    monkeypatch.setattr(data, "_cursor", None)
    st.cache_data.clear()
    return f


def open_page(page: str, fake: Fake) -> AppTest:
    """Run the app (its default page first), then only the page under test is recorded."""
    at = AppTest.from_file(APP, default_timeout=30).run()
    fake.issued.clear()
    fake.executed.clear()
    st.cache_data.clear()
    at.switch_page(page).run()
    assert not at.exception, [e.value for e in at.exception]
    return at


@pytest.mark.parametrize("page", sorted(METRIC_PAGES))
def test_metric_page_sends_only_datajunction_sql(fake, page):
    at = open_page(page, fake)
    metric = METRIC_PAGES[page]
    assert fake.executed, "the page ran no query"
    assert all(sql in fake.issued for sql in fake.executed)
    assert any(sql.split("|")[1] == metric for sql in fake.executed)
    df = at.dataframe[0].value
    assert len(df) == 2
    # Highest value first: the "-b" row has 5, the "-a" row 3.
    assert list(df.iloc[:, -1]) == [5, 3]
    assert at.caption[0].value == "2 rows"
    # The chart comes before the table, and the query details sit in a collapsed expander.
    kinds = [type(e).__name__ + ":" + getattr(e, "type", "") for e in at.main]
    chart_at = next(i for i, k in enumerate(kinds) if k.endswith("vega_lite_chart"))
    table_at = next(i for i, k in enumerate(kinds) if k.endswith("dataframe"))
    assert chart_at < table_at, kinds
    details = [e for e in at.expander if e.label == "Query details"]
    assert details and not details[0].proto.expanded
    assert any(c.value in fake.issued for c in details[0].code)


def test_filters_reach_datajunction(fake):
    open_page("screens/views.py", fake)
    table = [s for s in fake.executed if "list.category" in s.split("|")[3]]
    assert table, fake.executed
    # Defaults: the first list, and the newest week from the options query.
    assert table[-1].split("|")[3] == (
        "streaming.list.category = 'Films (English)';"
        "streaming.week.week_end = CAST('2026-12-06' AS DATE)"
    )


def test_findings_page_reads_only_saved_analysis_outputs(fake, monkeypatch):
    read = []
    inside = data._inside

    def record(path, folder):
        read.append(folder)
        return inside(path, folder)

    monkeypatch.setattr(data, "_inside", record)
    at = open_page("screens/findings.py", fake)
    assert fake.executed == [] and fake.issued == []
    assert read and set(read) <= {data.FINDINGS_TSV, data.FINDINGS_FIGURES}
    # No banner and no run metadata: the page leads with the saved figures.
    assert not at.warning
    assert not [c for c in at.caption if "run at" in c.value or "repo HEAD" in c.value]
    kinds = [type(e).__name__ for e in at.main]
    first_image = kinds.index("Image")
    first_table = kinds.index("Dataframe")
    assert first_image < first_table, kinds
    # Three figures, each under its takeaway heading.
    assert kinds.count("Image") == 3
    assert [h.value for h in at.subheader] == [
        "A big first charted week lasts longer",
        "Launch size and staying power are different kinds of success",
        "The lists can't be compared directly",
    ]
    # The tables sit in a collapsed "Numbers" expander.
    numbers = [e for e in at.expander if e.label == "Numbers"]
    assert numbers and not numbers[0].proto.expanded
    assert len(numbers[0].dataframe) == 4
    # The Spearman table carries the saved q03 value for Films (English), weeks charted:
    # 0.5592 in docs/analysis/staying-power/results/q03_q1_spearman.txt since the works split
    # (2026-12-31; was 0.561), to 3 decimals.
    q3 = numbers[0].dataframe[0].value
    assert q3.loc[q3["list"] == "Films (English)", "weeks_charted"].item() == 0.559
    # Each figure has a plain caption: no file path or "Source:" line.
    assert all("Source" not in c.value and "/" not in c.value[:60] for c in at.caption[:3])
    assert len([c for c in at.caption if c.value.startswith(("Each ", "The tick"))]) == 3
    # The window caption is there, and the analysis window ends 2026-12-06.
    assert any(
        c.value == "From the saved analysis, weeks ending 2021-07-04 to 2026-12-06."
        for c in at.caption
    )


def test_saved_output_guard_rejects_other_files():
    with pytest.raises(ValueError):
        data._inside(data.FINDINGS_TSV / ".." / ".." / ".." / ".env", data.FINDINGS_TSV)


def test_dates_use_cast_in_datajunction_filters():
    assert data.eq("week.week_end", "2026-11-29") == (
        "streaming.week.week_end = CAST('2026-11-29' AS DATE)"
    )
    assert data.eq("list.category", "TV (English)") == "streaming.list.category = 'TV (English)'"


NETFLIX_DIMENSIONS = {
    "title.title_key",
    "title.title",
    "season.season_key",
    "season.season_title",
    "week.week_end",
    "report_period.report_period",
    "content_type.content_type",
}

NETFLIX_FILTERS = {
    "list.category",
    "title.title_key",
    "season.season_key",
    "week.week_end",
    "title.content_type",
    "report_period.report_period",
}


@pytest.mark.parametrize("page", sorted(METRIC_PAGES))
def test_pages_ask_only_for_netflix_dimensions(fake, page):
    open_page(page, fake)
    asked = {d for sql in fake.issued for d in sql.split("|")[2].split(",")}
    assert asked <= NETFLIX_DIMENSIONS, asked - NETFLIX_DIMENSIONS
    # Filters too: each names a Netflix field.
    filtered = {
        f.split(" = ")[0].removeprefix("streaming.")
        for sql in fake.issued
        for f in sql.split("|")[3].split(";")
        if f
    }
    assert filtered <= NETFLIX_FILTERS, filtered - NETFLIX_FILTERS


def test_no_imdb_name_in_dashboard_code():
    """Identifiers and string literals (docstrings aside) never name an IMDb table or field."""
    for f in (ROOT / "dashboard").rglob("*.py"):
        tree = ast.parse(f.read_text())
        docstrings = {
            id(n.body[0].value)
            for n in ast.walk(tree)
            if isinstance(n, ast.Module | ast.FunctionDef | ast.ClassDef)
            and n.body
            and isinstance(n.body[0], ast.Expr)
            and isinstance(n.body[0].value, ast.Constant)
        }
        for n in ast.walk(tree):
            text = (
                n.value
                if isinstance(n, ast.Constant) and isinstance(n.value, str)
                else getattr(n, "id", None) or getattr(n, "attr", None)
            )
            if text and id(n) not in docstrings:
                assert "imdb" not in text.lower(), (f, text)


def test_numbers_are_formatted_for_reading():
    millions, _ = ui.FORMATS["millions"]
    percent, _ = ui.FORMATS["percent"]
    integer, _ = ui.FORMATS["integer"]
    assert millions(15_100_000) == "15.1M"
    assert percent(0.423) == "42.3%"
    assert percent(0.0004) == "0.04%"
    assert integer(1234) == "1,234"
    assert millions(float("nan")) == ""


def test_films_show_no_season():
    df = ui.frame(
        [["k1", "A film", "s1", None, 3], ["k2", "A show", "s2", "A show: Season 2", 5]],
        ["Title key", "Title", "Season key", "Season", "Weeks"],
        "Weeks",
    )
    assert list(df["Season"]) == ["A show: Season 2", ""]
    assert list(ui.run_label(df)) == ["A show: Season 2", "A film"]


def test_half_life_page_draws_one_runs_weekly_hours(fake):
    at = open_page("screens/half_life.py", fake)
    hours = [s for s in fake.executed if s.split("|")[1] == "weekly_hours_viewed"]
    assert len(hours) == 1
    filters = hours[0].split("|")[3].split(";")
    # The run picked by default is the one with the longest half-life: the "-b" row (5).
    assert "streaming.title.title_key = 'title.title_key-b'" in filters
    assert "streaming.season.season_key = 'season.season_key-b'" in filters
    assert "streaming.list.category = 'Films (English)'" in filters
    charts = [e for e in at.main if getattr(e, "type", "") == "vega_lite_chart"]
    assert len(charts) == 2


def test_app_hides_the_toolbar():
    import tomllib

    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())
    assert config["client"]["toolbarMode"] == "minimal"


def test_page_names_carry_no_task_id():
    import re

    text = (ROOT / "dashboard" / "app.py").read_text()
    titles = re.findall(r'title="([^"]+)"', text)
    assert titles and not [t for t in titles if re.search(r"\b[SWM]\d?-\d", t)], titles


def test_ties_are_ordered_by_name_not_by_hidden_key():
    df = ui.frame(
        [["k9", "Alpha", 94], ["k1", "Zulu", 94], ["k5", "Mike", 90]],
        ["Title key", "Title", "Countries"],
        "Countries",
    )
    assert list(df["Title"]) == ["Alpha", "Zulu", "Mike"]


def test_chart_labels_never_merge_two_runs():
    labels = ui.unique_labels(pd.Series(["Dhamaka", "Dhamaka", "Noise"]))
    assert list(labels) == ["Dhamaka", "Dhamaka (2)", "Noise"]


def test_findings_figures_are_the_dark_copies_without_a_box_or_source_line():
    for name in ("fig2_weeks_by_quintile", "fig3_spearman_matrix", "fig4_weeks_by_list"):
        svg = Path(data.findings_figure(name)).read_text()
        assert "/dashboard/" in data.findings_figure(name).replace("\\", "/")
        assert "<rect width=" not in svg  # no full-size background box
        assert "Source:" not in svg


def test_dashboard_uses_the_dark_theme():
    import tomllib

    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())
    assert config["theme"]["base"] == "dark"
