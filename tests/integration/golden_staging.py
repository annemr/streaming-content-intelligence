"""Hand-computed expected rows for the staging models, run on the fixture seeds.

Source: golden values computed by hand from the staging rules (dbt/macros/staging.sql) and the
fixture rows only, with a hand check of every tricky row and a cross-check of all 30 rows with a
separate tool. They are copied here as given,
before any staging SQL existed. Nothing here is copied from the output of the models.

Rows are in the order given. None is NULL. Dates are ISO text. A comment names the rule
a row (or value) tests.
"""

from helpers import trino, trino_tsv

GLOBAL = "stg_netflix_top10_global"
COUNTRIES = "stg_netflix_top10_countries"
WWW = "stg_netflix_www_titles"
BASICS = "stg_imdb_title_basics"
EPISODE = "stg_imdb_title_episode"
RATINGS = "stg_imdb_title_ratings"
AKAS = "stg_imdb_title_akas"

# Output columns and types per model (R4, R5, R6, R8; spec section "Fixtures and the output").
# Every staging model also keeps _loaded_at (R8); it is checked for type only, because the golden
# rows do not list it.
COLUMNS = {
    GLOBAL: {
        "week": "date",
        "category": "varchar",
        "content_type": "varchar",
        "language_group": "varchar",
        "weekly_rank": "integer",
        "show_title": "varchar",
        "season_title": "varchar",
        "weekly_hours_viewed": "bigint",
        "runtime_hours": "double",
        "weekly_views": "bigint",
        "cumulative_weeks_in_top_10": "integer",
        "_load_id": "varchar",
    },
    COUNTRIES: {
        "country_name": "varchar",
        "country_iso2": "varchar",
        "week": "date",
        "category": "varchar",
        "content_type": "varchar",
        "weekly_rank": "integer",
        "show_title": "varchar",
        "season_title": "varchar",
        "cumulative_weeks_in_top_10": "integer",
        "_load_id": "varchar",
    },
    WWW: {
        "report_period": "varchar",
        "report_start": "date",
        "report_end": "date",
        "sheet_name": "varchar",
        "sheet_row": "integer",
        "content_type": "varchar",
        "title": "varchar",
        "title_english": "varchar",
        "title_original": "varchar",
        "is_other_row": "boolean",
        "available_globally": "boolean",
        "release_date": "date",
        "hours_viewed": "bigint",
        "runtime_minutes": "integer",
        "runtime_flagged": "boolean",
        "views": "bigint",
        "_load_id": "varchar",
    },
    BASICS: {
        "tconst": "varchar",
        "title_type": "varchar",
        "primary_title": "varchar",
        "original_title": "varchar",
        "is_adult": "boolean",
        "start_year": "integer",
        "end_year": "integer",
        "runtime_minutes": "integer",
        "genres": "varchar",
        "_load_id": "varchar",
    },
    EPISODE: {
        "tconst": "varchar",
        "parent_tconst": "varchar",
        "season_number": "integer",
        "episode_number": "integer",
        "_load_id": "varchar",
    },
    RATINGS: {
        "tconst": "varchar",
        "average_rating": "double",
        "num_votes": "bigint",
        "_load_id": "varchar",
    },
    AKAS: {
        "title_id": "varchar",
        "ordering": "integer",
        "title": "varchar",
        "region": "varchar",
        "language": "varchar",
        "types": "varchar",
        "attributes": "varchar",
        "is_original_title": "boolean",
        "_load_id": "varchar",
    },
}
LOADED_AT_TYPE = "timestamp(6) with time zone"

# Fetch order: each model's grain. The test compares sorted lists, so the rows below keep the
# order in which they were given.
ORDER_BY = {
    GLOBAL: "week, category, weekly_rank",
    COUNTRIES: "country_iso2, week, category, weekly_rank",
    WWW: "report_period, sheet_name, sheet_row",
    BASICS: "tconst",
    EPISODE: "tconst",
    RATINGS: "tconst",
    AKAS: "title_id, ordering",
}

