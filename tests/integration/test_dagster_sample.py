"""Dagster materializes the dbt sample assets from the CLI, on the host, with run storage on
the shared Postgres (database `dagster`, published on 127.0.0.1:55432).

Run by `make check-dagster`. Needs the stack up and the `dagster` database created (fresh Postgres
volume, or a one-time CREATE DATABASE dagster). The outcome is checked in Trino and Postgres,
not from Dagster's own output.
"""

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from golden_sample import GOLDEN, MODEL, SEED, drop_schema, fetch_rows
from helpers import ROOT, _env, psql, trino

pytestmark = [pytest.mark.integration, pytest.mark.dagster]

DAGSTER_HOME = ROOT / "orchestration" / "dagster_home"
CODE = ROOT / "orchestration" / "definitions.py"


def _base_env() -> dict[str, str]:
    """A minimal environment on purpose: the venv's bin directory is NOT on PATH.

    The code location must find `dbt` by itself. It did not at first: it passed only because
    `uv run` puts the venv on PATH, and failed when `.venv/bin/dagster` was called directly.
    """
    passthrough = {k: v for k, v in os.environ.items() if k.startswith("DBT_")}
    return {"PATH": "/usr/bin:/bin", "HOME": os.environ["HOME"], **passthrough}


def _materialize(schema: str) -> subprocess.CompletedProcess[str]:
    env = _env()
    return subprocess.run(
        [
            str(Path(sys.executable).parent / "dagster"),
            "asset",
            "materialize",
            "--select",
            f"{SEED},{MODEL}",
            "-f",
            str(CODE),
        ],  # fmt: skip
        cwd=ROOT,
        env={
            **_base_env(),
            "DAGSTER_HOME": str(DAGSTER_HOME),
            "DBT_SCHEMA": schema,
            "POSTGRES_USER": env["POSTGRES_USER"],
            "POSTGRES_PASSWORD": env["POSTGRES_PASSWORD"],
        },
        capture_output=True,
        text=True,
    )


def _successful_runs() -> int:
    # Dagster creates its tables on first use, so a brand-new `dagster` database has no `runs`.
    (exists,) = psql("SELECT to_regclass('public.runs') IS NOT NULL", db="dagster")
    if exists != "t":
        return 0
    (n,) = psql("SELECT count(*) FROM runs WHERE status = 'SUCCESS'", db="dagster")
    return int(n)


def test_cli_materialization_builds_sams_golden_rows_and_is_repeatable():
    schema = f"dagster_sample_{uuid.uuid4().hex[:8]}"
    try:
        before = _successful_runs()
        first = _materialize(schema)
        assert first.returncode == 0, first.stdout + first.stderr
        assert fetch_rows(schema) == GOLDEN
        assert _successful_runs() == before + 1  # the run is stored in Postgres, not on disk

        second = _materialize(schema)  # same input again: same output, no duplicate rows
        assert second.returncode == 0, second.stdout + second.stderr
        assert fetch_rows(schema) == GOLDEN
        ((seed_n,),) = trino(f"SELECT count(*) FROM iceberg.{schema}.{SEED}")
        assert int(seed_n) == 8
        assert _successful_runs() == before + 2
    finally:
        drop_schema(schema)


def test_a_failing_run_is_not_counted_as_success():
    # A bad asset selection must fail loudly: non-zero exit, and no new SUCCESS run row.
    before = _successful_runs()
    result = subprocess.run(
        [
            str(Path(sys.executable).parent / "dagster"),
            "asset",
            "materialize",
            "--select",
            "no_such_asset",
            "-f",
            str(CODE),
        ],  # fmt: skip
        cwd=ROOT,
        env={
            **_base_env(),
            "DAGSTER_HOME": str(DAGSTER_HOME),
            "POSTGRES_USER": _env()["POSTGRES_USER"],
            "POSTGRES_PASSWORD": _env()["POSTGRES_PASSWORD"],
        },
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    # Failed for the right reason (Dagster's own error for an unknown asset), not for an
    # environment problem such as a missing dbt.
    assert "DagsterInvalidSubsetError" in result.stderr + result.stdout
    assert "no_such_asset" in result.stderr + result.stdout
    assert _successful_runs() == before
