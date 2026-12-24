"""title_match_review on the made-up fixtures, after `make check-dbt`'s build.

Expected rows worked out by hand from seeds/fixtures/title_match.csv: the 5 rows to review are the
4 not matched except "Hello" Again (reviewed_no_match, already reviewed), plus Simple Show (matched
by vote ratio, season_in_imdb false: review reason season_not_in_imdb, not its match
reason). First and last seen are the title's Top 10
weeks in netflix_top10_global.csv and netflix_top10_countries.csv, or the What We Watched report
period of the pair (2025H2: 2025-07-01 to 2025-12-31; 2023H1: 2023-01-01 to 2023-06-30)."""

import os

import pytest

from ingestion.trino_load import Trino
from matching.run import netflix_key

pytestmark = [pytest.mark.integration, pytest.mark.dbt]

SCHEMA = os.environ.get("DBT_SCHEMA", "dbt_sample")
QC = "The Quiet Coast"
QW, QO = "Quiet Coast: Season 2", "Costa Silenciosa: Temporada 2"
EXPECTED = [
    (netflix_key("top10", "Old Reel", None, "film"), "top10", "Old Reel", None, "film",
     "unmatched", "no_candidate", None, "2021-07-04", "2021-07-04"),
    (netflix_key("top10", QC, f"{QC}: Season 2", "tv"), "top10", QC, f"{QC}: Season 2", "tv",
     "ambiguous", "tie", "2", "2026-11-29", "2026-11-29"),
    (netflix_key("top10", "Simple Show", "Simple Show: Season 1", "tv"), "top10", "Simple Show",
     "Simple Show: Season 1", "tv", "matched", "season_not_in_imdb", "1", "2026-11-29",
     "2026-11-29"),
    (netflix_key("www", QW, QO, ""), "www", QW, QO, "tv", "unmatched", "fuzzy_only", "2",
     "2025-07-01", "2025-12-31"),
    (netflix_key("www", "The Night Owls", "Los Búhos", ""), "www", "The Night Owls", "Los Búhos",
     None, "unmatched", "imdb_stale", None, "2023-01-01", "2023-06-30"),
]  # fmt: skip


def test_review_rows_match_the_hand_computed_values():
    rows = Trino().q(
        "SELECT netflix_key, netflix_source, title_a, title_b, content_types, status, reason,"
        " cast(season_number AS varchar), cast(first_seen AS varchar), cast(last_seen AS varchar)"
        f" FROM iceberg.{SCHEMA}.title_match_review"
    )
    assert sorted(tuple(r) for r in rows) == sorted(EXPECTED)
