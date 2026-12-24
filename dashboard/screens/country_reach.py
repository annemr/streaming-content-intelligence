"""Country reach per run, for films or TV: the 10 widest-reaching runs, then all runs."""

import streamlit as st

from dashboard import data, ui

RUN = ["Title key", "Title", "Season key", "Season"]
METRIC = "country_reach"
VALUE = "Countries"
KINDS = {"Films": "film", "TV": "tv"}
LABELS = {v: k for k, v in KINDS.items()}
st.title("Country reach")
st.markdown(
    "Countries in whose Top 10 a title or season appeared, at any rank and in any week. A run "
    "that charted only in the global list has 0."
)
kind = st.selectbox(
    "Content type", list(KINDS.values()), format_func=lambda k: LABELS[k], key="content_type"
)
label = LABELS[kind]
filters = [data.eq("title.content_type", kind)]
df = ui.query(METRIC, data.RUN_DIMS, RUN, VALUE, filters)
ui.top10_bar(df, VALUE, "integer", f"Widest country reach, {label}")
ui.table(df, VALUE, "integer")
ui.query_details(METRIC, data.RUN_DIMS, filters)
