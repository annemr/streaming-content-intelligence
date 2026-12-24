"""File contracts (ingestion/contracts.py). Expected counts are counted by hand from the
fixtures written here, not taken from running the code."""

import gzip

import pytest

from ingestion.contracts import ContractError, check_tsv, check_www_layout

H = "a\tb\tc"


def write(tmp_path, text: str, name: str = "f.tsv"):
    p = tmp_path / name
    if name.endswith(".gz"):
        p.write_bytes(gzip.compress(text.encode("utf-8")))
    else:
        p.write_bytes(text.encode("utf-8"))
    return p


def test_counts_data_rows_with_and_without_a_final_newline(tmp_path):
    assert check_tsv(write(tmp_path, f"{H}\n1\t2\t3\n4\t5\t6"), H, 0, 10) == 2
    assert check_tsv(write(tmp_path, f"{H}\n1\t2\t3\n4\t5\t6\n"), H, 0, 10) == 2


def test_reads_gzip(tmp_path):
    assert check_tsv(write(tmp_path, f"{H}\n1\t2\t3\n", "f.tsv.gz"), H, 1, 1) == 1


def test_quotes_and_empty_fields_are_data_not_errors(tmp_path):
    p = write(tmp_path, f'{H}\n"x ""y"""\t\tN/A\n')
    assert check_tsv(p, H, 1, 1) == 1


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("a\tb\n1\t2\n", "header"),
        (f"{H}\n1\t2\n", "2 fields, header has 3"),
        (f"{H}\n1\t2\t3\t4\n", "4 fields, header has 3"),
        (f"{H}\n1\t2\t3\r\n", "carriage return"),
        (f"{H}\n1\t2\t3\n\n4\t5\t6\n", "empty line"),
        (f"{H}\n1\t2\t3\n\n", "empty line"),
        ("", "empty file"),
    ],
)
def test_breaches_fail_loudly(tmp_path, text, message):
    with pytest.raises(ContractError, match=message):
        check_tsv(write(tmp_path, text), H, 0, 10)


def test_row_count_outside_range_fails(tmp_path):
    p = write(tmp_path, f"{H}\n1\t2\t3\n4\t5\t6\n")
    assert check_tsv(p, H, 2, 2) == 2
    with pytest.raises(ContractError, match=r"2 data rows, contract range is \[3, 9\]"):
        check_tsv(p, H, 3, 9)
    with pytest.raises(ContractError, match=r"\[0, 1\]"):
        check_tsv(p, H, 0, 1)


def test_null_marker_is_rejected_only_when_asked(tmp_path):
    p = write(tmp_path, f"{H}\n1\t\\N\t3\n")
    assert check_tsv(p, H, 1, 1) == 1
    with pytest.raises(ContractError, match=r"exactly \\N"):
        check_tsv(p, H, 1, 1, forbid_null_marker=True)


def test_invalid_utf8_fails(tmp_path):
    p = tmp_path / "f.tsv"
    p.write_bytes(f"{H}\n1\t2\t".encode() + b"\xff\n")
    with pytest.raises(ContractError, match="not UTF-8"):
        check_tsv(p, H, 0, 10)


G = "k1\tk2\tv"


def test_grain_duplicate_fails_and_unique_passes(tmp_path):
    ok = write(tmp_path, f"{G}\na\t1\tx\na\t2\tx\nb\t1\tx\n")
    assert check_tsv(ok, G, 0, 10, grain=("k1", "k2")) == 3
    dup = write(tmp_path, f"{G}\na\t1\tx\nb\t1\tx\na\t1\ty\n", "d.tsv")
    with pytest.raises(ContractError, match=r"d.tsv:4: duplicate grain"):
        check_tsv(dup, G, 0, 10, grain=("k1", "k2"))


def test_sorted_grain_compares_strings_field_by_field(tmp_path):
    # IMDb order: titleId, then ordering as a string ("10" sorts before "2").
    ok = write(tmp_path, f"{G}\ntt1\t1\tx\ntt1\t10\tx\ntt1\t2\tx\ntt2\t1\tx\n")
    assert check_tsv(ok, G, 0, 10, grain=("k1", "k2"), grain_sorted=True) == 4
    dup = write(tmp_path, f"{G}\ntt1\t1\tx\ntt1\t1\tx\n", "d.tsv")
    with pytest.raises(ContractError, match="not strictly ascending"):
        check_tsv(dup, G, 0, 10, grain=("k1", "k2"), grain_sorted=True)
    unsorted = write(tmp_path, f"{G}\ntt2\t1\tx\ntt1\t1\tx\n", "u.tsv")
    with pytest.raises(ContractError, match="u.tsv:3: grain"):
        check_tsv(unsorted, G, 0, 10, grain=("k1", "k2"), grain_sorted=True)


WH = "sheet_name\tsheet_row\tcol_a\tcol_b\tcol_c\tcol_d\tcol_e\tcol_f\tcol_g\tcol_h"
LAYOUTS = [["Title", "Available Globally?", "Release Date", "Hours Viewed"]]


def www_rows(*rows: str) -> str:
    return "\n".join([WH, *rows]) + "\n"


HDR = "S\t6\t\tTitle\tAvailable Globally?\tRelease Date\tHours Viewed\t\t\t"


def test_www_layout_counts_data_rows_and_allows_preamble_and_footnotes(tmp_path):
    p = write(tmp_path, www_rows(
        "S\t2\t\tWhat We Watched\t\t\t\t\t\t", HDR,
        "S\t7\t\tShow A\tYes\t2023-01-05\t100\t\t\t",
        "S\t8\t\tShow B\tNo\t\t200\t\t\t",
        "S\t9\t\t*Footnote\t\t\t\t\t\t",
    ))  # fmt: skip
    assert check_www_layout(p, LAYOUTS, 2) == {"S": 2}


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        # hours moved out of column E: the title rows are no longer data rows
        ((HDR, "S\t7\t\tShow A\tYes\t2023-01-05\t\t100\t\t"), "neither data nor a footnote"),
        (("S\t6\t\tTitle\tAvailable Globally?\tHours Viewed\t\t\t\t",), "not a known layout"),
        (("S\t7\t\tShow A\tYes\t\t100\t\t\t",), "no header row"),
        ((HDR, HDR), "a second header row"),
        ((HDR, "S\t7\t\tShow A\tYes\t\t100\t\t\t"), "1 data rows < 2"),
        ((HDR, "S\t7\t\t*Note\tx\t\t\t\t\t"), "neither data nor a footnote"),
    ],
)
def test_www_layout_breaches(tmp_path, rows, message):
    with pytest.raises(ContractError, match=message):
        check_www_layout(write(tmp_path, www_rows(*rows)), LAYOUTS, 2)
