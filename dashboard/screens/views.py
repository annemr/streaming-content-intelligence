"""Runtime-normalized views per run, for one list and one week: the week's top 10, then all rows."""

import streamlit as st

from dashboard import data, ui

RUN = ["Title key", "Title", "Season key", "Season"]
METRIC = "runtime_normalized_views"
VALUE = "Views"
st.title("Views")
st.markdown(
    "Netflix's published weekly views: hours viewed divided by runtime, one value per title, "
    "season and week. Netflix publishes views from the week ending 2023-06-18 on."
)
left, right = st.columns(2)
lst = left.selectbox("List", data.LISTS, key="list")
week = right.selectbox("Week ending", ui.options(METRIC, "week.week_end"), key="week")
dims = [*data.RUN_DIMS, "week.week_end"]
filters = [data.eq("list.category", lst), data.eq("week.week_end", str(week))]
df = ui.query(METRIC, dims, [*RUN, "Week ending"], VALUE, filters)
ui.top10_bar(df, VALUE, "millions", f"Most-viewed runs, {lst}, week ending {week}")
ui.table(df, VALUE, "millions")
ui.query_details(METRIC, dims, filters)
