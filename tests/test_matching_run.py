"""matching/run.py pure helpers (no Trino): the Top 10 to What We Watched link, the link-year rule
(a Top 10 title takes the year evidence of its one linked WWW title) and the TSV
value guard. Made-up titles; expected values written by hand from the docstrings."""

import pytest

from matching.engine import top10_title, www_title
from matching.run import netflix_key, to_text, with_linked_years, www_link


def _top(show, season=None, ctype="film"):
    return (netflix_key("top10", show, season, ctype), top10_title(show, season, ctype, 2026), {})


def _www(english, years=frozenset(), original=None):
    nt = www_title(english, original, frozenset({"film"}), frozenset(years), 2026)
    return (netflix_key("www", english, original, ""), nt, {})


WWW = {
    "Harbor Lights",
    "Quiet Coast: Season 2",
    "Dawn (1978)",
    "Dawn (2004)",
    "Hunter (2011): Season 2",
    "His and Hers",
    "Rock-a-Bye",
    "Rock a Bye",
}


@pytest.mark.parametrize(
    ("top", "expected"),
    [
        (_top("Harbor Lights"), ("exact", ["Harbor Lights"])),
        (_top("Quiet Coast", "Quiet Coast: Season 2", "tv"), ("exact", ["Quiet Coast: Season 2"])),
        (_top("Dawn"), ("year_suffixed", ["Dawn (1978)", "Dawn (2004)"])),
        (_top("Hunter", "Hunter: Season 2", "tv"), ("year_suffixed", ["Hunter (2011): Season 2"])),
        (_top("HIS & HERS"), ("normalized", ["His and Hers"])),
        (_top("ROCK A BYE"), ("normalized_multiple", ["Rock a Bye", "Rock-a-Bye"])),
        (_top("Nowhere"), ("none", [])),
    ],
)
def test_www_link(top, expected):
    assert www_link([top], WWW)[top[0]] == expected


def test_linked_years_come_from_the_one_linked_title_only():
    one, many, none_ = _top("Harbor Lights"), _top("Dawn"), _top("Nowhere")
    netflix = [
        one, many, none_,
        _www("Harbor Lights", {2025}),
        _www("Dawn (1978)", {1999}), _www("Dawn (2004)"),
    ]  # fmt: skip
    links = www_link([one, many, none_], {nt.title_a for _k, nt, _m in netflix[3:]})
    out = {k: nt for k, nt, _m in with_linked_years(netflix, links)}
    assert out[one[0]].release_years == frozenset({2025})
    assert out[many[0]].release_years == frozenset()  # two linked WWW titles: no evidence
    assert out[none_[0]].release_years == frozenset()


def test_linked_year_suffix_counts_as_evidence():
    top = _top("Dawn")
    netflix = [top, _www("Dawn (2004)")]
    links = www_link([top], {"Dawn (2004)"})
    out = {k: nt for k, nt, _m in with_linked_years(netflix, links)}
    assert out[top[0]].release_years == frozenset({2004})
    assert out[top[0]].year_suffix is None  # soft evidence only, never the hard suffix filter


@pytest.mark.parametrize("value", ["a\tb", "a\nb", "a\rb", "\\N"])
def test_to_text_refuses_values_the_tsv_cannot_hold(value):
    with pytest.raises(SystemExit, match="cannot be written"):
        to_text(value)


def test_to_text():
    assert [to_text(v) for v in (None, True, False, 3, 0.85, "x")] == [
        "\\N", "true", "false", "3", "0.85", "x",
    ]  # fmt: skip


def test_top10_takes_the_original_title_of_its_one_linked_pair():
    top, top2 = _top("On Top"), _top("Two Ways")
    netflix = [
        top, top2,
        _www("On Top", original="Ve Tren"),
        _www("Two Ways", original="Dos Caminos"), _www("Two Ways", original="Deux Voies"),
    ]  # fmt: skip
    links = www_link([top, top2], {"On Top", "Two Ways"})
    out = {k: nt for k, nt, _m in with_linked_years(netflix, links)}
    assert out[top[0]].original_titles == ("Ve Tren",)
    assert out[top2[0]].original_titles == ()  # two originals for one English title: none


def test_top10_gets_the_age_check_when_any_linked_pair_has_a_differing_original():
    top, top2, top3 = _top("Two Ways"), _top("One Way"), _top("No Way")
    netflix = [
        top, top2, top3,
        _www("Two Ways", original="Dos Caminos"), _www("Two Ways", original="Deux Voies"),
        _www("One Way", original="One Way"), _www("One Way", original="Un Camino"),
        _www("No Way"),
    ]  # fmt: skip
    links = www_link([top, top2, top3], {"Two Ways", "One Way", "No Way"})
    out = {k: nt for k, nt, _m in with_linked_years(netflix, links)}
    assert out[top[0]].differing_original and out[top[0]].original_titles == ()
    assert out[top2[0]].differing_original
    assert not out[top3[0]].differing_original


def _schemas(env_extra: dict) -> list[str]:
    import os
    import subprocess
    import sys
    from pathlib import Path

    env = {k: v for k, v in os.environ.items() if not k.startswith("SIP_MATCHING_")} | env_extra
    out = subprocess.run(
        [sys.executable, "-c", "import matching.run as r; print(r.A); print(r.OUT_SCHEMA)"],
        cwd=Path(__file__).resolve().parent.parent,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return out.stdout.split()


def test_matcher_schemas_default_to_analytics_and_matching():
    assert _schemas({}) == ["iceberg.analytics", "iceberg.matching"]


def test_matcher_schemas_come_from_the_environment():
    env = {"SIP_MATCHING_INPUT_SCHEMA": "pin_build", "SIP_MATCHING_OUTPUT_SCHEMA": "pin_matching"}
    assert _schemas(env) == ["iceberg.pin_build", "iceberg.pin_matching"]


def test_matcher_schema_names_must_be_plain_identifiers():
    import subprocess

    import pytest

    with pytest.raises(subprocess.CalledProcessError):
        _schemas({"SIP_MATCHING_OUTPUT_SCHEMA": "matching; drop table x"})
