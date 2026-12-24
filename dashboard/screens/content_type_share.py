"""Catalog share per content type over the half-year reports."""

import streamlit as st

from dashboard import ui

METRIC = "content_type_catalog_share"
VALUE = "Share"
st.title("Catalog share by content type")
st.markdown(
    "Share of all hours in each half-year report, by content type. A report's shares sum to "
    "100%. The 2023H1 report has no content type, so it is not shown."
)
dims = ["content_type.content_type", "report_period.report_period"]
df = ui.query(METRIC, dims, ["Content type", "Report"], VALUE, [])
ui.share_lines(df, "Report", VALUE, "Content type", "Share of hours viewed by content type")
ui.table(df, VALUE, "percent")
ui.query_details(METRIC, dims, [])
