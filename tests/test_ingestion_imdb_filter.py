"""IMDb candidate filter (ingestion/imdb_filter.py). Every expected key set and kept
row is worked out by hand from the rules in the module docstring, on made-up titles."""

import gzip
import json

from ingestion.imdb_filter import (
    OUT_NAMES,
    Bitmap,
    netflix_titles,
    normalize,
    run_filter,
    split_www_title,
    title_keys,
)

HEADERS = {
    "basics": "tconst\ttitleType\tprimaryTitle\toriginalTitle\tisAdult\tstartYear\tendYear"
    "\truntimeMinutes\tgenres",
    "episode": "tconst\tparentTconst\tseasonNumber\tepisodeNumber",
    "ratings": "tconst\taverageRating\tnumVotes",
    "akas": "titleId\tordering\ttitle\tregion\tlanguage\ttypes\tattributes\tisOriginalTitle",
}


def test_normalize():
    assert normalize("Pacífico") == "pacifico"
    assert normalize("  Ginny & Georgia ") == "ginny and georgia"
    assert normalize('Ordinary Men: The "Forgotten" Holocaust') == (
        "ordinary men the forgotten holocaust"
    )
    assert normalize("ONE PIECE") == "one piece"
    assert normalize("오징어 게임") == "오징어 게임"
    assert normalize("snake_case-title") == "snake case title"


def test_title_keys_season_title():
    assert title_keys("The Night Agent: Season 1") == {
        "the night agent season 1",
        "the night agent season",
        "the night agent",
        "night agent season 1",
        "night agent season",
        "night agent",
    }


def test_title_keys_trailing_number_and_single_character():
    assert title_keys("Stranger Things 5") == {"stranger things 5", "stranger things"}
    assert title_keys("9") == {"9"}  # MIN_KEY_LEN is 1: a one-character title keeps its key
    assert title_keys("!!!") == set()  # nothing left after normalizing


def test_title_keys_dash_subtitle():
    # "show movie": the widened function-word key drops "the".
    assert title_keys("Show - The Movie") == {"show the movie", "show", "show movie"}


# Widened after the golden set: its misses' patterns, on made-up titles. Each
# pair must share a key, so the IMDb side is kept for the Netflix side.
def test_title_keys_language_and_year_suffix():
    assert {"beastly"} <= title_keys("Beastly (Tamil)")
    assert {"beastly"} <= title_keys("Beastly (Tamil) (2022)")
    assert {"oldfilm"} <= title_keys("Oldfilm (1997)")
    assert {"zainin"} <= title_keys("Zainin (TBD)")


def test_title_keys_letter_digit_boundary():
    assert {"robo 7", "robo"} <= title_keys("ROBO7")
    assert title_keys("ROBO7") & title_keys("Robo 7")
    assert {"robo7 zeta"} <= title_keys("ROBO7 ZETA")  # the unsplit key stays


def test_title_keys_connector_word():
    assert title_keys("Anna en Bas Gaan Fietsen") & title_keys("Anna & Bas gaan fietsen")
    assert {"anna bas gaan fietsen"} <= title_keys("Anna en Bas Gaan Fietsen")


def test_title_keys_function_words_differ():
    assert title_keys("My Sister is up on the Roof") & title_keys("My Sister Above in the Roof")
    assert {"my sister roof"} <= title_keys("My Sister is up on the Roof")


def test_title_keys_function_word_key_needs_two_words():
    # "of" dropped from "Out of" leaves one word: no such key.
    assert title_keys("Out of") == {"out of"}
    assert title_keys("Tales of Earth") == {"tales of earth", "tales earth"}


def test_split_www_title():
    assert split_www_title("Squid Game: Season 2 // 오징어 게임: 시즌 2") == [
        "Squid Game: Season 2",
        "오징어 게임: 시즌 2",
    ]
    assert split_www_title("Leave the World Behind") == ["Leave the World Behind"]


def test_bitmap():
    b = Bitmap()
    for i in (0, 7, 8, 40_000_001):
        b.add(i)
    assert 7 in b and 40_000_001 in b and 1 not in b and 10**12 not in b
    assert len(b) == 4


