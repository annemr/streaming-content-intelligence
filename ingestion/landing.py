"""The landing zone: data/raw/<source>/ (git-ignored). Whatever matches a source's pattern
anywhere under its folder is picked up, whether the downloader or a person put it there."""

import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from ingestion.config import Source

CHUNK = 1 << 20
PARTIAL_PREFIX = ".partial-"
_DOWNLOAD_TS = re.compile(r"^\d{8}T\d{6}Z$")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()


@dataclass(frozen=True)
class LandedFile:
    source: str
    path: Path
    sha256: str
    size: int

    @property
    def landed_at(self) -> datetime:
        return landed_at(self.path)


def landed_at(path: Path) -> datetime:
    """When a file landed: the UTC time in its download folder name (download/<YYYYMMDDTHHMMSSZ>/),
    else (a file added by hand) its modification time. Orders versions of a source: files
    load in this order, so a later-landed file gets a later _loaded_at.
    Modification time orders files within one run only; a Top 10
    file older than what is already loaded is refused (pipeline.check_top10_history)."""
    parent = path.parent
    if parent.parent.name == "download" and _DOWNLOAD_TS.match(parent.name):
        return datetime.strptime(parent.name, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    return datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)


def landed_files(source: Source) -> list[LandedFile]:
    """Every landed file of a source, oldest landed first (landed_at, then path)."""
    root = source.landing_dir
    if not root.is_dir():
        return []
    files = sorted(
        (
            p
            for p in root.rglob(source.pattern)
            if p.is_file() and not p.name.startswith(PARTIAL_PREFIX)
        ),
        key=lambda p: (landed_at(p), str(p)),
    )
    return [LandedFile(source.name, p, sha256_file(p), p.stat().st_size) for p in files]
