"""Static checks on the CI workflow. Offline: they read the file, they never call GitHub.

Expected values are hand-written from the CI design and the version pins:
pull-request trigger, one job that runs `make check`, read-only token, no cache at first,
uv 0.13.8, and every action pinned to a full commit SHA, and the dbt step.
"""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/ci.yml"


def _load() -> dict:
    return yaml.safe_load(WORKFLOW.read_text())


def _steps(wf: dict) -> list[dict]:
    return wf["jobs"]["ci"]["steps"]


def test_workflow_triggers_on_pull_requests_and_pushes_to_main_only():
    wf = _load()
    on = wf[True] if True in wf else wf["on"]  # PyYAML reads the key `on` as boolean True
    assert on == {"pull_request": {"branches": ["main"]}, "push": {"branches": ["main"]}}


def test_workflow_is_one_job_with_read_only_token_and_a_timeout():
    wf = _load()
    assert wf["permissions"] == {"contents": "read"}
    assert list(wf["jobs"]) == ["ci"]
    assert isinstance(wf["jobs"]["ci"]["timeout-minutes"], int)
    assert 1 <= wf["jobs"]["ci"]["timeout-minutes"] <= 30


TRINO_COMMANDS = ("check-dbt", "check-dagster", "make up", "docker compose up", "smoke")
DBT_CHANGED = "steps.dbt.outputs.changed == 'true'"


def test_job_runs_make_check_and_needs_trino_only_when_dbt_files_change():
    """`make check` on every PR, offline. Also the
    steps that need the stack run only when the PR changes dbt files, with timeout-minutes 20."""
    steps = _steps(_load())
    runs = [s["run"] for s in steps if "run" in s]
    assert "make check" in runs
    trino_steps = [s for s in steps if any(c in s.get("run", "") for c in TRINO_COMMANDS)]
    for step in trino_steps:
        assert step.get("if") == DBT_CHANGED, step["name"]
        assert step.get("timeout-minutes") == 20, step["name"]
    assert [s["run"].split() for s in trino_steps] == [
        ["make", "env", "make", "up", "make", "check-dbt", "make", "docs", "DBT_SCHEMA=dbt_sample"]
    ]
    for forbidden in ("check-dagster", "smoke"):
        assert forbidden not in "\n".join(runs), forbidden


def test_the_dbt_change_step_diffs_the_dbt_build_paths_against_the_pr_base():
    """The dbt build runs when dbt/ or what it depends on changes: matching/, ingestion/,
    infra/, orchestration/ and the Makefile (decided 2026-12-24); exactly those paths."""
    steps = {s.get("id"): s for s in _steps(_load())}
    run = " ".join(steps["dbt"]["run"].replace("\\\n", " ").split())
    prefix = 'git diff --name-only "$BASE_SHA...$HEAD_SHA" -- '
    assert prefix in run
    paths = run.split(prefix, 1)[1].split(" |", 1)[0].split()
    assert paths == ["dbt/", "matching/", "ingestion/", "infra/", "orchestration/", "Makefile"]
    assert steps["dbt"]["env"]["BASE_SHA"] == "${{ github.event.pull_request.base.sha }}"
    assert steps["dbt"]["env"]["HEAD_SHA"] == "${{ github.event.pull_request.head.sha }}"


def test_on_a_push_the_dbt_step_diffs_against_the_commit_before_and_fails_safe():
    step = {s.get("id"): s for s in _steps(_load())}["dbt"]
    assert step["env"]["EVENT"] == "${{ github.event_name }}"
    assert step["env"]["PUSH_BEFORE"] == "${{ github.event.before }}"
    run = step["run"]
    assert 'if [ "$EVENT" = push ]; then BASE_SHA=$PUSH_BEFORE; HEAD_SHA=$GITHUB_SHA; fi' in run
    # An unknown base (for example the first push) runs the dbt checks rather than skipping them.
    unknown = run.index('git cat-file -e "$BASE_SHA^{commit}"')
    assert run.index('echo "changed=true" >> "$GITHUB_OUTPUT"', unknown) < run.index("git diff")


def test_every_action_is_pinned_to_a_full_commit_sha():
    uses = [s["uses"] for s in _steps(_load()) if "uses" in s]
    assert uses, "expected at least checkout and setup-uv"
    for ref in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref), ref


def test_uv_is_installed_at_the_pinned_version_with_the_cache_off():
    steps = [s for s in _steps(_load()) if s.get("uses", "").startswith("astral-sh/setup-uv@")]
    assert len(steps) == 1
    assert str(steps[0]["with"]["version"]) == "0.13.8"  # pinned uv version
    assert steps[0]["with"]["enable-cache"] is False  # no cache until the run time says so


def test_checkout_does_not_keep_the_token_in_git_config():
    steps = [s for s in _steps(_load()) if s.get("uses", "").startswith("actions/checkout@")]
    assert len(steps) == 1
    assert steps[0]["with"]["persist-credentials"] is False
