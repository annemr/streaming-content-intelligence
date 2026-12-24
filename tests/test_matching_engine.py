"""Matching rules, on made-up titles and made-up IDs (t1, t2, ...): no
IMDb values per title. Each expected result was written by hand from the matching rules."""

from dataclasses import replace

from matching.engine import ImdbTitle, decide, top10_title, www_title

P, ORIG, A = 0, 1, 2  # field ranks: primary, original, akas


def imdb(tconst, ttype, year, *titles, seasons=None, votes=None):
    return ImdbTitle(tconst, ttype, year, tuple(titles), seasons, votes)


def film(show, upper=2024, stale=False):
    return top10_title(show, None, "film", upper, stale=stale)


def test_exact_primary_film_matches_stage_1():
    d = decide(film("Hostage House"), [imdb("t1", "movie", 2021, ("Hostage House", P))])
    assert (d.status, d.tconst, d.stage, d.matched_field, d.score) == (
        "matched", "t1", 1, "primary", 0.90)  # fmt: skip


def test_year_suffix_rejects_the_other_remake():
    nt = film("Titanic (1997)")
    cands = [imdb("t1", "movie", 1997, ("Titanic", P)), imdb("t2", "movie", 1953, ("Titanic", P))]
    d = decide(nt, cands)
    # D1: the suffix strip belongs to stage 2, so this is a stage-2 match (score 0.85).
    assert (d.status, d.tconst, d.stage, d.score) == ("matched", "t1", 2, 0.85)


def test_suffixed_title_written_the_same_on_imdb_is_stage_1():
    d = decide(film("Beast (Tamil)"), [imdb("t1", "movie", 2022, ("Beast (Tamil)", A))])
    assert (d.status, d.tconst, d.stage) == ("matched", "t1", 1)


def test_www_english_title_ranks_before_original_title():
    # Both candidates carry the original title, so the original-title rank cannot decide.
    nt = www_title("On Top", "Ve Tren", frozenset({"film"}), frozenset(), 2024)
    cands = [
        imdb("t1", "movie", 2023, ("On Top", P), ("Ve Tren", A)),
        imdb("t2", "movie", 2023, ("Ve Tren", P)),
    ]
    d = decide(nt, cands)
    assert (d.status, d.tconst) == ("matched", "t1")


# K=10, set after the first golden set; an unrated candidate's votes are unknown.
def test_year_agreement_ranks_before_matched_field():
    nt = www_title("Mind State", None, frozenset({"film"}), frozenset({2017}), 2024)
    cands = [
        imdb("t1", "movie", 2016, ("Mind State", P)),
        imdb("t2", "movie", 2017, ("Three Others", P), ("Mind State", A)),
    ]
    d = decide(nt, cands)
    assert (d.status, d.tconst, d.matched_field) == ("matched", "t2", "akas")


def test_original_title_is_not_required():
    nt = www_title("On Top", "Ve Tren", frozenset({"film"}), frozenset(), 2024)
    d = decide(nt, [imdb("t1", "movie", 2020, ("On Top", P))])
    assert (d.status, d.tconst) == ("matched", "t1")


def test_matching_original_title_ranks_first_among_equals():
    nt = www_title("On Top", "Ve Tren", frozenset({"film"}), frozenset(), 2024)
    cands = [imdb("t1", "movie", 2020, ("On Top", P)),
             imdb("t2", "movie", 2023, ("On Top", P), ("Ve Tren", A))]  # fmt: skip
    assert decide(nt, cands).tconst == "t2"


def test_original_title_ranks_after_year_agreement():
    nt = www_title("On Top", "Ve Tren", frozenset({"film"}), frozenset({2020}), 2024)
    cands = [imdb("t1", "movie", 2020, ("On Top", P)),
             imdb("t2", "movie", 2023, ("On Top", P), ("Ve Tren", A))]  # fmt: skip
    assert decide(nt, cands).tconst == "t1"


