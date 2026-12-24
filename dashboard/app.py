"""Dashboard: the governed metrics from DataJunction, and the staying-power findings.

make dashboard     (needs `make up PROFILES="datajunction"` and `make semantic`)
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

st.set_page_config(page_title="Streaming intelligence", layout="wide")
page = st.navigation(
    {
        "Metrics": [
            st.Page("screens/views.py", title="Views", default=True),
            st.Page("screens/weeks_charted.py", title="Weeks charted"),
            st.Page("screens/half_life.py", title="Decay half-life"),
            st.Page("screens/country_reach.py", title="Country reach"),
            st.Page("screens/title_share.py", title="Catalog share by title"),
            st.Page("screens/content_type_share.py", title="Catalog share by content type"),
        ],
        "Analysis": [st.Page("screens/findings.py", title="Findings")],
    }
)
page.run()
st.divider()
st.caption(
    "Uses Netflix's publicly published Top 10 and What We Watched data. Not affiliated with "
    "Netflix."
)
