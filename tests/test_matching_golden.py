"""Golden scoring rules (matching/golden.py), on made-up IDs; expected values written by hand from
the acceptance measures: precision = correct / auto-matched, a `none` row matched is a
false match, and `pending` / `excluded` rows are left out."""

import pytest

from matching.golden import classify, print_totals, tally_by_set


def test_classify():
    assert classify("t1", "matched", None, "t1") == "correct"
    assert classify("t1", "matched", "vote_ratio", "t2") == "wrong"
    assert classify("t1", "ambiguous", "tie", None) == "missed:ambiguous:tie"
    assert classify("none", "matched", None, "t2") == "false_match"
    assert classify("none", "unmatched", "old_no_year", None) == "correct_unmatched"
    assert classify("excluded", "matched", None, "t2") == "excluded"
    assert classify("pending", "matched", None, "t2") == "pending"


def test_totals_leave_out_excluded_rows(capsys):
    print_totals({"correct": 3, "wrong": 1, "false_match": 1, "correct_unmatched": 2,
                  "missed:ambiguous:tie": 2, "excluded": 1})  # fmt: skip
    out = capsys.readouterr().out
    assert "precision (correct / auto-matched)\t3/5" in out
    assert "coverage (auto-matched / scored)\t5/9" in out
    assert "golden rows scored (pending and excluded left out)\t9" in out


def test_tallies_are_kept_per_set():
    got = tally_by_set([("G01", "correct"), ("H01", "wrong"), ("H02", "correct"),
                        ("G02", "correct")])  # fmt: skip
    assert got == {"G": {"correct": 2}, "H": {"wrong": 1, "correct": 1}}
    with pytest.raises(SystemExit):
        tally_by_set([("X01", "correct")])
