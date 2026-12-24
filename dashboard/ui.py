"""Shared page pieces: cached governed queries, the charts, the formatted table and the query
details.

Charts use Altair 6.3.0 through st.altair_chart. The bar charts and the content-type lines are
drawn from the same DataFrame the table below them shows. The weekly-hours line on the half-life
page comes from its own governed query and has no table. The table keeps the raw values (the
spot checks compare them); only the display is formatted, through a pandas Styler.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import altair as alt
import pandas as pd
import streamlit as st

from dashboard import data

BAR = "#4C78A8"  # one hue: every chart but the content-type lines shows one measure


@st.cache_data(ttl=600, show_spinner=False)
def governed(metric: str, dimensions: tuple[str, ...], filters: tuple[str, ...]) -> list[list]:
    return data.governed(metric, list(dimensions), list(filters))


@st.cache_data(ttl=600, show_spinner=False)
def options(metric: str, dimension: str) -> list:
    return data.options(metric, dimension)


@st.cache_data(ttl=600, show_spinner=False)
def dj_sql(metric: str, dimensions: tuple[str, ...], filters: tuple[str, ...]) -> str:
    return data.dj_sql(metric, list(dimensions), list(filters))


def _missing(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v))


def _millions(v) -> str:
    return "" if _missing(v) else f"{v / 1e6:.1f}M"


def _percent(v) -> str:
    if _missing(v):
        return ""
    return f"{v:.1%}" if abs(v) >= 0.001 else f"{v:.2%}"


def _integer(v) -> str:
    return "" if _missing(v) else f"{v:,.0f}"


def _decimal(v) -> str:
    return "" if _missing(v) else f"{v:,.1f}"


# Display formats: (formatter for the table and the chart tooltips, Vega label expression for
# chart axes). Tooltips show the formatter's text, so a value reads the same in both places.
FORMATS: dict[str, tuple[Callable, str]] = {
    "millions": (_millions, "format(datum.value / 1e6, ',.1~f') + 'M'"),
    "percent": (_percent, "format(datum.value, '.1%')"),
    "integer": (_integer, "format(datum.value, ',.0f')"),
    "decimal": (_decimal, "format(datum.value, ',.1f')"),
}
SHOWN = "Shown"  # the formatted value column the tooltips read


def frame(rows: list[list], columns: list[str], value: str) -> pd.DataFrame:
    """Rows sorted by the metric value, highest first (nulls last), then by the readable columns
    (title, season, ...), then by the hidden keys, so ties are ordered by name. A missing season
    title (films have no season) is shown as an empty cell, not "None"."""
    df = pd.DataFrame(rows, columns=columns)
    others = [c for c in columns if c != value]
    keys = [value, *[c for c in others if not c.endswith(" key")]]
    keys += [c for c in others if c.endswith(" key")]
    df = df.sort_values(keys, ascending=[False] + [True] * (len(keys) - 1), na_position="last")
    if "Season" in df.columns:
        df["Season"] = df["Season"].fillna("")
    return df


def run_label(df: pd.DataFrame) -> pd.Series:
    """The name a reader knows a run by: the season title for a series season (Netflix's season
    title already includes the show), else the title."""
    if "Season" not in df.columns:
        return df["Title"]
    return df["Season"].where(df["Season"] != "", df["Title"])


def unique_labels(labels: pd.Series) -> pd.Series:
    """Chart labels made unique, so two runs with the same name never merge into one bar: the
    second and later get " (2)", " (3)"."""
    seen: dict[str, int] = {}
    out = []
    for label in labels:
        seen[label] = seen.get(label, 0) + 1
        out.append(label if seen[label] == 1 else f"{label} ({seen[label]})")
    return pd.Series(out, index=labels.index)


def query(
    metric: str, dimensions: list[str], labels: list[str], value: str, filters: list[str]
) -> pd.DataFrame:
    return frame(governed(metric, tuple(dimensions), tuple(filters)), [*labels, value], value)


def table(df: pd.DataFrame, value: str, fmt: str) -> None:
    """The table under the chart. Key columns are hidden but kept: the spot checks match on them."""
    hidden = {c: None for c in df.columns if c.endswith(" key")}
    if "Season" in df.columns and (df["Season"] == "").all():
        hidden["Season"] = None  # a films list: no run has a season
    st.dataframe(df.style.format({value: FORMATS[fmt][0]}), hide_index=True, column_config=hidden)
    with_value = int(df[value].notna().sum())
    note = f"{len(df):,} rows" + (f", {with_value:,} with a value" if with_value < len(df) else "")
    st.caption(note)


def query_details(metric: str, dimensions: list[str], filters: list[str]) -> None:
    """What the page asked DataJunction for, and the SQL it got back; collapsed by default."""
    with st.expander("Query details", expanded=False):
        st.markdown(
            f"Governed metric `{metric}` from DataJunction. Dimensions: "
            f"{', '.join(f'`{d}`' for d in dimensions)}. "
            f"Filters: {'; '.join(f'`{f}`' for f in filters) or 'none'}."
        )
        st.code(dj_sql(metric, tuple(dimensions), tuple(filters)), language="sql")


def _show(chart: alt.Chart) -> None:
    # Axis and grid colours come from Streamlit's theme, so the charts read in light and dark.
    st.altair_chart(chart.configure_view(strokeWidth=0), width="stretch")


def top10_bar(df: pd.DataFrame, value: str, fmt: str, title: str) -> None:
    """Horizontal bars for the 10 highest values, in the table's order. When the 10th value ties
    with the 11th, a caption says how many share it and that the chart shows them by name."""
    ranked = df.dropna(subset=[value])
    top = ranked.head(10).assign(Run=lambda d: unique_labels(run_label(d)))
    if top.empty:
        st.info("No values for this selection.")
        return
    show, label = FORMATS[fmt]
    top[SHOWN] = top[value].map(show)
    chart = (
        alt.Chart(top, title=title)
        .mark_bar(color=BAR, cornerRadiusEnd=4, height=22)
        .encode(
            x=alt.X(f"{value}:Q", title=value, axis=alt.Axis(labelExpr=label)),
            y=alt.Y("Run:N", sort=None, title=None, axis=alt.Axis(labelLimit=320)),
            tooltip=[alt.Tooltip("Run:N", title="Run"), alt.Tooltip(f"{SHOWN}:N", title=value)],
        )
        .properties(height=32 * len(top) + 30)
    )
    _show(chart)
    if len(ranked) > 10 and ranked[value].iloc[9] == ranked[value].iloc[10]:
        tied = int((ranked[value] == ranked[value].iloc[9]).sum())
        st.caption(
            f"{tied:,} runs share the value {show(ranked[value].iloc[9])}; the chart shows the "
            "first of them by name."
        )


def histogram(df: pd.DataFrame, value: str, title: str) -> None:
    """Runs per one-week bin of the value ([0, 1), [1, 2), ...); half-lives are interpolated, so
    they are not whole weeks."""
    vals = df.dropna(subset=[value])[[value]]
    if vals.empty:
        st.info("No values for this selection.")
        return
    binned = alt.Bin(step=1)
    chart = (
        alt.Chart(vals, title=title)
        .mark_bar(color=BAR, cornerRadiusEnd=4, binSpacing=2)
        .encode(
            x=alt.X(f"{value}:Q", bin=binned, title=value),
            y=alt.Y("count():Q", title="Runs"),
            tooltip=[
                alt.Tooltip(f"{value}:Q", bin=binned, title=value),
                alt.Tooltip("count():Q", title="Runs", format=","),
            ],
        )
        .properties(height=280)
    )
    _show(chart)


def weekly_line(df: pd.DataFrame, x: str, y: str, fmt: str, title: str) -> None:
    """One run's value per week, in week order: a 2 px line with a marker on each week."""
    show, label = FORMATS[fmt]
    df = df.assign(**{SHOWN: df[y].map(show)})
    chart = (
        alt.Chart(df, title=title)
        .mark_line(color=BAR, strokeWidth=2, point=alt.OverlayMarkDef(color=BAR, size=64))
        .encode(
            x=alt.X(f"{x}:T", title=x, axis=alt.Axis(format="%b %Y", labelAngle=0)),
            y=alt.Y(f"{y}:Q", title=y, axis=alt.Axis(labelExpr=label)),
            tooltip=[
                alt.Tooltip(f"{x}:T", format="%Y-%m-%d"),
                alt.Tooltip(f"{SHOWN}:N", title=y),
            ],
        )
        .properties(height=320)
    )
    _show(chart)


def share_lines(df: pd.DataFrame, x: str, y: str, series: str, title: str) -> None:
    """Share per report, one line per content type, named in the legend."""
    show, label = FORMATS["percent"]
    df = df.assign(**{SHOWN: df[y].map(show)})
    chart = (
        alt.Chart(df, title=title)
        .mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=64))
        .encode(
            x=alt.X(f"{x}:O", title=x, sort="ascending", axis=alt.Axis(labelAngle=0)),
            y=alt.Y(f"{y}:Q", title=y, axis=alt.Axis(labelExpr=label)),
            color=alt.Color(f"{series}:N", title=series, scale=alt.Scale(scheme="tableau10")),
            tooltip=[
                alt.Tooltip(f"{series}:N"),
                alt.Tooltip(f"{x}:O"),
                alt.Tooltip(f"{SHOWN}:N", title=y),
            ],
        )
        .properties(height=320)
    )
    _show(chart)
