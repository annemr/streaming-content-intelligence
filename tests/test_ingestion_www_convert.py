"""What We Watched .xlsx to TSV (ingestion/www_convert.py). The workbook is built here with
openpyxl in the same layout as the real reports (preamble, header in row 6, data from column
B); the expected TSV is written out by hand."""

import zipfile
from datetime import datetime

import openpyxl
import pytest

from ingestion.www_convert import HEADER, ConversionError, convert


def workbook(tmp_path, sheets: dict[str, dict[str, object]]):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, cells in sheets.items():
        ws = wb.create_sheet(title)
        for ref, value in cells.items():
            ws[ref] = value
    p = tmp_path / "r.xlsx"
    wb.save(p)
    return p


def test_keeps_every_non_empty_row_with_sheet_and_row_number(tmp_path):
    p = workbook(
        tmp_path,
        {
            "TV": {
                "B2": "What We Watched",
                "B6": "Title",
                "C6": "Available Globally?",
                "D6": "Release Date",
                "E6": "Hours Viewed",
                "B7": "Show A: Season 1 // Show A original",
                "C7": "Yes",
                "D7": datetime(2023, 3, 23),
                "E7": 812100000,
                "B9": "*footnote",
            },  # fmt: skip
            "Film": {"B6": "Title", "B7": "Film B", "D7": "2024-01-12", "G7": 100000},
        },
    )
    out = tmp_path / "r.tsv"
    assert convert(p, out) == 6
    expected = "\n".join(
        [
            HEADER,
            "TV\t2\t\tWhat We Watched\t\t\t\t\t\t",
            "TV\t6\t\tTitle\tAvailable Globally?\tRelease Date\tHours Viewed\t\t\t",
            "TV\t7\t\tShow A: Season 1 // Show A original\tYes\t2023-03-23\t812100000\t\t\t",
            "TV\t9\t\t*footnote\t\t\t\t\t\t",
            "Film\t6\t\tTitle\t\t\t\t\t\t",
            "Film\t7\t\tFilm B\t\t2024-01-12\t\t\t100000\t",
        ]
    )
    assert out.read_text(encoding="utf-8") == expected + "\n"


def test_header_has_ten_columns():
    assert HEADER.split("\t") == [
        "sheet_name", "sheet_row", "col_a", "col_b", "col_c", "col_d", "col_e", "col_f",
        "col_g", "col_h",
    ]  # fmt: skip


def test_same_input_gives_identical_bytes(tmp_path):
    p = workbook(tmp_path, {"S": {"B1": "x", "C1": 5}})
    convert(p, tmp_path / "1.tsv")
    convert(p, tmp_path / "2.tsv")
    assert (tmp_path / "1.tsv").read_bytes() == (tmp_path / "2.tsv").read_bytes()


@pytest.mark.parametrize(
    ("cells", "message"),
    [
        ({"B1": "a\tb"}, "tab or newline"),
        ({"B1": "a\nb"}, "tab or newline"),
        ({"B1": "\\N"}, r"exactly \\N"),
        ({"B1": 1.5}, "unsupported cell type float"),
        ({"B1": True}, "boolean"),
        ({"I1": "x"}, "beyond column H"),
    ],
)
def test_unexpected_cells_fail_loudly(tmp_path, cells, message):
    p = workbook(tmp_path, {"S": cells})
    with pytest.raises(ConversionError, match=message):
        convert(p, tmp_path / "o.tsv")


def test_a_formula_cell_fails_loudly(tmp_path):
    # With data_only=True a formula without a cached value reads as empty; refuse instead.
    p = workbook(tmp_path, {"S": {"B1": "x", "C1": "=1+1"}})
    with pytest.raises(ConversionError, match="contains a formula"):
        convert(p, tmp_path / "o.tsv")


def test_a_wrong_dimension_tag_does_not_drop_rows(tmp_path):
    p = workbook(tmp_path, {"S": {"B1": "a", "B2": "b", "B3": "c"}})
    # Rewrite the sheet's <dimension> to claim one row only, as a buggy writer might.
    src = zipfile.ZipFile(p)
    bad = tmp_path / "bad.xlsx"
    with zipfile.ZipFile(bad, "w") as out:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                assert b'<dimension ref="B1:B3" />' in data
                data = data.replace(b'<dimension ref="B1:B3" />', b'<dimension ref="B1:B1" />')
            out.writestr(item, data)
    assert convert(bad, tmp_path / "o.tsv") == 3
