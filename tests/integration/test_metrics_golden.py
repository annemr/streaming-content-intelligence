"""Golden test: every metric model on the hand-checked golden inputs.

For each case in golden_metrics.CASES, the given rows go into a scratch schema, the case's dbt
models run over exactly those rows (var metric_inputs, macro metric_input), and their output is
compared with the hand-derived expected rows. Doubles are compared to 6 decimals, as the golden
file states. Needs the stack up; run by `make check-dbt` (`pytest -m dbt`).
"""

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
import trino as trino_client
from golden_metrics import CASES
from golden_sample import drop_schema

pytestmark = [pytest.mark.integration, pytest.mark.dbt]

ROOT = Path(__file__).resolve().parent.parent.parent

# Input tables: the columns the metric models read, with the fact tables' types.
INPUT_COLUMNS = {
    "fct_title_week_global": {
        "week_end": "date",
        "category": "varchar",
        "weekly_rank": "integer",
        "title_key": "varchar",
        "season_key": "varchar",
        "content_type": "varchar",
        "weekly_hours_viewed": "bigint",
        "runtime_hours": "double",
        "weekly_views": "bigint",
        "cumulative_weeks_in_top_10": "integer",
    },
    "fct_title_week_country_rank": {
        "country_iso2": "varchar",
        "week_end": "date",
        "weekly_rank": "integer",
        "title_key": "varchar",
        "season_key": "varchar",
    },
    "dim_country": {"country_iso2": "varchar"},
    # The works case: the fact tables' own inputs.
    "stg_netflix_top10_global": {
        "week": "date",
        "category": "varchar",
        "weekly_rank": "integer",
        "show_title": "varchar",
        "content_type": "varchar",
        "language_group": "varchar",
        "season_title": "varchar",
        "weekly_hours_viewed": "bigint",
        "runtime_hours": "double",
        "weekly_views": "bigint",
        "cumulative_weeks_in_top_10": "integer",
    },
    "stg_netflix_top10_countries": {
        "country_iso2": "varchar",
        "week": "date",
        "category": "varchar",
        "weekly_rank": "integer",
        "show_title": "varchar",
        "content_type": "varchar",
        "season_title": "varchar",
        "cumulative_weeks_in_top_10": "integer",
    },
    "int_top10_title_keys": {
        "show_title": "varchar",
        "content_type": "varchar",
        "title_key": "varchar",
        "is_resolved_key": "boolean",
    },
    "fct_title_halfyear": {
        "report_period": "varchar",
        "title_key": "varchar",
        "content_type": "varchar",
        "hours_viewed": "bigint",
        "available_globally": "boolean",
    },
}

MODELS = {
    "works": ["fct_title_week_global", "fct_title_week_country_rank"],
    "runtime_normalized_views": ["mtr_title_week_views"],
    "weeks_charted": [
        "mtr_run_weeks_charted",
        "mtr_title_week_running_weeks",
        "rpt_cumulative_weeks_differences",
    ],
    "decay_half_life": ["mtr_run_half_life"],
    "decay_half_life_views": ["mtr_run_half_life"],
    "country_reach": ["mtr_run_country_reach"],
    "catalog_share": ["mtr_title_share_halfyear", "mtr_content_type_share_halfyear"],
    "weekly_hours": ["mtr_title_week_hours"],
}

# (model, output columns in the golden tuple order, golden key)
CHECKS = {
    "works": [
        (
            "fct_title_week_global",
            "show_title, cast(week_end as varchar), work_number, season_key",
            "expect_global",
        ),
        (
            "fct_title_week_country_rank",
            "country_iso2, show_title, cast(week_end as varchar), work_number, season_key",
            "expect_country",
        ),
    ],
    "runtime_normalized_views": [
        (
            "mtr_title_week_views",
            "cast(week_end as varchar), category, title_key, season_key,"
            " runtime_normalized_views, views_rank, runtime_missing",
            "expect",
        ),
    ],
    "weeks_charted": [
        (
            "mtr_run_weeks_charted",
            "title_key, season_key, weeks_charted, charting_in_first_week, charting_in_last_week",
            "expect",
        ),
        (
            "mtr_title_week_running_weeks",
            "cast(week_end as varchar), title_key, season_key, cumulative_weeks_recomputed",
            "expect_running",
        ),
        (
            "rpt_cumulative_weeks_differences",
            "cast(week_end as varchar), title_key, season_key, netflix, recomputed",
            "expect_differences",
        ),
    ],
    "decay_half_life": [
        ("mtr_run_half_life", "title_key, season_key, half_life_weeks, half_life_status", "expect"),
    ],
    "decay_half_life_views": [
        ("mtr_run_half_life", "title_key, season_key, half_life_weeks, half_life_status", "expect"),
    ],
    "country_reach": [
        (
            "mtr_run_country_reach",
            "title_key, season_key, country_reach, countries_listed",
            "expect",
        ),
    ],
    "catalog_share": [
        (
            "mtr_title_share_halfyear",
            "report_period, title_key, title_share, title_share_rank",
            "expect_title",
        ),
        (
            "mtr_content_type_share_halfyear",
            "report_period, content_type, content_type_share",
            "expect_content_type",
        ),
    ],
    "weekly_hours": [
        (
            "mtr_title_week_hours",
            "cast(week_end as varchar), category, title_key, season_key, weekly_hours_viewed",
            "expect",
        ),
    ],
}


