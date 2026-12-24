"""Offline checks on the dbt project: they run in `make check` and never touch Trino.

`dbt parse` does not open a connection (checked;
`dbt compile` does, so it is not used here). Expected values are hand-written from the
project rules (every model states its grain and has a uniqueness test on it) and the sample
model's rules, not from program output.
"""

import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DBT_DIR = ROOT / "dbt"
DBT = str(Path(sys.executable).parent / "dbt")
MODEL = "stg_sample_title_weeks"


@pytest.fixture(scope="module")
def manifest(tmp_path_factory) -> dict:
    out = tmp_path_factory.mktemp("dbt-parse")
    result = subprocess.run(
        [
            DBT,
            "parse",
            "--no-use-colors",
            "--project-dir",
            str(DBT_DIR),
            "--profiles-dir",
            str(DBT_DIR),
            "--target-path",
            str(out / "target"),
            "--log-path",
            str(out / "logs"),
        ],  # fmt: skip
        # Nothing listens on port 1: parse must succeed without any Trino.
        env={**os.environ, "DBT_TRINO_PORT": "1"},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads((out / "target" / "manifest.json").read_text())


def _model(manifest: dict) -> dict:
    nodes = [n for n in manifest["nodes"].values() if n["name"] == MODEL]
    assert len(nodes) == 1
    assert nodes[0]["resource_type"] == "model"
    return nodes[0]


def test_dbt_parse_works_with_no_trino_reachable(manifest):
    assert any(n["resource_type"] == "seed" for n in manifest["nodes"].values())


def test_model_states_its_grain_in_its_description(manifest):
    description = _model(manifest)["description"].lower()
    assert "grain" in description
    assert "title_id" in description and "week_start" in description


def test_model_has_a_unique_test_on_title_week_key(manifest):
    model_id = _model(manifest)["unique_id"]
    unique_tests = [
        n
        for n in manifest["nodes"].values()
        if n["resource_type"] == "test"
        and n.get("attached_node") == model_id
        and n["test_metadata"]["name"] == "unique"
        and n["test_metadata"]["kwargs"]["column_name"] == "title_week_key"
    ]
    assert len(unique_tests) == 1


def test_model_has_an_enforced_contract_with_typed_columns(manifest):
    model = _model(manifest)
    assert model["config"]["contract"]["enforced"] is True
    types = {name: col.get("data_type") for name, col in model["columns"].items()}
    assert types == {
        "title_week_key": "varchar",
        "title_id": "integer",
        "title": "varchar",
        "week_start": "date",
        "hours_viewed": "bigint",
        "runtime_hours": "double",
        "views": "double",
    }


def test_model_has_a_row_count_range_test(manifest):
    # Data contract rule: schema, grain and a row-count range. The range test is a singular test.
    singular = [
        n
        for n in manifest["nodes"].values()
        if n["resource_type"] == "test"
        and "test_metadata" not in n
        and MODEL in n["name"]
        and "row_count" in n["name"]
    ]
    assert len(singular) == 1


def test_seed_is_at_most_ten_rows_with_the_agreed_columns():
    with (DBT_DIR / "seeds" / "sample_title_weeks.csv").open(newline="") as f:
        rows = list(csv.reader(f))
    assert rows[0] == ["title_id", "title", "week_start", "hours_viewed", "runtime_hours"]
    assert 1 <= len(rows) - 1 <= 10  # a seed of at most 10 rows


def test_profile_reads_connection_from_env_and_holds_no_secret():
    profiles = (DBT_DIR / "profiles.yml").read_text()
    assert "password" not in profiles.lower()
    for variable in ("DBT_TRINO_HOST", "DBT_TRINO_PORT", "DBT_SCHEMA"):
        assert variable in profiles
    assert "database: iceberg" in profiles  # the Trino catalog in infra/trino/etc/catalog
    assert "method: none" in profiles
