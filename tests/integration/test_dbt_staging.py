"""Golden tests and "the checks can fail" proofs for the staging models, on the fixtures.

Needs the stack up and the fixture build already run by `make check-dbt`, which then runs these
with `pytest -m dbt`. The expected rows are the hand-computed values in
`golden_staging.py` (written before any staging SQL). Not part of `make check` or `make smoke`.
"""

import os
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from golden_sample import drop_schema
from golden_staging import AKAS, BASICS, COLUMNS, GOLDEN, LOADED_AT_TYPE, fetch_rows, fetch_types
from helpers import ROOT, trino

pytestmark = [pytest.mark.integration, pytest.mark.dbt]

SCHEMA = os.environ.get("DBT_SCHEMA", "dbt_sample")
FIXTURE_VARS = "{use_fixtures: true}"


def _key(row: tuple) -> str:
    return repr(row)  # a total order for rows that hold None


@pytest.mark.parametrize("model", sorted(GOLDEN))
def test_golden_rows_match_the_hand_computed_values(model):
    assert sorted(fetch_rows(SCHEMA, model), key=_key) == sorted(GOLDEN[model], key=_key)


@pytest.mark.parametrize("model", sorted(GOLDEN))
def test_column_names_and_types(model):
    expected = {**COLUMNS[model], "_loaded_at": LOADED_AT_TYPE}
    assert fetch_types(SCHEMA, model) == expected


def test_row_counts_by_independent_queries():
    # Rule 4: counted with separate queries, compared with the number of golden rows given.
    counts = {m: int(trino(f"SELECT count(*) FROM iceberg.{SCHEMA}.{m}")[0][0]) for m in GOLDEN}
    assert counts == {m: len(rows) for m, rows in GOLDEN.items()}


# --- the checks can fail -------------------------------------------------------------------------


def _dbt() -> str:
    return str(Path(sys.executable).parent / "dbt")


def _copy_project(tmp_path: Path) -> Path:
    project = tmp_path / "dbt"
    shutil.copytree(
        ROOT / "dbt", project, ignore=shutil.ignore_patterns("target", "logs", "dbt_packages")
    )
    return project


