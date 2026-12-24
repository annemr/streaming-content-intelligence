"""Weeks charted per run, for one list: the 10 longest runs, then all runs."""

import streamlit as st

from dashboard import data, ui

RUN = ["Title key", "Title", "Season key", "Season"]
METRIC = "weeks_charted"
VALUE = "Weeks charted"
st.title("Weeks charted")
st.markdown(
    "Weeks a title or season spent in its global Top 10 list, gaps included. Each list is "
    "ranked on its own, so compare runs within a list."
)
lst = st.selectbox("List", data.LISTS, key="list")
filters = [data.eq("list.category", lst)]
df = ui.query(METRIC, data.RUN_DIMS, RUN, VALUE, filters)
ui.top10_bar(df, VALUE, "integer", f"Longest runs in the Top 10, {lst}")
ui.table(df, VALUE, "integer")
ui.query_details(METRIC, data.RUN_DIMS, filters)