def test_original_title_ranks_before_matched_field():
    nt = www_title("On Top", "Ve Tren", frozenset({"film"}), frozenset(), 2024)
    cands = [imdb("t1", "movie", 2020, ("On Top", P)),
             imdb("t2", "movie", 2023, ("Other", P), ("On Top", A), ("Ve Tren", A))]  # fmt: skip
    assert (decide(nt, cands).tconst, decide(nt, cands).matched_field) == ("t2", "akas")


def test_a_fuzzy_hit_on_the_original_title_does_not_rank():
    nt = www_title("On Top", "Ve Tren", frozenset({"film"}), frozenset(), 2024)
    cands = [imdb("t1", "movie", 2020, ("On Top", P), ("Ve of Tren", A)),  # stage 3 pair
             imdb("t2", "movie", 2021, ("On Top", P))]  # fmt: skip
    assert decide(nt, cands).status == "ambiguous"


def test_original_title_on_a_season_uses_the_series_part():
    nt = www_title("Quiet Coast: Season 2", "Costa Silenciosa: Temporada 2", frozenset({"tv"}),
                   frozenset(), 2025)  # fmt: skip
    cands = [imdb("t1", "tvSeries", 2022, ("Quiet Coast", P)),
             imdb("t2", "tvSeries", 2023, ("Quiet Coast", P), ("Costa Silenciosa", A))]  # fmt: skip
    assert decide(nt, cands).tconst == "t2"


def test_top10_original_title_comes_from_its_linked_www_title():
    nt = replace(film("On Top"), original_titles=("Ve Tren",))
    cands = [imdb("t1", "movie", 2020, ("On Top", P)),
             imdb("t2", "movie", 2023, ("On Top", P), ("Ve Tren", A))]  # fmt: skip
    assert decide(nt, cands).tconst == "t2"


# Age check: only a film whose WWW original title
# differs from its English title; never a TV title; a release year counts only within +-1.
def _vn(years=frozenset(), ctypes=frozenset({"film"})):
    return www_title("On Top", "Ve Tren", ctypes, years, 2024)


def test_old_match_without_year_evidence_goes_to_review():
    d = decide(_vn(), [imdb("t1", "movie", 2013, ("On Top", P))])
    assert (d.status, d.reason, d.tconst) == ("unmatched", "old_no_year", None)
    assert [c.tconst for c in d.candidates] == ["t1"]


def test_top10_film_takes_the_age_check_from_its_linked_original():
    nt = replace(film("On Top", upper=2024), differing_original=True)
    d = decide(nt, [imdb("t1", "movie", 2013, ("On Top", P))])
    assert (d.status, d.reason) == ("unmatched", "old_no_year")


def test_ten_years_before_is_not_old():
    d = decide(_vn(), [imdb("t1", "movie", 2014, ("On Top", P))])
    assert (d.status, d.tconst) == ("matched", "t1")


def test_no_original_title_means_no_age_check():
    d = decide(film("On Top", upper=2024), [imdb("t1", "movie", 1982, ("On Top", P))])
    assert (d.status, d.tconst) == ("matched", "t1")
    nt = www_title("On Top", "On Top", frozenset({"film"}), frozenset(), 2024)  # equal original
    assert decide(nt, [imdb("t1", "movie", 1982, ("On Top", P))]).status == "matched"


def test_a_tv_title_never_gets_the_age_check():
    nt = www_title("Quiet Coast", "Costa Silenciosa", frozenset({"tv"}), frozenset(), 2024)
    d = decide(nt, [imdb("t1", "tvSeries", 1990, ("Quiet Coast", P))])
    assert (d.status, d.tconst) == ("matched", "t1")
    d = decide(nt, [imdb("t1", "tvSpecial", 1990, ("Quiet Coast", P))])  # not a series type
    assert (d.status, d.tconst) == ("matched", "t1")