def gz(path, header: str, rows: list[str]):
    path.write_bytes(gzip.compress(("\n".join([header, *rows]) + "\n").encode("utf-8")))
    return path


def fixture(tmp_path):
    top10 = tmp_path / "global.tsv"
    top10.write_text(
        "week\tcategory\tweekly_rank\tshow_title\tseason_title\n"
        "2026-01-04\tTV (English)\t1\tThe Night Agent\tThe Night Agent: Season 1\n"
        "2026-01-04\tFilms (English)\t1\tPacífico\tN/A\n"
        "2026-01-04\tFilms (English)\t2\tNo Such Film\tN/A",
        encoding="utf-8",
    )
    www = tmp_path / "www.tsv"
    www.write_text(
        "sheet_name\tsheet_row\tcol_a\tcol_b\tcol_c\tcol_d\tcol_e\tcol_f\tcol_g\tcol_h\n"
        "Film\t6\t\tTitle\tAvailable Globally?\tRelease Date\tHours Viewed\t\t\t\n"
        "Film\t7\t\tBlue Mountain // Montaña Azul\tNo\t\t100000\t\t\t\n"
        "Film\t9\t\t*footnote Pacífico\t\t\t\t\t\t\n",
        encoding="utf-8",
    )
    b = "\\N"
    paths = {
        "basics": gz(tmp_path / "title.basics.tsv.gz", HEADERS["basics"], [
            f"tt0000001\ttvSeries\tThe Night Agent\tThe Night Agent\t0\t2023\t{b}\t{b}\tAction",
            f"tt0000002\ttvEpisode\tPilot\tPilot\t0\t2023\t{b}\t50\tAction",
            f"tt0000003\tmovie\tPacifico\tPacífico\t0\t2025\t{b}\t100\tDrama",
            f"tt0000004\tshort\tPacifico\tPacifico\t0\t1999\t{b}\t10\tShort",
            f"tt0000005\tmovie\tAzul\tAzul\t0\t2020\t{b}\t90\tDrama",
            f"tt0000006\tmovie\tUnrelated\tUnrelated\t0\t2020\t{b}\t90\tDrama",
            f"tt0000007\ttvEpisode\tOther Pilot\tOther Pilot\t0\t2020\t{b}\t50\tDrama",
            f"tt0000008\ttvMovie\tFootnote Pacifico\tFootnote Pacifico\t0\t2020\t{b}\t90\t{b}",
        ]),
        "episode": gz(tmp_path / "title.episode.tsv.gz", HEADERS["episode"], [
            "tt0000002\ttt0000001\t1\t1",
            "tt0000007\ttt0000006\t1\t1",
        ]),
        "ratings": gz(tmp_path / "title.ratings.tsv.gz", HEADERS["ratings"], [
            "tt0000001\t7.5\t100", "tt0000002\t7.0\t10", "tt0000004\t5.0\t3",
            "tt0000006\t6.0\t50",
        ]),
        "akas": gz(tmp_path / "title.akas.tsv.gz", HEADERS["akas"], [
            f"tt0000005\t1\tBlue Mountain\tUS\t{b}\t{b}\t{b}\t0",
            f"tt0000005\t2\tAzul\t{b}\t{b}\toriginal\t{b}\t1",
            f"tt0000004\t1\tSomething\tUS\t{b}\t{b}\t{b}\t0",
        ]),
    }  # fmt: skip
    return top10, www, paths


def kept(out_dir, key):
    lines = (out_dir / OUT_NAMES[key]).read_text(encoding="utf-8").split("\n")
    assert lines[0] == HEADERS[key] and lines[-1] == ""
    return [line.split("\t")[0] for line in lines[1:-1]]


