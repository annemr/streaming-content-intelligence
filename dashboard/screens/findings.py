"""Findings: the saved staying-power figures, each with its takeaway, and the numbers behind them.

Reads only the saved analysis outputs (docs/analysis/staying-power/results and figures) through
dashboard.data; it never queries Trino or DataJunction. These are analysis results, not governed
metrics. The takeaways restate docs/analysis/staying-power/conclusion.md.
"""

import pandas as pd
import streamlit as st

from dashboard import data

WINDOW = "From the saved analysis, weeks ending 2021-07-04 to 2026-12-06."

st.title("Findings")
st.markdown("Does a big first charted week mean a title stays in the Top 10 longer?")

st.subheader("A big first charted week lasts longer")
st.markdown(
    "The fifth of runs with the most hours in their first charted week stayed in the Top 10 for "
    "a median of 4 to 5 weeks; the bottom fifth stayed 1 to 2. This holds in all four lists. "
    "A run's first charted week is its first week in the global Top 10, which may come long "
    "after the title's release."
)
st.image(data.findings_figure("fig2_weeks_by_quintile"))
st.caption(
    "Each dot is the median run in that fifth of first-charted-week hours; the bar spans the "
    "middle half of runs."
)

st.subheader("Launch size and staying power are different kinds of success")
st.markdown(
    "First-charted-week, peak and total hours mostly agree on which runs are biggest. Half-life "
    "ranks runs differently: its top set shares at most one run with any volume metric."
)
st.image(data.findings_figure("fig3_spearman_matrix"))
st.caption(
    "Each cell compares how two measures rank the same runs: 1 is the same order, 0 is no "
    "relation, and red means opposite."
)

st.subheader("The lists can't be compared directly")
st.markdown(
    "Each list is ranked on its own. Non-English TV averages more weeks than English TV, but the "
    "medians are the same; the difference comes from fewer one-week runs."
)
st.image(data.findings_figure("fig4_weeks_by_list"))
st.caption(
    "The tick is the median, the diamond the mean, and the bar the middle half of runs in each "
    "list."
)

with st.expander("Numbers", expanded=False):
    cols, rows = data.findings_tsv("q03_q1_spearman")
    q3 = pd.DataFrame(rows, columns=cols)
    q3["spearman_rho"] = q3["spearman_rho"].astype(float).round(3)
    st.markdown("**Spearman ρ of first-charted-week hours against each staying-power measure**")
    st.dataframe(
        q3.pivot(index="list", columns="staying", values="spearman_rho").reset_index(),
        hide_index=True,
    )

    cols, rows = data.findings_tsv("q05_q1_bins")
    q5 = pd.DataFrame(rows, columns=cols)
    q5 = q5[q5["bin"].isin(["1", "5"])]
    st.markdown("**Median weeks charted, bottom and top fifth by first-charted-week hours**")
    st.dataframe(
        q5.pivot(index="list", columns="bin", values="weeks_median")
        .rename(columns={"1": "Bottom fifth", "5": "Top fifth"})
        .reset_index(),
        hide_index=True,
    )

    cols, rows = data.findings_tsv("q10_weeks_by_list")
    q10 = pd.DataFrame(rows, columns=cols)
    q10["weeks_mean"] = q10["weeks_mean"].astype(float).round(2)
    st.markdown("**Weeks charted per list**")
    st.dataframe(q10, hide_index=True)

    cols, rows = data.findings_tsv("q12_conclusion_shares")
    q12 = pd.DataFrame(rows, columns=cols)
    for c in ("share_with_half_life", "share_one_week"):
        q12[c] = (q12[c].astype(float) * 100).round(1)
    st.markdown("**Runs with a half-life, and one-week runs (% of included runs)**")
    st.dataframe(q12, hide_index=True)

st.caption(WINDOW)
