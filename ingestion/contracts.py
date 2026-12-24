"""File-level data contracts checked before anything is loaded (schema, grain,
row-count range).

A breach raises ContractError and the run stops; nothing for that file reaches Trino. Checks:
- schema: exact header line, every data line has the header's number of tab-separated fields,
  no CR, no empty line, strict UTF-8;
- grain: the grain columns are unique per file. For the IMDb files the grain is checked as
  "strictly ascending" (string comparison, field by field), which is how IMDb sorts its files
  (checked on the 2026-12-03 extracts) and needs no memory; for the smaller Netflix files a
  set of 64-bit key hashes is kept;
- row count inside the source's [min_rows, max_rows];
- What We Watched only: the sheet layout (check_www_layout).

The returned row count is the pipeline's own count. The acceptance check compares the Iceberg
row counts with a count made outside the pipeline.
"""

import gzip
import hashlib
import re
from collections.abc import Iterator
from pathlib import Path


class ContractError(Exception):
    pass


def iter_lines(path: Path) -> Iterator[str]:
    """Lines without their trailing newline. Plain or .gz (by suffix). Strict UTF-8."""
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", errors="strict", newline="") as f:
        for line in f:
            yield line[:-1] if line.endswith("\n") else line


def _key_hash(key: tuple[str, ...]) -> int:
    return int.from_bytes(hashlib.blake2b("\t".join(key).encode(), digest_size=8).digest())


def check_tsv(
    path: Path,
    header: str,
    min_rows: int,
    max_rows: int,
    forbid_null_marker: bool = False,
    grain: tuple[str, ...] = (),
    grain_sorted: bool = False,
) -> int:
    """Validate a TSV file against its contract. Returns the number of data rows.

     forbid_null_marker: fail on a field that is exactly \\N. Hive TEXTFILE reads \\N as NULL,
    which is right for IMDb (its documented null
     marker) but would silently turn a Netflix value into NULL.
     grain: column names that must be unique per file; grain_sorted: check them as strictly
     ascending instead (constant memory, for files sorted by their grain).
    """
    lines = iter_lines(path)
    try:
        first = next(lines)
    except StopIteration:
        raise ContractError(f"{path.name}: empty file") from None
    except UnicodeDecodeError as exc:
        raise ContractError(f"{path.name}: not UTF-8 ({exc})") from None
    if first != header:
        raise ContractError(f"{path.name}: header {first!r} != contract {header!r}")
    cols = header.split("\t")
    n_fields = len(cols)
    gidx = [cols.index(g) for g in grain]
    seen: set[int] = set()
    prev: tuple[str, ...] | None = None
    rows = 0
    try:
        for lineno, line in enumerate(lines, start=2):
            if "\r" in line:
                raise ContractError(f"{path.name}:{lineno}: carriage return")
            if line == "":
                raise ContractError(f"{path.name}:{lineno}: empty line")
            fields = line.split("\t")
            if len(fields) != n_fields:
                raise ContractError(
                    f"{path.name}:{lineno}: {len(fields)} fields, header has {n_fields}"
                )
            if forbid_null_marker and "\\N" in fields:
                raise ContractError(f"{path.name}:{lineno}: a field is exactly \\N")
            if gidx:
                key = tuple(fields[i] for i in gidx)
                if grain_sorted:
                    if prev is not None and not key > prev:
                        raise ContractError(
                            f"{path.name}:{lineno}: grain {grain} not strictly ascending "
                            "(duplicate or unsorted)"
                        )
                    prev = key
                else:
                    h = _key_hash(key)
                    if h in seen:
                        raise ContractError(f"{path.name}:{lineno}: duplicate grain {grain}")
                    seen.add(h)
            rows += 1
    except UnicodeDecodeError as exc:
        raise ContractError(f"{path.name}: not UTF-8 ({exc})") from None
    if not min_rows <= rows <= max_rows:
        raise ContractError(
            f"{path.name}: {rows} data rows, contract range is [{min_rows}, {max_rows}]"
        )
    return rows


_DIGITS = re.compile(r"^[0-9]+$")


def check_www_layout(
    path: Path, layouts: list[list[str]], min_data_rows_per_sheet: int
) -> dict[str, int]:
    """Layout contract of a converted What We Watched TSV (www_convert.HEADER columns).

    Per sheet: exactly one header row, whose column B is "Title" and whose columns B onward
    equal one of `layouts`; every row after it is either a data row (title in column B and an
    integer "Hours Viewed" in column E) or a footnote (column B starts with "*" and every other
    column is empty); at least min_data_rows_per_sheet data rows. Rows before the header are the
    report's preamble and are not checked. Returns data rows per sheet.

    This is what lets imdb_filter.netflix_titles read titles from column B of data rows: if a
    future report moves a column, this fails instead of the report silently adding no titles.
    """
    lines = iter_lines(path)
    cols = next(lines).split("\t")
    i_sheet, i_b, i_e = cols.index("sheet_name"), cols.index("col_b"), cols.index("col_e")
    i_cells = [cols.index(f"col_{c}") for c in "abcdefgh"]
    state: dict[str, str] = {}  # sheet -> "preamble" | "data"
    data: dict[str, int] = {}
    for line in lines:
        f = line.split("\t")
        sheet = f[i_sheet]
        st = state.setdefault(sheet, "preamble")
        if f[i_b] == "Title":
            if st != "preamble":
                raise ContractError(f"{path.name}/{sheet}: a second header row")
            got = [f[i] for i in i_cells[1:]]
            while got and got[-1] == "":
                got.pop()
            if got not in layouts:
                raise ContractError(f"{path.name}/{sheet}: header {got} is not a known layout")
            state[sheet] = "data"
            data[sheet] = 0
            continue
        if st == "preamble":
            continue
        if f[i_b] and _DIGITS.match(f[i_e]):
            data[sheet] += 1
        elif f[i_b].startswith("*") and all(f[i] == "" for i in i_cells if i != i_b):
            pass
        else:
            raise ContractError(
                f"{path.name}/{sheet}: a row after the header is neither data nor a footnote"
            )
    if not state:
        raise ContractError(f"{path.name}: no sheets")
    for sheet, st in state.items():
        if st != "data":
            raise ContractError(f"{path.name}/{sheet}: no header row with 'Title' in column B")
        if data[sheet] < min_data_rows_per_sheet:
            raise ContractError(
                f"{path.name}/{sheet}: {data[sheet]} data rows < {min_data_rows_per_sheet}"
            )
    return data
