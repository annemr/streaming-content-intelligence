"""Weekly-refresh acceptance tests, run by `make check-dagster` (stack up).

1. A forced failure retries and alerts. orchestration/weekly.py runs the real weekly_refresh job
   with SIP_FORCE_FAILURE=netflix_raw, so the first step fails on every attempt before it touches
   any data. The retries are counted in Dagster's event log in Postgres, and the alert is
   checked at a local stub of the GitHub API: both are independent of the code's own output.
2. Stale raw data fails the freshness check, and the check blocks staging. The check runs against
   a scratch raw schema (SIP_RAW_SCHEMA) whose Netflix tables hold only old dates; a fresh scratch
   schema is the control, so the test can tell a failing check from one that always fails.
"""

import json
import os
import subprocess
import sys
import textwrap
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from golden_sample import drop_schema
from helpers import ROOT, _env, psql, trino

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from test_orchestration_weekly import StubGitHub  # noqa: E402

pytestmark = [pytest.mark.integration, pytest.mark.dagster]

DAGSTER_HOME = ROOT / "orchestration" / "dagster_home"


def test_forced_failure_retries_twice_and_alerts(tmp_path):
    stub = StubGitHub([])
    try:
        result = subprocess.run(
            [sys.executable, "-m", "orchestration.weekly"],
            cwd=ROOT,
            env={
                **os.environ,
                **stub.env(),
                "SIP_FORCE_FAILURE": "netflix_raw",
                "SIP_RETRY_DELAY_S": "1",
                "DAGSTER_HOME": str(DAGSTER_HOME),
            },  # fmt: skip
            capture_output=True,
            text=True,
            timeout=900,
        )
    finally:
        stub.server.shutdown()
        stub.server.server_close()
    out = result.stdout + result.stderr
    assert result.returncode == 1, out  # 1 = the run failed and the alert was sent
    run_lines = [ln for ln in result.stdout.splitlines() if " run " in ln and ": FAILURE" in ln]
    assert len(run_lines) == 1, out
    run_id = run_lines[0].split(" run ")[1].split(":")[0]

    # Independent of the wrapper: Dagster's own event log and run table in Postgres.
    retries = psql(
        f"SELECT count(*) FROM event_logs WHERE run_id = '{run_id}' AND step_key = 'netflix_raw' "
        "AND dagster_event_type = 'STEP_UP_FOR_RETRY'", db="dagster"
    )  # fmt: skip
    failures = psql(
        f"SELECT count(*) FROM event_logs WHERE run_id = '{run_id}' AND step_key = 'netflix_raw' "
        "AND dagster_event_type = 'STEP_FAILURE'", db="dagster"
    )  # fmt: skip
    status = psql(f"SELECT status FROM runs WHERE run_id = '{run_id}'", db="dagster")
    assert (retries, failures, status) == (["2"], ["1"], ["FAILURE"])

    # The alert, as the stub received it.
    posts = [r for r in stub.requests if r[0] == "POST"]
    assert [p[1] for p in posts] == ["/repos/o/r/issues"]
    assert run_id in posts[0][2]["body"]
    assert "forced failure of netflix_raw" in posts[0][2]["body"]


CHECK_JOB = textwrap.dedent(
    """
    import importlib.util, json, sys
    from dagster import AssetKey, AssetSelection, DagsterInstance, Definitions, define_asset_job

    spec = importlib.util.spec_from_file_location("sip_defs", "orchestration/definitions.py")
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    selection = AssetSelection.checks(d.netflix_raw_freshness)
    if sys.argv[1] == "with-staging":
        selection = selection | AssetSelection.keys("stg_netflix_top10_global")
    job = define_asset_job("freshness_test", selection=selection)
    defs = Definitions(assets=[d.netflix_raw, d.sip_dbt_assets, d.title_matcher],
                       asset_checks=[d.netflix_raw_freshness], jobs=[job],
                       resources=d.defs.resources)
    result = defs.resolve_job_def("freshness_test").execute_in_process(
        instance=DagsterInstance.get(), raise_on_error=False)
    checks = {e.asset_key.path[-1]: [e.passed, e.severity.value]
              for e in result.get_asset_check_evaluations()}
    staged = [m.asset_key.path[-1] for m in result.get_asset_materialization_events()]
    print("RESULT " + json.dumps({"checks": checks, "materialized": staged}))
    """
)


