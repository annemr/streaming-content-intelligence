"""Suffix strip and season parsing. Expected values written by hand from the
matching rules and table, not from the code's output."""

import pytest

from matching.keys import Season, parse_season, strip_suffixes


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Titanic (1997)", ("Titanic", 1997)),
        ("Beast (Tamil)", ("Beast", None)),
        ("Beast (Tamil) (2022)", ("Beast", 2022)),
        ("Zaininnouso (TBD)", ("Zaininnouso", None)),
        ("Hunter X Hunter (2011)", ("Hunter X Hunter", 2011)),
        ("Kalki 2898 AD (Hindi)", ("Kalki 2898 AD", None)),
        ("9", ("9", None)),
        ("Blade Runner 2049", ("Blade Runner 2049", None)),
        ("Say (Something) Else", ("Say (Something) Else", None)),
        ("1917 (2019)", ("1917", 2019)),
    ],
)
def test_strip_suffixes(title, expected):
    assert strip_suffixes(title) == expected


@pytest.mark.parametrize(
    ("show", "season", "expected"),
    [
        ("FUBAR", "FUBAR: Season 2", Season("FUBAR", 2)),
        ("Doctors", "Doctors: Limited Series", Season("Doctors", 1, limited=True)),
        ("Little Angel", "Little Angel: Volume 3", Season("Little Angel", 3, part=True)),
        ("Homicide", "Homicide: New York: Season 1", Season("Homicide: New York", 1)),
        ("Reba", "Reba: : Season 1", Season("Reba", 1)),
        ("Stranger Things", "Stranger Things 5", Season("Stranger Things", 5)),
        ("The Snow Girl", "The Snow Girl 1.", Season("The Snow Girl", 1)),
        ("Is It Cake?", "Is It Cake?: Is It Cake, Too?", Season("Is It Cake?", None)),
        ("Raw", "Raw: November 23, 2026", Season("Raw", None, episode_like=True)),
        ("Our Planet", "Our Planet: II", Season("Our Planet", None)),
        ("Some Show", "Another Name Entirely", Season(None, None)),
    ],
)
def test_parse_season(show, season, expected):
    assert parse_season(show, season) == expected


def _overrides(tmp_path, body: str):
    p = tmp_path / "o.tsv"
    p.write_text("netflix_source\ttitle_a\ttitle_b\tcontent_types\tdecision\n" + body)
    return p


def test_read_overrides(tmp_path):
    from matching.run import netflix_key, read_overrides

    p = _overrides(
        tmp_path,
        "top10\tHome\t\tfilm\ttt9\n"
        "top10\tFUBAR\tFUBAR: Season 2\ttv\tno_match\n"
        "www\tLa Boda\tBoda\t\ttt7\n",
    )
    assert read_overrides(p) == {
        netflix_key("top10", "Home", None, "film"): "tt9",
        netflix_key("top10", "FUBAR", "FUBAR: Season 2", "tv"): "no_match",
        netflix_key("www", "La Boda", "Boda", ""): "tt7",
    }
    assert read_overrides(tmp_path / "missing.tsv") == {}


@pytest.mark.parametrize(
    "body",
    [
        "top10\tHome\t\tfilm\tmaybe\n",
        "top10\tHome\t\tfilm\tnone\n",
        "top10\tHome\tfilm\ttt9\n",
        "imdb\tHome\t\tfilm\ttt9\n",
        "www\tLa Boda\tBoda\ttv\ttt7\n",
        "top10\tA\t\tfilm\ttt1\n" * 2,
    ],
)
def test_read_overrides_refuses_bad_lines(tmp_path, body):
    from matching.run import read_overrides

    with pytest.raises(SystemExit):
        read_overrides(_overrides(tmp_path, body))
