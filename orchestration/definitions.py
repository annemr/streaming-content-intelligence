"""Dagster definitions: the dbt project loaded as assets, plus the Netflix ingest,
blocking freshness checks on the Netflix raw tables and the job `weekly_refresh` that cron starts
through orchestration/weekly.py.

Run on the host:  DAGSTER_HOME=orchestration/dagster_home uv run dagster asset materialize \
                  --select sample_title_weeks,stg_sample_title_weeks -f orchestration/definitions.py
The container (compose profile `dagster`) loads the same file. API names and signatures were read
from the installed dagster 1.13.30 and dagster-dbt 0.29.30 (DbtProject, dbt_assets, DbtCliResource).
"""

import json
import os
import sys
from collections.abc import Iterator
from pathlib import Path

from dagster import (
    AssetCheckResult,
    AssetCheckSeverity,
    AssetCheckSpec,
    AssetExecutionContext,
    AssetKey,
    AssetSelection,
    AssetSpec,
    Backoff,
    Definitions,
    MaterializeResult,
    RetryPolicy,
    asset,
    define_asset_job,
    multi_asset,
    multi_asset_check,
)
from dagster_dbt import DbtCliResource, DbtProject, build_dbt_asset_selection, dbt_assets

DBT_DIR = Path(__file__).resolve().parent.parent / "dbt"
# Where `dbt parse` writes manifest.json. The container sets an absolute path outside the
# read-only mount of dbt/.
TARGET_PATH = os.environ.get("DAGSTER_DBT_TARGET_PATH", "target")

dbt_project = DbtProject(project_dir=DBT_DIR, profiles_dir=DBT_DIR, target_path=TARGET_PATH)
# dagster-dbt's manifest preparation starts `dbt` by name, so it must be on PATH. It is when this
# runs under `uv run` or in the container, but not when `.venv/bin/dagster` is called directly.
# Put the directory of this interpreter (the venv's bin) first, for this process and its children.
os.environ["PATH"] = f"{Path(sys.executable).parent}{os.pathsep}{os.environ.get('PATH', '')}"
# `dbt parse` needs no Trino connection. Always run it, so the manifest matches the files on disk
# (`prepare_if_dev` would only do it under `dagster dev`, not for `dagster asset materialize`).
dbt_project.preparer.prepare(dbt_project)


# The tests on the matcher's output (tag matcher_output) run in title_matcher, after it writes. With
# dbt's eager indirect selection they would otherwise run in the staging step, before the matcher,
# against the previous output. exclude= keeps them out of the asset
# checks; --indirect-selection cautious keeps dbt from adding them. API: dagster-dbt 0.29.30
# dbt_assets(exclude=), DbtCliResource.cli(args, manifest=) and DbtCliInvocation.wait().
# The exclusion names the matcher's own tests (its generic source tests, by intersection, and
# its 3 singular tests by name). `tag:matcher_output` alone also dropped, through dbt's eager
# indirect selection, assert_int_title_map_complete, which reads a model built after the matcher
# and is attached to int_title_map instead (meta.dagster.ref in the test).
MATCHER_TESTS = ("tag:matcher_output,test_type:generic assert_matching_columns "
                 "assert_title_match_covers_every_netflix_title "
                 "assert_top10_www_link_covers_every_top10_title")  # fmt: skip


@dbt_assets(manifest=dbt_project.manifest_path, exclude=MATCHER_TESTS)
def sip_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource) -> Iterator:
    # cautious: a test runs only when all its parents are selected. The tests on the matcher's
    # output have the `matching` source (and staging) as parents, so they stay out of this step;
    # eager (the default) ran them here before the matcher (30a-dagster-eager-fails.txt).
    # It applies to every subset: a test whose parents are not all selected is skipped. A full run
    # lost only the 2 matcher coverage tests (48 = 50 - 2, 30-dagster-materialize.txt).
    yield from dbt.cli(["build", "--indirect-selection", "cautious"], context=context).stream()


# Title matcher: one Python step between staging and the matching models.
# Its two tables carry the asset keys dagster-dbt gives the dbt source `matching`
# ([source_name, table]), so title_match_review runs after it. API read from the installed
# dagster 1.13.30 (multi_asset specs=, AssetSpec deps=, MaterializeResult asset_key=).
MATCHER_DEPS = [
    "stg_netflix_top10_global",
    "stg_netflix_top10_countries",
    "stg_netflix_www_titles",
    "stg_imdb_title_basics",
    "stg_imdb_title_akas",
    "stg_imdb_title_episode",
]