def test_unknown_type_gets_the_age_check_only_for_a_non_series_candidate():
    d = decide(_vn(ctypes=frozenset()), [imdb("t1", "movie", 1982, ("On Top", P))])
    assert (d.status, d.reason) == ("unmatched", "old_no_year")
    d = decide(_vn(ctypes=frozenset()), [imdb("t1", "tvSeries", 1982, ("On Top", P))])
    assert (d.status, d.tconst) == ("matched", "t1")


def test_a_title_typed_film_and_tv_gets_the_age_check_for_a_film_candidate():
    d = decide(_vn(ctypes=frozenset({"film", "tv"})), [imdb("t1", "movie", 1982, ("On Top", P))])
    assert (d.status, d.reason) == ("unmatched", "old_no_year")


def test_an_agreeing_release_year_exempts_an_old_match():
    d = decide(_vn(years=frozenset({1983})), [imdb("t1", "movie", 1982, ("On Top", P))])
    assert (d.status, d.tconst) == ("matched", "t1")


def test_a_release_year_that_disagrees_does_not_exempt():
    d = decide(_vn(years=frozenset({2023})), [imdb("t1", "movie", 1982, ("On Top", P))])
    assert (d.status, d.reason) == ("unmatched", "old_no_year")


def test_old_match_with_a_year_suffix_stays_matched():
    nt = replace(film("On Top (1982)", upper=2024), differing_original=True)
    d = decide(nt, [imdb("t1", "movie", 1982, ("On Top", P))])
    assert (d.status, d.tconst) == ("matched", "t1")


def test_old_rule_skips_a_candidate_with_no_start_year():
    d = decide(_vn(), [imdb("t1", "movie", None, ("On Top", P))])
    assert (d.status, d.tconst) == ("matched", "t1")


def test_old_rule_applies_to_a_vote_ratio_winner():
    nt = replace(film("Home", upper=2024), differing_original=True)
    cands = [imdb("t1", "movie", 2001, ("Home", P), votes=1000),
             imdb("t2", "movie", 2001, ("Home", P), votes=10)]  # fmt: skip
    d = decide(nt, cands)
    assert (d.status, d.reason) == ("unmatched", "old_no_year")


def _home(v1, v2, v3="absent"):
    cands = [imdb("t1", "movie", 2018, ("Home", P), votes=v1),
             imdb("t2", "movie", 2016, ("Home", P), votes=v2)]  # fmt: skip
    if v3 != "absent":
        cands.append(imdb("t3", "movie", 2015, ("Home", P), votes=v3))
    return decide(film("Home"), cands)


def test_votes_break_a_tie_at_ten_times():
    d = _home(1000, 100)
    assert (d.status, d.reason, d.tconst, d.score) == ("matched", "vote_ratio", "t1", 0.90)
    d = _home(50, 5000)
    assert (d.status, d.tconst) == ("matched", "t2")


def test_votes_under_ten_times_stay_a_tie():
    assert (_home(1000, 101).status, _home(1000, 101).reason) == ("ambiguous", "tie")


def test_votes_both_zero_stay_a_tie():
    assert _home(0, 0).status == "ambiguous"


def test_a_missing_rating_is_unknown_and_keeps_the_tie():
    assert (_home(1000, None).status, _home(1000, None).reason) == ("ambiguous", "tie")
    assert _home(None, 1000).status == "ambiguous"
    assert _home(None, None).status == "ambiguous"


def test_votes_compare_the_top_two_of_a_three_way_tie():
    assert (_home(1000, 90, 80).status, _home(1000, 90, 80).tconst) == ("matched", "t1")
    assert _home(1000, 90, 120).status == "ambiguous"


def test_an_unrated_third_candidate_keeps_the_tie():
    assert _home(1000, 90, None).status == "ambiguous"


def test_two_remakes_without_year_evidence_are_a_tie():
    cands = [imdb("t1", "movie", 2015, ("Home", P)), imdb("t2", "movie", 2009, ("Home", P))]
    d = decide(film("Home"), cands)
    assert (d.status, d.reason, d.tconst) == ("ambiguous", "tie", None)
    assert {c.tconst for c in d.candidates} == {"t1", "t2"}