def _scratch_raw(schema: str, day: datetime) -> None:
    trino(f"CREATE SCHEMA iceberg.{schema}")
    d, ts = day.strftime("%Y-%m-%d"), day.strftime("%Y-%m-%d %H:%M:%S")
    for t in ("netflix_top10_global", "netflix_top10_countries"):
        trino(f"CREATE TABLE iceberg.{schema}.{t} AS SELECT DATE '{d}' AS week")
    trino(f"CREATE TABLE iceberg.{schema}.netflix_www AS "
          f"SELECT TIMESTAMP '{ts} UTC' AS _loaded_at")  # fmt: skip


def _run_checks(schema: str, mode: str) -> dict:
    env = _env()
    result = subprocess.run(
        [sys.executable, "-c", CHECK_JOB, mode],
        cwd=ROOT,
        env={
            **os.environ,
            "SIP_RAW_SCHEMA": schema,
            "DBT_SCHEMA": f"{schema}_out",
            "DAGSTER_HOME": str(DAGSTER_HOME),
            "POSTGRES_USER": env["POSTGRES_USER"],
            "POSTGRES_PASSWORD": env["POSTGRES_PASSWORD"],
        },  # fmt: skip
        capture_output=True,
        text=True,
        timeout=900,
    )
    lines = [ln for ln in result.stdout.splitlines() if ln.startswith("RESULT ")]
    assert lines, result.stdout[-3000:] + result.stderr[-3000:]
    return json.loads(lines[0][len("RESULT ") :])


@pytest.mark.parametrize(
    ("age_days", "mode", "expect_checks", "expect_staged"),
    [
        # 17 days > error_after 16 days (dbt/models/staging/_sources.yml): every Netflix table
        # fails at error level, and the blocking check keeps staging from running.
        (17, "with-staging", [False, "ERROR"], []),
        # Control: 1 day old passes (WWW's thresholds are 400/460 days, so it passes in both).
        (1, "checks-only", [True, "ERROR"], []),
    ],
)
def test_freshness_check(age_days, mode, expect_checks, expect_staged):
    schema = f"s107_raw_{uuid.uuid4().hex[:8]}"
    try:
        _scratch_raw(schema, datetime.now(UTC) - timedelta(days=age_days))
        got = _run_checks(schema, mode)
    finally:
        drop_schema(schema)
        drop_schema(f"{schema}_out")
    top10 = {k: got["checks"][k] for k in ("netflix_top10_global", "netflix_top10_countries")}
    assert top10 == {k: expect_checks for k in top10}, got
    assert got["checks"]["netflix_www"][0] is True, got  # 17 days is within WWW's 400 days
    assert got["materialized"] == expect_staged, got


STRUCTURE = textwrap.dedent(
    """
    import importlib.util, json
    spec = importlib.util.spec_from_file_location("sip_defs", "orchestration/definitions.py")
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    ks = d.sip_dbt_assets.check_keys
    print("RESULT " + json.dumps({
        "map_complete_on": [
            k.asset_key.path for k in ks if k.name == "assert_int_title_map_complete"
        ],
        "on_matching": [k.name for k in ks if k.asset_key.path[0] == "matching"],
        "cross_step": d.CROSS_STEP_TESTS,
        "job_has_cross_step": "weekly_cross_step_tests" in [
            k.path[-1]
            for k in d.defs.resolve_job_def("weekly_refresh").asset_layer.executable_asset_keys
        ],
    }))
    """
)


def test_the_map_completeness_test_runs_after_int_title_map_not_in_the_matcher_step():
    """The first real weekly run (a new Netflix week) failed: the test ran inside the matcher step,
    before int_title_map was rebuilt. It must be a
    check on int_title_map, and no matcher-output test may become a check of the dbt asset."""
    result = subprocess.run([sys.executable, "-c", STRUCTURE], cwd=ROOT, capture_output=True,
                            text=True, timeout=600)  # fmt: skip
    lines = [ln for ln in result.stdout.splitlines() if ln.startswith("RESULT ")]
    assert lines, result.stderr[-3000:]
    got = json.loads(lines[0][len("RESULT ") :])
    assert got["map_complete_on"] == [["int_title_map"]]
    assert got["on_matching"] == []
    # These three were once skipped by the step split (run log: "did not yield"); the
    # last step of the job must run them, after every dbt and matcher step.
    assert {
        "assert_int_title_map_complete",
        "relationships_fct_title_halfyear_report_period__report_period__ref_dim_report_period_",
        "relationships_rpt_hours_reconciliation_report_period__report_period__ref_dim_report_period_",
    } <= set(got["cross_step"])
    assert got["job_has_cross_step"] is True