@multi_asset(
    specs=[
        AssetSpec(["matching", "title_match"], deps=MATCHER_DEPS),
        AssetSpec(["matching", "top10_www_link"], deps=MATCHER_DEPS),
    ]
)
def title_matcher(dbt: DbtCliResource) -> Iterator[MaterializeResult]:
    # The step process loads this file by path, so the repo root (the `matching` package) is
    # not on sys.path by itself.
    if str(DBT_DIR.parent) not in sys.path:
        sys.path.insert(0, str(DBT_DIR.parent))
    from matching.run import run

    if run() != 0:
        raise RuntimeError("the title matcher failed")
    # The contract, coverage and grain tests on the new output; raises if any fails.
    # cautious: only tests whose parents are all matcher output. With the default (eager),
    # a test that also reads a model built after this step (assert_int_title_map_complete) ran
    # here against the previous build and failed on the first run with a new Netflix week.
    dbt.cli(
        ["test", "--select", "tag:matcher_output", "--indirect-selection", "cautious"],
        manifest=dbt_project.manifest_path,
    ).wait()
    yield MaterializeResult(asset_key=["matching", "title_match"])
    yield MaterializeResult(asset_key=["matching", "top10_www_link"])


# --- Weekly refresh ----------------------------------------------------------------
# The Netflix raw tables carry the asset keys dagster-dbt gives the dbt source `raw`
# ([source_name, table]), so staging runs after the ingest. IMDb stays a monthly, manual refresh
# (`make ingest-imdb`), so its sources remain external here.
NETFLIX_RAW = ["netflix_top10_global", "netflix_top10_countries", "netflix_www"]
# The two weekly files. What We Watched reports appear twice a year under new URLs, which are
# added to ingestion/sources.toml by hand, so they are not downloaded every week.
WEEKLY_DOWNLOADS = ["netflix_top10_global", "netflix_top10_countries"]


def _forced_failure(step: str) -> None:
    """Acceptance hook: SIP_FORCE_FAILURE=<step> makes that step fail on every attempt, so the
    retries and the alert can be shown on a real run."""
    if os.environ.get("SIP_FORCE_FAILURE") == step:
        raise RuntimeError(f"forced failure of {step} (SIP_FORCE_FAILURE)")


@multi_asset(specs=[AssetSpec(["raw", t]) for t in NETFLIX_RAW])
def netflix_raw() -> Iterator[MaterializeResult]:
    _forced_failure("netflix_raw")
    if str(DBT_DIR.parent) not in sys.path:
        sys.path.insert(0, str(DBT_DIR.parent))
    from ingestion.config import load_config
    from ingestion.download import download
    from ingestion.pipeline import run

    user_agent, sources = load_config()
    if download(sources, user_agent, WEEKLY_DOWNLOADS) != 0:
        raise RuntimeError("the Netflix download failed (see the step log)")
    code = run(sources, load=True, imdb=False)
    if code != 0:
        raise RuntimeError(f"the Netflix ingest failed with exit code {code}")
    for t in NETFLIX_RAW:
        yield MaterializeResult(asset_key=["raw", t])


# Freshness: the thresholds are the dbt source contracts (`dbt/models/staging/_sources.yml`, R7),
# evaluated by `dbt source freshness`; a source at error level fails its check. The checks are
# blocking, so stale raw data stops staging and everything after it in the same run.
@multi_asset_check(
    specs=[
        AssetCheckSpec("freshness", asset=AssetKey(["raw", t]), blocking=True) for t in NETFLIX_RAW
    ],
    can_subset=False,
)
def netflix_raw_freshness(dbt: DbtCliResource) -> Iterator[AssetCheckResult]:
    # One space-separated --select value: dagster-dbt 0.29.30 keeps only the first value after
    # --select when they are separate arguments (seen in the command it logs).
    args = ["source", "freshness", "--select", " ".join(f"source:raw.{t}" for t in NETFLIX_RAW)]
    if os.environ.get("SIP_RAW_SCHEMA"):  # tests point the check at a scratch raw schema
        args += ["--vars", f"{{raw_schema: {os.environ['SIP_RAW_SCHEMA']}}}"]
    invocation = dbt.cli(args, manifest=dbt_project.manifest_path, raise_on_error=False).wait()
    results = {
        r["unique_id"].split(".")[-1]: r for r in invocation.get_artifact("sources.json")["results"]
    }
    for t in NETFLIX_RAW:
        r = results.get(t)
        status = r["status"] if r else "missing"
        yield AssetCheckResult(
            asset_key=AssetKey(["raw", t]),
            check_name="freshness",
            passed=status in ("pass", "warn"),
            severity=AssetCheckSeverity.WARN if status == "warn" else AssetCheckSeverity.ERROR,
            metadata={
                "status": status,
                "max_loaded_at": str(r.get("max_loaded_at")) if r else "",
                "age_seconds": float(r.get("max_loaded_at_time_ago_in_s") or 0) if r else 0.0,
            },
        )


