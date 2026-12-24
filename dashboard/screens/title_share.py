"""Catalog share per title, for one half-year report: the top 10 titles, then all titles."""

import streamlit as st

from dashboard import data, ui

METRIC = "title_catalog_share"
VALUE = "Share"
st.title("Catalog share by title")
st.markdown(
    "A title's share of all hours in a half-year What We Watched report, all its seasons together."
)
period = st.selectbox("Report", ui.options(METRIC, "report_period.report_period"), key="period")
dims = ["title.title_key", "title.title", "report_period.report_period"]
filters = [data.eq("report_period.report_period", period)]
df = ui.query(METRIC, dims, ["Title key", "Title", "Report"], VALUE, filters)
ui.top10_bar(df, VALUE, "percent", f"Largest share of hours viewed, {period}")
ui.table(df, VALUE, "percent")
ui.query_details(METRIC, dims, filters)
