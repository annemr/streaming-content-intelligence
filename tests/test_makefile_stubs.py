"""Makefile stubs must stay loud until the real steps replace them.

Expected strings come from the first requirements (stubs print clearly that dbt and the
full rebuild are not set up; up/down fail until compose.yaml exists), not from
running the Makefile.
"""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def make(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["make", "--no-print-directory", "-C", str(ROOT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_check_runs_dbt_parse_offline_and_no_longer_has_the_stub():
    # `make -n check` lists the recipe lines without running them (no recursion into pytest).
    # `make check` is offline: dbt parse plus sqlfluff.
    result = make("-n", "check")
    assert result.returncode == 0, result.stderr
    assert "dbt parse" in result.stdout
    assert "dbt: NOT SET UP YET" not in result.stdout
    assert "dbt build" not in result.stdout
    assert "pytest -m dbt" not in result.stdout


def test_check_dbt_seeds_the_fixtures_then_builds_then_runs_the_golden_tests():
    # check-dbt runs on the sample and the fixtures only (use_fixtures),
    # never on the real raw tables.
    result = make("-n", "check-dbt")
    assert result.returncode == 0, result.stderr
    out = result.stdout
    seed = out.index("dbt seed")
    build = out.index("dbt build")
    golden = out.index("pytest -m dbt")
    assert seed < build < golden
    assert out.count("{use_fixtures: true}") == 2
    assert "--select tag:fixture" in out[seed:build]
    assert "--exclude tag:fixture" in out[build:golden]


def test_transform_checks_raw_then_builds_staging_on_real_raw_then_freshness():
    result = make("-n", "transform")
    assert result.returncode == 0, result.stderr
    out = result.stdout
    check_raw = out.index("python -m ingestion check-raw")
    build = out.index("dbt build")
    freshness = out.index("dbt source freshness")
    assert check_raw < build < freshness
    assert "use_fixtures" not in out
    assert "--exclude tag:sample tag:fixture" in out[build:freshness]
    assert out.count("DBT_SCHEMA=analytics") == 2


def test_check_dbt_check_dagster_and_transform_fail_loudly_when_trino_is_down():
    # Nothing listens on port 1. The guard must stop the recipe before dbt or pytest start.
    for target in ("check-dbt", "check-dagster", "transform"):
        result = make(target, "TRINO_PORT=1")
        assert result.returncode != 0, target
        assert "run make up" in result.stderr, target
        assert "dbt build" not in result.stdout, target
        assert "pytest" not in result.stdout, target


def test_all_runs_check_ingest_ingest_imdb_then_transform():
    # make all = check, ingest, ingest-imdb, transform; the stub is gone.
    result = make("-n", "all")
    assert result.returncode == 0, result.stderr
    out = result.stdout
    assert "NOT SET UP YET" not in out + result.stderr
    steps = [
        out.index("uv run pytest"),
        out.index("python -m ingestion ingest\n"),
        out.index("python -m ingestion ingest-imdb"),
        out.index("python -m ingestion check-raw"),
        out.index("dbt build"),
    ]
    assert steps == sorted(steps), out


def test_up_and_down_fail_loudly_without_compose_file(tmp_path):
    missing = tmp_path / "no-such-compose.yaml"
    for target in ("up", "down"):
        result = make(target, f"COMPOSE_FILE={missing}")
        assert result.returncode != 0, target
        assert "ERROR:" in result.stderr, target
        assert "not found" in result.stderr, target
        # The guard itself must stop the recipe, not a later docker failure.
        assert "docker compose" not in result.stdout + result.stderr, target