# Every step retries twice, after 60 s and then 180 s more (Backoff.EXPONENTIAL:
# ((2 ^ attempt) - 1) * delay, dagster 1.13.30 _core/definitions/policy.py). dbt build and the
# ingest are idempotent, so a retry repeats no load. SIP_RETRY_DELAY_S shortens the delay in tests.
WEEKLY_RETRY = RetryPolicy(
    max_retries=2,
    delay=float(os.environ.get("SIP_RETRY_DELAY_S", "60")),
    backoff=Backoff.EXPONENTIAL,
)


# Dagster splits the dbt build into steps around title_matcher and the freshness check. With
# `--indirect-selection cautious`, a test runs only when all its parents are in the same step, so a
# test whose parents land in different steps never ran (assert_int_title_map_
# complete and two relationships tests to dim_report_period, "did not yield" in the run log). A test
# with one parent always runs with it. So this last step runs every dbt test with more than one
# parent, after all the dbt and matcher steps; a failure fails the run, which alerts.
def cross_step_tests(manifest_path: Path) -> list[str]:
    """Names of the dbt tests with more than one parent, minus the sample and fixture tests and the
    tests whose parents are all matcher output (they run in title_matcher). The two matcher coverage
    tests also read staging, so they are included and run a second time here: harmless."""
    manifest = json.loads(Path(manifest_path).read_text())
    nodes = {**manifest["nodes"], **manifest["sources"]}
    out = []
    for node in manifest["nodes"].values():
        parents = [nodes[p] for p in node.get("depends_on", {}).get("nodes", []) if p in nodes]
        if node["resource_type"] != "test" or len(parents) < 2:
            continue
        tags = [set(node.get("tags", []))] + [set(p.get("tags", [])) for p in parents]
        if any({"sample", "fixture"} & t for t in tags):
            continue
        if all("matcher_output" in t for t in tags[1:]):
            continue
        out.append(node["name"])
    return sorted(out)


CROSS_STEP_TESTS = cross_step_tests(dbt_project.manifest_path)


@asset(
    deps=[*sip_dbt_assets.keys, *title_matcher.keys],
    description="Runs every dbt test with more than one parent after all dbt and matcher steps "
    "(the step split skips them otherwise).",
)
def weekly_cross_step_tests(dbt: DbtCliResource) -> MaterializeResult:
    _forced_failure("weekly_cross_step_tests")
    # One space-separated --select value (dagster-dbt 0.29.30, see netflix_raw_freshness).
    invocation = dbt.cli(
        ["test", "--select", " ".join(CROSS_STEP_TESTS)], manifest=dbt_project.manifest_path
    ).wait()  # raises if any test fails
    results = invocation.get_artifact("run_results.json")["results"]
    ran = sorted(r["unique_id"].split(".")[2] for r in results)
    if ran != CROSS_STEP_TESTS:
        raise RuntimeError(f"expected {len(CROSS_STEP_TESTS)} tests, dbt ran {len(ran)}")
    return MaterializeResult(metadata={"tests": len(ran)})


weekly_refresh = define_asset_job(
    "weekly_refresh",
    selection=AssetSelection.all()
    - build_dbt_asset_selection([sip_dbt_assets], dbt_select="tag:sample tag:fixture"),
    op_retry_policy=WEEKLY_RETRY,
    description="Weekly refresh: Netflix download and ingest, freshness, dbt build, "
    "title matcher. Started by cron through orchestration/weekly.py.",
)


defs = Definitions(
    assets=[netflix_raw, sip_dbt_assets, title_matcher, weekly_cross_step_tests],
    asset_checks=[netflix_raw_freshness],
    jobs=[weekly_refresh],
    resources={
        "dbt": DbtCliResource(
            project_dir=dbt_project,
            # The `dbt` next to this interpreter, so it is found without activating the venv.
            dbt_executable=str(Path(sys.executable).parent / "dbt"),
        )
    },
)