def _run(project: Path, tmp_path: Path, schema: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            _dbt(),
            *args,
            "--no-use-colors",
            "--vars",
            FIXTURE_VARS,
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


def _fixture_build(project: Path, tmp_path: Path, schema: str, select: str):
    seeded = _run(project, tmp_path, schema, "seed", "--select", "tag:fixture")
    assert seeded.returncode == 0, seeded.stdout + seeded.stderr
    return _run(project, tmp_path, schema, "build", "--exclude", "tag:fixture", "--select", select)


def _replace_once(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, old
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_a_broken_contract_fails_the_build(tmp_path):
    """One deliberately broken contract fails. The contract says
    weekly_rank is varchar; the model makes an integer. dbt must refuse to build the model."""
    project = _copy_project(tmp_path)
    yml = project / "models" / "staging" / "_staging.yml"
    # language_group comes right before weekly_rank only in stg_netflix_top10_global.
    before = (
        "      - name: language_group\n        data_type: varchar\n        data_tests: [not_null]\n"
    )
    _replace_once(
        yml,
        before + "      - name: weekly_rank\n        data_type: integer\n",
        before + "      - name: weekly_rank\n        data_type: varchar\n",
    )
    schema = f"s102_contract_{uuid.uuid4().hex[:8]}"
    try:
        result = _fixture_build(project, tmp_path, schema, "stg_netflix_top10_global")
        out = result.stdout + result.stderr
        assert result.returncode != 0, out
        # Message text as dbt-core 1.12.7 prints it (read from a real run).
        assert "This model has an enforced contract that failed." in out, out
        mismatch = r"\| weekly_rank \| INTEGER\s*\| VARCHAR\s*\| data type mismatch"
        assert re.search(mismatch, out), out
    finally:
        drop_schema(schema)


def test_a_value_no_rule_covers_fails_the_build(tmp_path):
    """R4: casts are strict. A runtime that is neither H:MM, H:MM*, * nor empty stops the build
    with a message naming the value, instead of becoming NULL."""
    project = _copy_project(tmp_path)
    seed = project / "seeds" / "fixtures" / "netflix_www.csv"
    _replace_once(seed, ",7:36,12000000,", ",7h36,12000000,")
    schema = f"s102_cast_{uuid.uuid4().hex[:8]}"
    try:
        result = _fixture_build(project, tmp_path, schema, "stg_netflix_www_titles")
        out = result.stdout + result.stderr
        assert result.returncode != 0, out
        assert "staging: unexpected runtime: 7h36" in out, out
    finally:
        drop_schema(schema)


def test_an_incomplete_newest_imdb_run_fails_the_build(tmp_path):
    """R1 (IMDb): a run I3, newer than I2, loaded imdb_title_basics only. The
    build must fail loudly and must not stage I3 next to I2. Kept out of the normal fixtures."""
    project = _copy_project(tmp_path)
    fixtures = project / "seeds" / "fixtures"
    i3 = "2026-12-02 10:00:00 UTC"
    with (fixtures / "imdb_title_basics.csv").open("a", encoding="utf-8") as f:
        f.write(
            f"tt9000006,movie,Night Ferry,Night Ferry,0,2026,,95,Drama,I3,title.basics.tsv,{i3}\n"
        )  # noqa: E501
    with (fixtures / "load_manifest.csv").open("a", encoding="utf-8") as f:
        f.write(f'I3,imdb_title_basics,loaded,"{{""filter_set"": ""fixture-set-4""}}",{i3}\n')
    schema = f"s102_imdbrun_{uuid.uuid4().hex[:8]}"
    try:
        result = _fixture_build(project, tmp_path, schema, f"+{BASICS} +{AKAS}")
        out = result.stdout + result.stderr
        assert result.returncode != 0, out
        assert re.search(r"FAIL \d+\s+assert_imdb_newest_run_complete", out), out
        # The staging models after the failed test were skipped, not built from a mixed run.
        assert re.search(rf"SKIP relation \S*\.{BASICS}", out), out
        tables = {r[0] for r in trino(f"SHOW TABLES FROM iceberg.{schema}")}
        assert BASICS not in tables and AKAS not in tables, tables
    finally:
        drop_schema(schema)


def test_the_akas_one_load_and_grain_tests_can_fail(tmp_path):
    """The akas grain test groups by (title_id, ordering), because staging
    holds exactly one load, which exactly_one_value checks. With the run filter removed and an
    older I1 copy of an I2 key in the fixture, both tests must fail."""
    project = _copy_project(tmp_path)
    _replace_once(
        project / "models" / "staging" / "stg_imdb_title_akas.sql",
        "where _load_id = {{ imdb_newest_run_load_id('imdb_title_akas') }}",
        "where true",
    )
    with (project / "seeds" / "fixtures" / "imdb_title_akas.csv").open("a", encoding="utf-8") as f:
        f.write("tt9000002,1,Luces del Puerto,ES,es,imdbDisplay,,0,I1,title.akas.tsv,"
                "2026-11-01 10:00:00 UTC\n")  # fmt: skip
    schema = f"s102_akas_{uuid.uuid4().hex[:8]}"
    try:
        result = _fixture_build(project, tmp_path, schema, AKAS)
        out = result.stdout + result.stderr
        assert result.returncode != 0, out
        assert re.search(r"FAIL 1\s+exactly_one_value_stg_imdb_title_akas__load_id", out), out
        grain = r"FAIL 1\s+unique_combination_stg_imdb_title_akas_title_id__ordering"
        assert re.search(grain, out), out
    finally:
        drop_schema(schema)


def test_a_www_file_name_without_a_period_fails_the_build(tmp_path):
    """R6a: if the period regex finds no period in a What We Watched file
    name, the build fails; no period is guessed. A new load whose file name has no period must
    fail the source test and leave the model unbuilt."""
    project = _copy_project(tmp_path)
    with (project / "seeds" / "fixtures" / "netflix_www.csv").open("a", encoding="utf-8") as f:
        f.write("Movies,7,,Made Up Film,Yes,2026-01-05,1000,1:30,500,,W4,"
                "What_We_Watched_report.tsv,2026-12-02 10:00:00 UTC\n")  # fmt: skip
    schema = f"s102_period_{uuid.uuid4().hex[:8]}"
    try:
        result = _fixture_build(project, tmp_path, schema, "source:raw.netflix_www+")
        out = result.stdout + result.stderr
        assert result.returncode != 0, out
        assert re.search(r"FAIL 1\s+source_matches_regex_raw_netflix_www__source_file", out), out
        assert re.search(r"SKIP relation \S*\.stg_netflix_www_titles", out), out
        tables = {r[0] for r in trino(f"SHOW TABLES FROM iceberg.{schema}")}
        assert "stg_netflix_www_titles" not in tables, tables
    finally:
        drop_schema(schema)


def test_a_malformed_csv_quote_fails_the_build(tmp_path):
    """R2: a Top 10 value that starts with a quote but is not a well-formed
    CSV quoted field (here "abc"" : an odd quote before the end) fails the source test and the
    countries model is not built."""
    project = _copy_project(tmp_path)
    seed = project / "seeds" / "fixtures" / "netflix_top10_countries.csv"
    with seed.open("a", encoding="utf-8") as f:
        f.write('Japan,JP,2026-11-29,TV,2,"""abc""""",N/A,1,L1,all-weeks-countries.tsv,'
                "2026-11-24 10:00:00 UTC\n")  # fmt: skip
    schema = f"s102_quote_{uuid.uuid4().hex[:8]}"
    try:
        result = _fixture_build(project, tmp_path, schema, "source:raw.netflix_top10_countries+")
        out = result.stdout + result.stderr
        assert result.returncode != 0, out
        test = r"source_well_formed_csv_quotes_raw_netflix_top10_countries_show_title"
        assert re.search(rf"FAIL 1\s+{test}", out), out
        assert re.search(r"SKIP relation \S*\.stg_netflix_top10_countries", out), out
        tables = {r[0] for r in trino(f"SHOW TABLES FROM iceberg.{schema}")}
        assert "stg_netflix_top10_countries" not in tables, tables
    finally:
        drop_schema(schema)


IMDB_FIXTURE_ROWS = {
    "imdb_title_basics": "tt9000007,movie,Made Up Run,Made Up Run,0,2026,,90,Drama,{lid},"
    "title.basics.tsv,{at}",
    "imdb_title_episode": "tt9000008,tt9000001,3,1,{lid},title.episode.tsv,{at}",
    "imdb_title_ratings": "tt9000007,7.0,100,{lid},title.ratings.tsv,{at}",
    "imdb_title_akas": "tt9000007,1,Made Up Run,US,,,,0,{lid},title.akas.tsv,{at}",
}
IMDB_MODELS = {t: "stg_" + t for t in IMDB_FIXTURE_ROWS}


def _add_imdb_run(project, sid, at, loads, reused=None):
    """Append one IMDb run to a fixture copy: raw rows and a `loaded` manifest row for each table
    in `loads` (table -> load_id), and a `reused` manifest row (no raw rows) for each table in
    `reused` (table -> the existing load_id it points to)."""
    fixtures = project / "seeds" / "fixtures"
    with (fixtures / "load_manifest.csv").open("a", encoding="utf-8") as m:
        for table, lid in loads.items():
            with (fixtures / f"{table}.csv").open("a", encoding="utf-8") as f:
                f.write(IMDB_FIXTURE_ROWS[table].format(lid=lid, at=at) + "\n")
            m.write(f'{lid},{table},loaded,"{{""filter_set"": ""{sid}""}}",{at}\n')
        for table, target in (reused or {}).items():
            derived = f'"{{""filter_set"": ""{sid}"", ""reuses"": ""{target}""}}"'
            m.write(f"{target}-reused-{sid},{table},reused,{derived},{at}\n")


def _staged_load_ids(schema):
    return {
        t: {r[0] for r in trino(f"SELECT DISTINCT _load_id FROM iceberg.{schema}.{m}")}
        for t, m in IMDB_MODELS.items()
    }


def test_a_run_with_an_unchanged_extract_stages_that_table_from_the_older_load(tmp_path):
    """IMDb run resolution: run I3 loads basics, episode and akas; its ratings
    extract was byte-identical to I2's, so the manifest has a `reused` row pointing to I2. The
    build must pass, with ratings from I2 and the other three tables from I3."""
    project = _copy_project(tmp_path)
    at = "2026-12-02 10:00:00 UTC"
    loads = {t: "I3" for t in IMDB_FIXTURE_ROWS if t != "imdb_title_ratings"}
    _add_imdb_run(project, "fixture-set-5", at, loads, reused={"imdb_title_ratings": "I2"})
    schema = f"s102b_reuse_{uuid.uuid4().hex[:8]}"
    try:
        result = _fixture_build(project, tmp_path, schema, "+" + " +".join(IMDB_MODELS.values()))
        assert result.returncode == 0, result.stdout + result.stderr
        assert _staged_load_ids(schema) == {
            "imdb_title_basics": {"I3"},
            "imdb_title_episode": {"I3"},
            "imdb_title_ratings": {"I2"},
            "imdb_title_akas": {"I3"},
        }
    finally:
        drop_schema(schema)


def test_an_older_run_completed_after_a_newer_one_is_not_staged(tmp_path):
    """Runs are ordered by when they started. Run I3 starts Dec 2 and loads
    basics only; run I4 starts Dec 3 and loads all four; then I3's other three tables are loaded
    on Dec 4 (finishing it last). I4 must stay the staged run."""
    project = _copy_project(tmp_path)
    _add_imdb_run(project, "fixture-set-5", "2026-12-02 10:00:00 UTC", {"imdb_title_basics": "I3"})
    _add_imdb_run(project, "fixture-set-6", "2026-12-03 10:00:00 UTC",
                  {t: "I4" for t in IMDB_FIXTURE_ROWS})  # fmt: skip
    rest = {t: "I3" for t in IMDB_FIXTURE_ROWS if t != "imdb_title_basics"}
    _add_imdb_run(project, "fixture-set-5", "2026-12-04 10:00:00 UTC", rest)
    schema = f"s102b_order_{uuid.uuid4().hex[:8]}"
    try:
        result = _fixture_build(project, tmp_path, schema, "+" + " +".join(IMDB_MODELS.values()))
        assert result.returncode == 0, result.stdout + result.stderr
        assert _staged_load_ids(schema) == {t: {"I4"} for t in IMDB_FIXTURE_ROWS}
    finally:
        drop_schema(schema)


def test_a_run_naming_a_retired_load_fails_the_build(tmp_path):
    """IMDb run resolution: a reused row pointing to a load retention removed (its rows are gone)
    must fail the build, not stage an empty table. Ingest refuses to write such a row; this is
    the dbt-side check for a manifest that has one anyway."""
    project = _copy_project(tmp_path)
    loads = {t: "I3" for t in IMDB_FIXTURE_ROWS if t != "imdb_title_ratings"}
    _add_imdb_run(project, "fixture-set-5", "2026-12-02 10:00:00 UTC", loads,
                  reused={"imdb_title_ratings": "I1"})  # fmt: skip
    with (project / "seeds" / "fixtures" / "load_retired.csv").open("a", encoding="utf-8") as f:
        f.write("I1,2026-12-02 09:00:00 UTC,imdb retention\n")
    schema = f"s102b_retired_{uuid.uuid4().hex[:8]}"
    try:
        result = _fixture_build(project, tmp_path, schema, "+" + " +".join(IMDB_MODELS.values()))
        out = result.stdout + result.stderr
        assert result.returncode != 0, out
        assert re.search(r"FAIL \d+\s+assert_imdb_newest_run_complete", out), out
        assert re.search(r"SKIP relation \S*\.stg_imdb_title_ratings", out), out
    finally:
        drop_schema(schema)
