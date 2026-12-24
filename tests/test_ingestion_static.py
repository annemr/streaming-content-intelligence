"""Static guards for ingestion: licences, the landing catalog and the source
contracts. No stack, no network."""

import re
import subprocess
from pathlib import Path

import pytest

from ingestion.config import load_config
from ingestion.trino_load import ident, lit

ROOT = Path(__file__).resolve().parents[1]

# Raw IMDb and Netflix files, and anything under data/, are never committed.
FORBIDDEN = re.compile(r"(^|/)data/|\.tsv$|\.tsv\.gz$|\.xlsx$|\.xls$|\.csv\.gz$")


def forbidden(paths: list[str]) -> list[str]:
    return [p for p in paths if FORBIDDEN.search(p)]


def test_forbidden_pattern_catches_raw_files():
    # The check must be able to fail: these are the shapes a raw file would have.
    assert forbidden(
        [
            "data/raw/imdb_title_basics/download/x/title.basics.tsv.gz",
            "docs/measurements/load/all-weeks-global.tsv",
            "What_We_Watched.xlsx",
            "ingestion/sources.toml",
            "docs/measurements/load/09-independent-counts.txt",
        ]
    ) == [
        "data/raw/imdb_title_basics/download/x/title.basics.tsv.gz",
        "docs/measurements/load/all-weeks-global.tsv",
        "What_We_Watched.xlsx",
    ]


def test_no_raw_data_is_tracked_or_staged():
    tracked = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "--cached"], capture_output=True, text=True,
        check=True,
    ).stdout.splitlines()  # fmt: skip
    assert forbidden(tracked) == []


def test_data_folder_is_git_ignored():
    r = subprocess.run(
        ["git", "-C", str(ROOT), "check-ignore", "-q", "data/raw/x/title.basics.tsv.gz"],
        check=False,
    )
    assert r.returncode == 0


def test_landing_catalog_uses_the_file_metastore_on_garage_for_the_running_trino_version():
    props = dict(
        line.split("=", 1)
        for line in (ROOT / "infra/trino/etc/catalog/landing.properties").read_text().splitlines()
        if line and not line.startswith("#")
    )
    assert props["connector.name"] == "hive"
    assert props["hive.metastore"] == "file"
    # On Garage, not in the container; versioned by Trino release: a Trino upgrade
    # changes the image tag, this test then fails until the directory is moved with it.
    image = re.search(r"trinodb/trino:(\d+)@", (ROOT / "compose.yaml").read_text()).group(1)
    assert props["hive.metastore.catalog.dir"] == f"s3://warehouse/hive-metastore/trino-{image}/"
    assert "hive.metastore.version-compatibility" not in props  # never UNSAFE_ASSUME_...
    assert props["s3.aws-secret-key"] == "${ENV:GARAGE_DEFAULT_SECRET_KEY}"


def test_every_source_has_a_contract():
    ua, sources = load_config()
    assert "streaming-content-intelligence" in ua
    assert set(sources) == {
        "netflix_top10_global", "netflix_top10_countries", "netflix_www", "imdb_title_basics",
        "imdb_title_episode", "imdb_title_ratings", "imdb_title_akas",
    }  # fmt: skip
    for s in sources.values():
        assert s.urls and all(u.startswith("https://") for u in s.urls), s.name
        assert 0 < s.min_rows < s.max_rows, s.name
        assert s.grain, s.name  # every source declares its grain
        if s.header:
            assert set(s.grain) <= set(s.header.split("\t")), s.name
        if s.format != "xlsx":
            assert s.header and "\t" in s.header, s.name
        if s.name.startswith("imdb_"):
            assert 0 < s.extract_min_rows < s.extract_max_rows <= s.max_rows, s.name


def test_www_layout_contract_is_declared():
    _, sources = load_config()
    www = sources["netflix_www"]
    assert www.www_layouts and all(lay[0] == "Title" for lay in www.www_layouts)
    assert www.www_min_data_rows_per_sheet > 0


def test_www_has_all_seven_half_year_reports():
    _, sources = load_config()
    periods = [
        re.search(r"(20\d\d)(Jan-Jun|Jul-Dec)", u).group(0) for u in sources["netflix_www"].urls
    ]
    assert periods == [
        "2023Jan-Jun", "2023Jul-Dec", "2024Jan-Jun", "2024Jul-Dec", "2025Jan-Jun",
        "2025Jul-Dec", "2026Jan-Jun",
    ]  # fmt: skip


def test_sql_identifier_and_literal_quoting():
    assert ident("titleType") == "titletype"
    assert lit("O'Brien") == "'O''Brien'"
    for bad in ("a b", "x;drop", "1abc", 'a"b', "a-b"):
        with pytest.raises(ValueError):
            ident(bad)