# fmt: off
GOLDEN = {
    # G5 is absent. R1: older load L1 dropped.
    GLOBAL: [
        # R3: season_title N/A becomes NULL.
        ("2026-11-29", "Films (English)", "film", "English", 1, "Harbor Lights", None,
         12345600, 1.9, 6497700, 1, "L2"),
        ("2026-11-29", "TV (English)", "tv", "English", 1, "The Quiet Coast",
         "The Quiet Coast: Season 2", 45600000, 7.6, 6000000, 3, "L2"),
        ("2026-11-29", "TV (Non-English)", "tv", "Non-English", 2, "Nightfall Diaries",
         "Nightfall Diaries: Limited Series", 9000000, 4.5, 2000000, 1, "L2"),
        # R3: empty runtime and weekly_views become NULL.
        ("2021-07-04", "Films (Non-English)", "film", "Non-English", 3, "Old Reel", None,
         2500000, None, None, 2, "L2"),
    ],
    COUNTRIES: [
        # R2: doubled quotes inside a quoted show_title and season_title.
        ("Brazil", "BR", "2026-11-29", "TV", "tv", 1, 'Ordinary Folk: The "Lost" Tapes',
         'Ordinary Folk: The "Lost" Tapes: Season 1', 2, "L1"),
        ("Brazil", "BR", "2026-11-29", "Films", "film", 1, "Harbor Lights", None, 1, "L1"),
        # R2: a doubled quote at the start of the value.
        ("Japan", "JP", "2026-11-29", "Films", "film", 1, '"Hello" Again', None, 4, "L1"),
        ("Japan", "JP", "2026-11-29", "TV", "tv", 10, "Simple Show", "Simple Show: Season 1",
         12, "L1"),
    ],
    # Absent: V1 (report title), V2, V8, V12 (header rows), V7 (footnote).
    # V11 is absent. R1: older load W1 of the same 2025H2 report dropped.
    WWW: [
        # R6a: period from a file name with the __6_ re-download suffix.
        # R6: title split on " // "; 7:36 = 456 minutes.
        ("2025H2", "2025-07-01", "2025-12-31", "Shows", 7, "tv",
         "Quiet Coast: Season 2 // Costa Silenciosa: Temporada 2", "Quiet Coast: Season 2",
         "Costa Silenciosa: Temporada 2", False, True, "2025-08-14", 91200000, 456, False,
         12000000, "W2"),
        # R6: runtime exactly "*" gives NULL minutes, flagged.
        ("2025H2", "2025-07-01", "2025-12-31", "Shows", 8, "tv", "Paper Kites: Limited Series",
         "Paper Kites: Limited Series", None, False, False, None, 3500000, None, True, 700000,
         "W2"),
        # R6: "1:52*" gives 112 minutes, flagged.
        ("2025H2", "2025-07-01", "2025-12-31", "Shows", 9, "tv", "Tidewater: Season 1",
         "Tidewater: Season 1", None, False, True, "2025-10-02", 2900000, 112, True, 1500000,
         "W2"),
        # R6c: "Other Shows" total row kept and flagged; "*" in available_globally gives NULL.
        ("2025H2", "2025-07-01", "2025-12-31", "Shows", 10, "tv", "Other Shows", "Other Shows",
         None, True, None, None, 50000000, None, True, None, "W2"),
        ("2025H2", "2025-07-01", "2025-12-31", "Movies", 7, "film", "Harbor Lights",
         "Harbor Lights", None, False, True, "2025-11-20", 12345600, 114, False, 6497700, "W2"),
        # R6c: "Other Movies" total row kept and flagged.
        ("2025H2", "2025-07-01", "2025-12-31", "Movies", 8, "film", "Other Movies",
         "Other Movies", None, True, None, None, 30000000, None, True, None, "W2"),
        # R6a: 2023Jan-Jun gives 2023H1. R6: Engagement sheet has no content_type;
        # " // " split with a non-ASCII original title; empty runtime is not flagged.
        ("2023H1", "2023-01-01", "2023-06-30", "Engagement", 7, None,
         "The Night Owls // Los Búhos", "The Night Owls", "Los Búhos", False, True,
         "2023-03-10", 812100000, None, False, None, "W3"),
        ("2023H1", "2023-01-01", "2023-06-30", "Engagement", 8, None, "Solo Climb",
         "Solo Climb", None, False, False, None, 1000000, None, False, None, "W3"),
    ],
    # B5 is absent. R1: older IMDb run I1 dropped.
    BASICS: [
        ("tt9000001", "tvSeries", "Quiet Coast", "Quiet Coast", False, 2023, None, 55,
         "Drama,Thriller", "I2"),
        # R1: runtime 114 from run I2, not 120 from run I1.
        ("tt9000002", "movie", "Harbor Lights", "Luces del Puerto", False, 2025, None, 114,
         "Drama", "I2"),
        ("tt9000003", "tvEpisode", "Arrival", "Arrival", False, 2023, None, None, None, "I2"),
        # R4: isAdult 1 becomes true.
        ("tt9000004", "movie", "Late Show", "Late Show", True, None, None, 88, "Comedy", "I2"),
    ],
    EPISODE: [
        ("tt9000003", "tt9000001", 2, 1, "I2"),
        ("tt9000005", "tt9000001", None, None, "I2"),
    ],
    RATINGS: [
        ("tt9000001", 8.1, 15234, "I2"),
        ("tt9000002", 6.4, 980, "I2"),
    ],
    AKAS: [
        ("tt9000002", 1, "Luces del Puerto", "ES", "es", "imdbDisplay", None, False, "I2"),
        ("tt9000002", 2, "Luces del Puerto", None, None, "original", None, True, "I2"),
        # R4: ordering is an integer, so 10 sorts after 2.
        ("tt9000002", 10, "Harbor Lights", "US", None, None, None, False, "I2"),
    ],
}
# fmt: on

NULL = "<NULL>"  # marks NULL in fetched text, so an empty string is never taken for NULL


def _parse(text: str, kind: str):
    if text == NULL:
        return None
    if kind in ("integer", "bigint"):
        return int(text)
    if kind == "double":
        return float(text)
    if kind == "boolean":
        return {"true": True, "false": False}[text]
    return text  # varchar, and date as ISO text


def fetch_rows(schema: str, model: str) -> list[tuple]:
    """The model's rows from Trino, in the same shape as GOLDEN[model]."""
    cols = COLUMNS[model]
    select = ", ".join(f"coalesce(cast({c} AS varchar), '{NULL}')" for c in cols)
    rows = trino_tsv(f"SELECT {select} FROM iceberg.{schema}.{model} ORDER BY {ORDER_BY[model]}")
    return [tuple(_parse(v, k) for v, k in zip(row, cols.values(), strict=True)) for row in rows]


def fetch_types(schema: str, model: str) -> dict[str, str]:
    rows = trino(
        "SELECT column_name, data_type FROM iceberg.information_schema.columns "
        f"WHERE table_schema = '{schema}' AND table_name = '{model}' ORDER BY ordinal_position"
    )
    return dict(rows)
