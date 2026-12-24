"""Source definitions (ingestion/sources.toml) and repo paths."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES_FILE = Path(__file__).resolve().parent / "sources.toml"
DATA = ROOT / "data"
RAW = DATA / "raw"
DERIVED = DATA / "derived"


@dataclass(frozen=True)
class Source:
    name: str
    page: str
    urls: tuple[str, ...]
    pattern: str
    format: str  # "tsv", "tsv.gz" or "xlsx"
    header: str
    min_rows: int
    max_rows: int
    # IMDb only: row-count range of the filtered extract that is loaded into Trino.
    extract_min_rows: int | None = None
    extract_max_rows: int | None = None
    # Columns that are unique per file. For What We Watched: the converted
    # TSV's (sheet_name, sheet_row). grain_sorted: the file is sorted by its grain (IMDb).
    grain: tuple[str, ...] = ()
    grain_sorted: bool = False
    # What We Watched only: allowed header rows (columns B onward) and data rows per sheet.
    www_layouts: tuple[tuple[str, ...], ...] = ()
    www_min_data_rows_per_sheet: int = 0

    @property
    def landing_dir(self) -> Path:
        return RAW / self.name


def load_config(path: Path = SOURCES_FILE) -> tuple[str, dict[str, Source]]:
    """Return (user_agent, sources by name)."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    sources = {
        name: Source(
            name=name,
            page=s["page"],
            urls=tuple(s["urls"]),
            pattern=s["pattern"],
            format=s["format"],
            header=s["header"],
            min_rows=int(s["min_rows"]),
            max_rows=int(s["max_rows"]),
            extract_min_rows=s.get("extract_min_rows"),
            extract_max_rows=s.get("extract_max_rows"),
            grain=tuple(s["grain"]),
            grain_sorted=bool(s.get("grain_sorted", False)),
            www_layouts=tuple(tuple(x) for x in s.get("www_layouts", [])),
            www_min_data_rows_per_sheet=int(s.get("www_min_data_rows_per_sheet", 0)),
        )
        for name, s in data["sources"].items()
    }
    return data["user_agent"], sources
