"""Golden test and "the uniqueness test can fail" proof for the dbt sample model.

Needs the stack up and `dbt build` already run by `make check-dbt` (which then runs these with
`pytest -m dbt`). Not part of `make check` or `make smoke`. The expected rows are hand-computed,
in `golden_sample.py`.
"""

import os
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from golden_sample import EXPECTED_TYPES, GOLDEN, MODEL, SEED, drop_schema, fetch_rows
from helpers import ROOT, trino

pytestmark = [pytest.mark.integration, pytest.mark.dbt]

SCHEMA = os.environ.get("DBT_SCHEMA", "dbt_sample")


def test_golden_rows_match_sams_hand_computed_values():
    assert fetch_rows(SCHEMA) == GOLDEN


def test_row_count_is_exactly_the_seed_row_count_by_an_independent_count():
    # Counted straight from the seed table and the model with separate queries (rule 4).
    ((seed_n,),) = trino(f"SELECT count(*) FROM iceberg.{SCHEMA}.{SEED}")
    ((model_n,),) = trino(f"SELECT count(*) FROM iceberg.{SCHEMA}.{MODEL}")
    assert (int(seed_n), int(model_n)) == (8, 8)


def test_model_column_types():
    described = {r[0]: r[1] for r in trino(f"DESCRIBE iceberg.{SCHEMA}.{MODEL}")}
    assert described == EXPECTED_TYPES


def _dbt() -> str:
    return str(Path(sys.executable).parent / "dbt")


def test_uniqueness_test_fails_on_a_duplicate_key(tmp_path):
    """A throwaway copy of the project with one duplicated (title_id, week_start) seed row.

    The built-in `unique` test on title_week_key must go red and dbt must exit non-zero. Without
    this, a green uniqueness test would prove nothing.
    """
    project = tmp_path / "dbt"
    shutil.copytree(
        ROOT / "dbt", project, ignore=shutil.ignore_patterns("target", "logs", "dbt_packages")
    )
    seed = project / "seeds" / f"{SEED}.csv"
    original = seed.read_text()
    # Same title_id and week_start as the first data row, different hours: a real duplicate key.
    seed.write_text(original + "1,Alpha Series,2026-01-05,999,8.0\n")
    assert seed.read_text() != original

    schema = f"dbt_sample_dup_{uuid.uuid4().hex[:8]}"
    try:
        result = subprocess.run(
            [
                _dbt(),
                "build",
                "--select",
                "tag:sample",  # only the plumbing sample; staging is checked in test_dbt_staging.py
                "--no-use-colors",
                "--project-dir",
                str(project),
                "--profiles-dir",
                str(project),
                "--target-path",
                str(tmp_path / "target"),
                "--log-path",
                str(tmp_path / "logs"),
            ],  # fmt: skip
            env={**os.environ, "DBT_SCHEMA": schema},
            capture_output=True,
            text=True,
        )
        out = result.stdout + result.stderr
        assert result.returncode != 0, out
        assert re.search(rf"FAIL \d+\s+unique_{MODEL}_title_week_key", out), out
    finally:
        drop_schema(schema)
