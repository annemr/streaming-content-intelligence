"""Hand-computed expected rows for the sample model (dbt and Dagster tests share them).

The rows were computed by hand from the 8 seed rows in `dbt/seeds/sample_title_weeks.csv`. The
columns title_id, title (after trimming), week_start and hours_viewed come from those rows.
Nothing here is copied from the output of the model.
"""

from helpers import trino

MODEL = "stg_sample_title_weeks"
SEED = "sample_title_weeks"

# (title_week_key, title_id, title, week_start, hours_viewed, runtime_hours, views); None = NULL.
GOLDEN = [
    ("1|2026-01-05", 1, "Alpha Series", "2026-01-05", 1000000, 8.0, 125000.0),
    ("1|2026-01-12", 1, "Alpha Series", "2026-01-12", 600000, 8.0, 75000.0),
    ("2|2026-01-05", 2, "Beta Film", "2026-01-05", 900000, 2.0, 450000.0),
    ("2|2026-01-12", 2, "Beta Film", "2026-01-12", 300000, 2.0, 150000.0),
    ("3|2026-01-05", 3, "Gamma Special", "2026-01-05", 50000, None, None),
    ("4|2026-01-12", 4, "Delta Show", "2026-01-12", 100000, 1.5, 66666.7),
    ("5|2026-01-05", 5, "Epsilon Doc", "2026-01-05", 20000, 0.5, 40000.0),
    ("6|2026-01-05", 6, "Zeta Movie", "2026-01-05", 0, 1.0, 0.0),
]

# Column types: integer, date, bigint as specified; runtime_hours and views are double (their
# rules name no type).
EXPECTED_TYPES = {
    "title_week_key": "varchar",
    "title_id": "integer",
    "title": "varchar",
    "week_start": "date",
    "hours_viewed": "bigint",
    "runtime_hours": "double",
    "views": "double",
}


def _float_or_none(text: str) -> float | None:
    return None if text == "" else float(text)  # Trino CLI prints NULL as an empty field


def fetch_rows(schema: str) -> list[tuple]:
    """The model's rows from Trino, in the same shape as GOLDEN."""
    rows = trino(
        "SELECT title_week_key, cast(title_id AS varchar), title, cast(week_start AS varchar), "
        "cast(hours_viewed AS varchar), cast(runtime_hours AS varchar), cast(views AS varchar) "
        f"FROM iceberg.{schema}.{MODEL} ORDER BY title_week_key"
    )
    return [
        (key, int(tid), title, week, int(hours), _float_or_none(rt), _float_or_none(views))
        for key, tid, title, week, hours, rt, views in rows
    ]


def drop_schema(schema: str) -> None:
    listing = (
        f"SELECT table_name FROM iceberg.information_schema.tables WHERE table_schema = '{schema}'"
    )
    for (name,) in trino(listing):
        trino(f'DROP TABLE iceberg.{schema}."{name}"')
    trino(f"DROP SCHEMA IF EXISTS iceberg.{schema}")
