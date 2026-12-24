"""Offline checks on the dbt staging files (part of make check)."""

import re
from pathlib import Path

import yaml

DBT = Path(__file__).resolve().parents[1] / "dbt"


def _macro_regex() -> str:
    text = (DBT / "macros" / "staging.sql").read_text(encoding="utf-8")
    m = re.search(r"{% macro www_period_regex\(\) -%}\s*(\S+)\s*{%- endmacro %}", text)
    assert m, "www_period_regex() macro not found"
    return m.group(1)


def _source_test_regex() -> str:
    sources = yaml.safe_load((DBT / "models" / "staging" / "_sources.yml").read_text())
    (raw,) = [s for s in sources["sources"] if s["name"] == "raw"]
    (www,) = [t for t in raw["tables"] if t["name"] == "netflix_www"]
    (col,) = [c for c in www["columns"] if c["name"] == "_source_file"]
    (test,) = [t for t in col["data_tests"] if isinstance(t, dict) and "matches_regex" in t]
    return test["matches_regex"]["arguments"]["pattern"]


def test_the_www_period_regex_is_the_same_in_the_model_and_the_source_test():
    """R6a: the source test must reject exactly the file names the model cannot parse, so the
    two copies of the pattern must not drift apart."""
    assert _source_test_regex() == _macro_regex()


def test_the_period_regex_handles_a_re_download_suffix_and_rejects_a_name_without_period():
    pattern = re.compile(_macro_regex())
    m = pattern.search("What_We_Watched_A_Netflix_Engagement_Report_2025Jul-Dec__6_.tsv")
    assert m and m.groups() == ("2025", "Jul-Dec")
    assert pattern.search("What_We_Watched_report.tsv") is None
