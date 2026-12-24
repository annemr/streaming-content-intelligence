"""Decay half-life per run, for one list: the distribution, one run's weekly hours, all runs."""

import pandas as pd
import streamlit as st

from dashboard import data, ui

RUN = ["Title key", "Title", "Season key", "Season"]
METRIC = "decay_half_life_weeks"
HOURS = "weekly_hours_viewed"
VALUE = "Half-life (weeks)"
st.title("Decay half-life")
st.markdown(
    "Weeks from a run's peak until its weekly hours fall to half the peak. It is empty for runs "
    "cut off by the start or end of the data, runs of one week, and runs that left the list "
    "before the half point could be known."
)
lst = st.selectbox("List", data.LISTS, key="list")
filters = [data.eq("list.category", lst)]
df = ui.query(METRIC, data.RUN_DIMS, RUN, VALUE, filters)
ui.histogram(df, VALUE, f"Half-life of runs, {lst}")

st.subheader("Weekly hours for one run")
runs = df.dropna(subset=[VALUE]).assign(Run=lambda d: ui.run_label(d)).reset_index(drop=True)
if runs.empty:
    st.info("No run in this list has a half-life.")
else:
    pick = st.selectbox(
        "Run (longest half-life first)",
        runs.index,
        format_func=lambda i: f"{runs.at[i, 'Run']} ({runs.at[i, VALUE]:.1f} weeks)",
        key="run",
    )
    run = runs.loc[pick]
    hour_dims = ["week.week_end"]
    hour_filters = [
        *filters,
        data.eq("title.title_key", run["Title key"]),
        data.eq("season.season_key", run["Season key"]),
    ]
    hours = ui.frame(
        ui.governed(HOURS, tuple(hour_dims), tuple(hour_filters)),
        ["Week ending", "Hours viewed"],
        "Hours viewed",
    ).sort_values("Week ending")
    hours["Week ending"] = pd.to_datetime(hours["Week ending"])
    ui.weekly_line(
        hours, "Week ending", "Hours viewed", "millions", f"{run['Run']}: hours per week"
    )
    ui.query_details(HOURS, hour_dims, hour_filters)

st.subheader("All runs")
ui.table(df, VALUE, "decimal")
ui.query_details(METRIC, data.RUN_DIMS, filters)