def test_run_filter_keeps_candidates_episodes_ratings_and_akas(tmp_path):
    top10, www, paths = fixture(tmp_path)
    nt = netflix_titles([top10], [www])
    out = tmp_path / "out"
    res = run_filter(paths, HEADERS, nt, out)
    # 1: series matches "The Night Agent"; 2: its episode; 3: movie matches "Pacífico"
    # (accent dropped); 5: matches through its aka "Blue Mountain". Not kept: 4 (short, a type
    # that is not kept), 6 (no title match), 7 (episode of a series that was not kept),
    # 8 (the WWW footnote row is not a data row, so "Footnote Pacifico" is no Netflix title).
    assert kept(out, "basics") == ["tt0000001", "tt0000002", "tt0000003", "tt0000005"]
    assert kept(out, "episode") == ["tt0000002"]
    assert kept(out, "ratings") == ["tt0000001", "tt0000002"]
    assert kept(out, "akas") == ["tt0000005", "tt0000005"]
    assert res.raw_rows == {"basics": 8, "episode": 2, "ratings": 4, "akas": 3}
    assert res.rows == {"basics": 4, "episode": 1, "ratings": 2, "akas": 2}
    assert not (tmp_path / "out.partial").exists()


def test_kept_lines_are_copied_byte_for_byte(tmp_path):
    top10, www, paths = fixture(tmp_path)
    run_filter(paths, HEADERS, netflix_titles([top10], [www]), tmp_path / "out")
    raw = gzip.decompress(paths["basics"].read_bytes()).decode().split("\n")
    out = (tmp_path / "out" / OUT_NAMES["basics"]).read_text(encoding="utf-8").split("\n")
    assert out[3] == raw[3]  # the Pacífico movie line, accent and \N included


def test_candidate_stats_count_zero_candidate_titles(tmp_path):
    top10, www, paths = fixture(tmp_path)
    res = run_filter(paths, HEADERS, netflix_titles([top10], [www]), tmp_path / "out")
    fam = res.stats["families"]
    # Top 10 show titles: The Night Agent (1 candidate), Pacífico (1), No Such Film (0).
    assert fam["top10_show_title"]["netflix_titles"] == 3
    assert fam["top10_show_title"]["zero_candidate_titles"] == ["No Such Film"]
    assert fam["top10_show_title"]["histogram"]["1"] == 2
    assert fam["top10_season_title"]["netflix_titles"] == 1
    assert fam["www_title"]["netflix_titles"] == 1
    assert fam["www_title"]["zero_candidates"] == 0
    stats = json.loads((tmp_path / "out" / "filter_stats.json").read_text())
    assert stats["kept_titles_by_key"] == 3  # tt1, tt3, tt5
    assert stats["kept_episodes"] == 1


def test_a_short_line_in_the_first_pass_is_a_contract_breach(tmp_path):
    import pytest

    from ingestion.contracts import ContractError

    top10, www, paths = fixture(tmp_path)
    gz(paths["basics"], HEADERS["basics"], ["tt0000001\ttvSeries\tThe Night Agent"])
    with pytest.raises(ContractError, match="3 fields, header has 9"):
        run_filter(paths, HEADERS, netflix_titles([top10], [www]), tmp_path / "out")


def test_set_id_changes_with_inputs_and_headers():
    from ingestion.imdb_filter import set_id

    base = set_id({"basics": "a"}, ["n1", "n2"], HEADERS)
    assert base == set_id({"basics": "a"}, ["n2", "n1"], HEADERS)  # order of Netflix files
    assert base != set_id({"basics": "b"}, ["n1", "n2"], HEADERS)
    assert base != set_id({"basics": "a"}, ["n1"], HEADERS)
    assert base != set_id({"basics": "a"}, ["n1", "n2"], {**HEADERS, "ratings": "x"})


def test_stats_are_complete_before_the_folder_gets_its_final_name(tmp_path):
    # A later run reuses a finished folder and reads raw_rows from it, so they must be written
    # before the rename, not after (a crash in between broke every rerun).
    top10, www, paths = fixture(tmp_path)
    run_filter(paths, HEADERS, netflix_titles([top10], [www]), tmp_path / "out", {"x": 1})
    stats = json.loads((tmp_path / "out" / "filter_stats.json").read_text())
    assert stats["raw_rows"] == {"basics": 8, "episode": 2, "ratings": 4, "akas": 3}
    assert stats["extract_rows"] == {"basics": 4, "episode": 1, "ratings": 2, "akas": 2}
    assert stats["inputs"] == {"x": 1}
