"""Dev sample selection (devsample/build.py), on made-up titles."""

import re
from pathlib import Path

import pytest

from devsample.build import golden_shows, in_hash_sample, select, unquote


def test_hash_sample_is_deterministic_and_about_three_percent():
    keys = [f"top10\x1fmade-up show {i}" for i in range(100_000)]
    first = [in_hash_sample(k) for k in keys]
    assert first == [in_hash_sample(k) for k in keys]
    assert 2_700 <= sum(first) <= 3_300


def test_golden_shows_always_kept_and_must_exist():
    shows = {f"show {i}" for i in range(200)}
    top, _w = select(shows, {}, set(), {"show 7", "show 8"})
    assert {"show 7", "show 8"} <= top
    with pytest.raises(SystemExit):
        select(shows, {}, set(), {"not a staged show"})


def test_linked_www_titles_follow_their_top10_family():
    shows = {f"show {i}" for i in range(400)}
    links = {s: {s + " (WWW)"} for s in shows}
    www = {s + " (WWW)" for s in shows} | {"unlinked one"}
    top, w = select(shows, links, www, set())
    assert top  # 400 shows at 3%: an empty sample would be a fault
    assert w - {"unlinked one"} == {s + " (WWW)" for s in top}


def test_golden_shows_file_gives_show_titles():
    # 50 rows per golden set; several rows can share a show title, so the set can be smaller.
    got = golden_shows()
    assert 0 < len(got) <= 100
    assert "Fien en Teun Gaan Kamperen" in got  # golden row G01


def test_unquote_sql_is_the_dbt_macro():
    """The raw filter must unquote show titles exactly as staging does (dbt macro unquote_csv)."""
    macro = Path("dbt/macros/staging.sql").read_text(encoding="utf-8")
    body = re.search(r"macro unquote_csv\(col\) -%}(.*?){%- endmacro", macro, re.S).group(1)
    norm = lambda x: " ".join(x.split())  # noqa: E731
    assert norm(body.replace("{{ col }}", "r.show_title")) == norm(unquote("r.show_title"))