def _cursor():
    conn = trino_client.dbapi.connect(host="127.0.0.1", port=8080, user="golden", catalog="iceberg")
    return conn.cursor()


def _sql_value(value, sql_type: str) -> str:
    if value is None:
        return f"cast(null as {sql_type})"
    if sql_type in ("varchar", "date"):
        return f"cast('{value}' as {sql_type})"
    if sql_type == "boolean":
        return "true" if value else "false"
    return f"cast({value} as {sql_type})"


def _load_inputs(cur, schema: str, given: dict) -> None:
    cur.execute(f"CREATE SCHEMA iceberg.{schema}")
    cur.fetchall()
    for table, rows in given.items():
        cols = INPUT_COLUMNS[table]
        values = ", ".join(
            "(" + ", ".join(_sql_value(r.get(c), t) for c, t in cols.items()) + ")" for r in rows
        )
        cur.execute(
            f"CREATE TABLE iceberg.{schema}.{table} AS "
            f"SELECT * FROM (VALUES {values}) AS t({', '.join(cols)})"
        )
        cur.fetchall()


def _run_dbt(models: list[str], inputs: str, out: str, tmp_path: Path) -> None:
    result = subprocess.run(
        [
            str(Path(sys.executable).parent / "dbt"),
            "run",
            "--no-use-colors",
            "--select",
            *models,
            "--vars",
            f"{{metric_inputs: {inputs}}}",
            "--project-dir",
            str(ROOT / "dbt"),
            "--profiles-dir",
            str(ROOT / "dbt"),
            "--target-path",
            str(tmp_path / "target"),
            "--log-path",
            str(tmp_path / "logs"),
        ],  # fmt: skip
        env={**os.environ, "DBT_SCHEMA": out},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _norm(row) -> tuple:
    return tuple(round(v, 6) if isinstance(v, float) else v for v in row)


@pytest.mark.parametrize("case", list(CASES))
def test_metric_matches_the_golden_rows(case, tmp_path):
    tag = uuid.uuid4().hex[:8]
    inputs, out = f"golden_s106_in_{tag}", f"golden_s106_out_{tag}"
    cur = _cursor()
    try:
        _load_inputs(cur, inputs, CASES[case]["given"])
        _run_dbt(MODELS[case], inputs, out, tmp_path)
        for model, columns, key in CHECKS[case]:
            cur.execute(f"SELECT {columns} FROM iceberg.{out}.{model}")
            actual = sorted((_norm(r) for r in cur.fetchall()), key=repr)
            expected = sorted((_norm(r) for r in CASES[case][key]), key=repr)
            assert actual == expected, f"{case} / {model}"
    finally:
        drop_schema(inputs)
        drop_schema(out)


# The two singular data tests that guard the metric models must be able to fail: each runs on a
# scratch input that breaks its rule, and dbt must report it as failing.
CAN_FAIL = {
    "assert_run_in_one_list": {
        "fct_title_week_global": [
            {"week_end": "2024-01-07", "category": "TV (English)", "weekly_rank": 1,
             "title_key": "X", "season_key": "X|s1", "weekly_hours_viewed": 5},
            {"week_end": "2024-01-14", "category": "TV (Non-English)", "weekly_rank": 1,
             "title_key": "X", "season_key": "X|s1", "weekly_hours_viewed": 4},
        ],
    },
    "assert_content_type_complete_or_absent": {
        "fct_title_halfyear": [
            {"report_period": "2024H1", "title_key": "T1", "content_type": "tv", "hours_viewed": 1},
            {"report_period": "2024H1", "title_key": "T2", "content_type": None, "hours_viewed": 1},
        ],
    },
}  # fmt: skip


@pytest.mark.parametrize("test_name", list(CAN_FAIL))
def test_metric_data_test_fails_on_a_broken_input(test_name, tmp_path):
    inputs = f"golden_s106_bad_{uuid.uuid4().hex[:8]}"
    cur = _cursor()
    try:
        _load_inputs(cur, inputs, CAN_FAIL[test_name])
        result = subprocess.run(
            [
                str(Path(sys.executable).parent / "dbt"),
                "test",
                "--no-use-colors",
                "--select",
                test_name,
                "--vars",
                f"{{metric_inputs: {inputs}}}",
                "--project-dir",
                str(ROOT / "dbt"),
                "--profiles-dir",
                str(ROOT / "dbt"),
                "--target-path",
                str(tmp_path / "target"),
                "--log-path",
                str(tmp_path / "logs"),
            ],  # fmt: skip
            env={**os.environ, "DBT_SCHEMA": inputs},
            capture_output=True,
            text=True,
        )
        out = result.stdout + result.stderr
        assert result.returncode != 0, out
        assert f"FAIL 1 {test_name}" in out, out
    finally:
        drop_schema(inputs)