def test_wrong_type_only_is_a_conflict():
    d = decide(film("Valeria"), [imdb("t1", "tvSeries", 2020, ("Valeria", P))])
    assert (d.status, d.reason) == ("unmatched", "type_or_year_conflict")


def test_start_year_after_first_chart_year_is_rejected():
    d = decide(film("Hero", upper=2021), [imdb("t1", "movie", 2023, ("Hero", P))])
    assert (d.status, d.reason) == ("unmatched", "type_or_year_conflict")


def test_exact_beats_normalized():
    cands = [
        imdb("t1", "movie", 2020, ("Fast and Furious", P)),
        imdb("t2", "movie", 2020, ("Fast & Furious", P)),
    ]
    d = decide(film("Fast & Furious"), cands)
    assert (d.status, d.tconst, d.stage) == ("matched", "t2", 1)


def test_primary_title_beats_akas_title():
    cands = [
        imdb("t1", "movie", 2010, ("Other", P), ("Sir", A)),
        imdb("t2", "movie", 2018, ("Sir", P)),
    ]
    d = decide(film("Sir"), cands)
    assert (d.tconst, d.matched_field) == ("t2", "primary")


def test_normalized_only_matches_stage_2():
    nt = top10_title("HIS & HERS", "HIS & HERS: Limited Series", "tv", 2026)
    d = decide(nt, [imdb("t1", "tvMiniSeries", 2026, ("His & Hers", P))])
    assert (d.status, d.tconst, d.stage, d.score) == ("matched", "t1", 2, 0.85)


def test_fuzzy_never_auto_accepts():
    nt = film("The Hitman's Bodyguard: Director's Cut")
    d = decide(nt, [imdb("t1", "movie", 2017, ("The Hitman's Bodyguard", P))])
    assert (d.status, d.reason, d.tconst) == ("unmatched", "fuzzy_only", None)
    assert d.candidates[0].tconst == "t1" and d.candidates[0].stage == 3
    assert d.candidates[0].score < 0.80


def test_season_found_in_imdb_is_flagged_true():
    nt = top10_title("FUBAR", "FUBAR: Season 2", "tv", 2025)
    d = decide(nt, [imdb("t1", "tvSeries", 2023, ("FUBAR", P), seasons=frozenset({1, 2}))])
    assert (d.status, d.tconst, d.season_number, d.season_in_imdb) == ("matched", "t1", 2, True)


def test_season_missing_in_imdb_is_flagged_not_rejected():
    nt = top10_title("FUBAR", "FUBAR: Season 2", "tv", 2025)
    d = decide(nt, [imdb("t1", "tvSeries", 2023, ("FUBAR", P), seasons=frozenset({1}))])
    assert (d.status, d.tconst, d.season_in_imdb) == ("matched", "t1", False)


def test_stale_title_is_unmatched_imdb_stale():
    d = decide(film("New Film", stale=True), [imdb("t1", "movie", 2024, ("New Film", P))])
    assert (d.status, d.reason, d.tconst) == ("unmatched", "imdb_stale", None)


def test_unparsed_season_goes_to_review():
    nt = top10_title("Some Show", "Another Name Entirely", "tv", 2024)
    d = decide(nt, [imdb("t1", "tvSeries", 2020, ("Some Show", P))])
    assert (d.status, d.reason) == ("unmatched", "unparsed_season")


def test_no_candidate():
    d = decide(film("Nothing Like It"), [])
    assert (d.status, d.reason) == ("unmatched", "no_candidate")


def test_override_wins():
    d = decide(film("Home"), [imdb("t1", "movie", 2015, ("Home", P))], override="t9")
    assert (d.status, d.tconst, d.stage, d.score) == ("matched", "t9", 0, 1.00)
    d = decide(film("Home"), [imdb("t1", "movie", 2015, ("Home", P))], override="no_match")
    assert (d.status, d.reason, d.tconst) == ("unmatched", "reviewed_no_match", None)


