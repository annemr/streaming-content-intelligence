"""What We Watched .xlsx to TSV (both files are kept and hashed).

The conversion is generic and keeps every non-empty row of every sheet, preamble and footnotes
included, with its sheet name and Excel row number, so nothing is interpreted here. Picking the
header row, splitting "English // original" titles and typing the values is staging's job.
Layout seen in the seven reports: data in
columns B to G, header row with "Title" in column B, one sheet (2023 H1) or two sheets.

Output columns: sheet_name, sheet_row, col_a .. col_h (Excel columns A to H). Cell values:
str as is, int as decimal digits, datetime as ISO date (or ISO datetime if it has a time),
empty cell as an empty string. Anything else (float, bool, a ninth column, a tab or newline in
a cell, or a cell that is exactly \\N, which Hive TEXTFILE would read as NULL) fails loudly.
The output is deterministic: the same .xlsx and openpyxl version give the same bytes.
"""

import hashlib
import re
import zipfile
from datetime import datetime
from pathlib import Path

import openpyxl

N_COLS = 8
COLUMNS = ["sheet_name", "sheet_row"] + [f"col_{c}" for c in "abcdefgh"]
HEADER = "\t".join(COLUMNS)


# Identifies the conversion code: this module plus the openpyxl version. Part of the derived
# folder name, so a change to either converts again instead of reusing an old TSV.
CONVERTER_ID = hashlib.sha256(
    Path(__file__).read_bytes() + openpyxl.__version__.encode()
).hexdigest()[:12]
_SHEET_XML = re.compile(r"xl/worksheets/sheet\d+\.xml")
_FORMULA = re.compile(rb"<f[\s>/]")


class ConversionError(Exception):
    pass


def check_no_formulas(xlsx: Path) -> None:
    """With data_only=True openpyxl returns a formula's cached value, or None when the file has
    none, which would turn a value into an empty cell silently. The reports have no formulas
    (checked 2026-12-03); any formula fails loudly."""
    with zipfile.ZipFile(xlsx) as z:
        for name in z.namelist():
            if _SHEET_XML.fullmatch(name) and _FORMULA.search(z.read(name)):
                raise ConversionError(f"{xlsx.name}: {name} contains a formula")


def cell_text(value: object, where: str) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):  # bool is a subclass of int: check first
        raise ConversionError(f"{where}: boolean cell {value!r}")
    if isinstance(value, int):
        return str(value)
    if isinstance(value, datetime):
        if (value.hour, value.minute, value.second, value.microsecond) == (0, 0, 0, 0):
            return value.date().isoformat()
        return value.isoformat()
    if isinstance(value, str):
        if any(ch in value for ch in "\t\n\r"):
            raise ConversionError(f"{where}: tab or newline in {value!r}")
        if value == "\\N":
            raise ConversionError(f"{where}: cell is exactly \\N")
        return value
    raise ConversionError(f"{where}: unsupported cell type {type(value).__name__}: {value!r}")


def convert(xlsx: Path, out: Path) -> int:
    """Write the TSV. Returns the number of data rows written (header excluded)."""
    check_no_formulas(xlsx)
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    rows = 0
    try:
        with out.open("w", encoding="utf-8", newline="\n") as f:
            f.write(HEADER + "\n")
            for ws in wb.worksheets:
                if "\t" in ws.title or ws.title == "\\N":
                    raise ConversionError(f"{xlsx.name}: bad sheet name {ws.title!r}")
                # Read-only sheets stop at the dimension the file declares, which can be wrong;
                # without it every row in the sheet XML is read (openpyxl 3.1.5 _read_only.py,
                # _cells_by_row and reset_dimensions). Missing rows are filled, so the
                # enumerate() counter is the Excel row number.
                ws.reset_dimensions()
                for r, values in enumerate(ws.iter_rows(values_only=True), start=1):
                    if all(v is None or v == "" for v in values):
                        continue
                    extra = [v for v in values[N_COLS:] if v not in (None, "")]
                    if extra:
                        raise ConversionError(
                            f"{xlsx.name}/{ws.title} row {r}: values beyond column H"
                        )
                    cells = list(values[:N_COLS]) + [None] * (N_COLS - len(values[:N_COLS]))
                    texts = [
                        cell_text(v, f"{xlsx.name}/{ws.title} row {r} col {i + 1}")
                        for i, v in enumerate(cells)
                    ]
                    f.write("\t".join([ws.title, str(r), *texts]) + "\n")
                    rows += 1
    finally:
        wb.close()
    return rows