def test_primary_type_beats_extra_type():
    cands = [
        imdb("t1", "tvSpecial", 2020, ("Mortality", P)),
        imdb("t2", "movie", 2020, ("Mortality", P)),
    ]
    d = decide(film("Mortality"), cands)
    assert d.tconst == "t2"


def test_parsed_series_beats_show_title():
    nt = top10_title("Homicide", "Homicide: New York: Season 1", "tv", 2024)
    cands = [
        imdb("t1", "tvSeries", 2017, ("Homicide", P)),
        imdb("t2", "tvSeries", 2024, ("Homicide: New York", P)),
    ]
    assert decide(nt, cands).tconst == "t2"


def test_release_year_breaks_a_tie_softly():
    nt = www_title("Anna", None, frozenset({"film"}), frozenset({2019}), 2024)
    cands = [imdb("t1", "movie", 1995, ("Anna", P)), imdb("t2", "movie", 2019, ("Anna", P))]
    d = decide(nt, cands)
    assert (d.status, d.tconst, d.score) == ("matched", "t2", 0.95)


def test_release_year_is_not_a_hard_filter():
    nt = www_title("Anna", None, frozenset({"film"}), frozenset({2019}), 2024)
    d = decide(nt, [imdb("t1", "movie", 1995, ("Anna", P))])
    assert (d.status, d.tconst, d.score) == ("matched", "t1", 0.90)


def test_unknown_content_type_allows_both_film_and_tv_types():
    nt = www_title("Mystery", None, frozenset(), frozenset(), 2023)
    d = decide(nt, [imdb("t1", "tvMiniSeries", 2020, ("Mystery", P))])
    assert (d.status, d.tconst) == ("matched", "t1")


def test_www_original_title_matches():
    nt = www_title("The Wedding Planner Thing", "La Boda", frozenset({"film"}), frozenset(), 2023)
    d = decide(nt, [imdb("t1", "movie", 2021, ("La Boda", ORIG))])
    assert (d.status, d.tconst, d.stage, d.matched_field) == ("matched", "t1", 1, "original")


def test_www_season_title_uses_series_part():
    nt = www_title("Valeria: Season 4", None, frozenset({"tv"}), frozenset(), 2025)
    d = decide(nt, [imdb("t1", "tvSeries", 2020, ("Valeria", P), seasons=frozenset({1, 2, 3, 4}))])
    assert (d.status, d.tconst, d.season_number, d.season_in_imdb) == ("matched", "t1", 4, True)


def test_an_override_is_exempt_from_the_old_rule():
    d = decide(_vn(), [imdb("t1", "movie", 1982, ("On Top", P))], override="t1")
    assert (d.status, d.tconst, d.stage) == ("matched", "t1", 0)


# Chosen for precision.
def test_an_accent_only_original_still_counts_as_different_for_the_age_check():
    nt = www_title("Amelie", "Amélie", frozenset({"film"}), frozenset(), 2024)
    assert nt.original_titles == ()  # equal after normalize(): no ranking signal
    d = decide(nt, [imdb("t1", "movie", 2001, ("Amelie", P))])
    assert (d.status, d.reason) == ("unmatched", "old_no_year")


def test_every_release_year_must_agree_to_exempt():
    d = decide(_vn(years=frozenset({1983, 2023})), [imdb("t1", "movie", 1982, ("On Top", P))])
    assert (d.status, d.reason) == ("unmatched", "old_no_year")


def test_eleven_years_with_a_disagreeing_release_year_is_old_and_ten_is_not():
    d = decide(_vn(years=frozenset({2020})), [imdb("t1", "movie", 2013, ("On Top", P))])
    assert d.reason == "old_no_year"
    d = decide(_vn(years=frozenset({2020})), [imdb("t1", "movie", 2014, ("On Top", P))])
    assert (d.status, d.tconst) == ("matched", "t1")
