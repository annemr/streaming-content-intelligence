"""Download each source URL once into the landing zone.

Rules: one plain GET per file per run, with an honest user agent naming the
project, and no retries. A refused request is reported, never worked around; the user then adds the
file by hand under data/raw/<source>/ and `ingest` picks it up. A downloaded file whose sha256
equals a file already landed for that source is discarded, so repeat downloads land nothing.
"""

import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

from ingestion.config import Source
from ingestion.landing import PARTIAL_PREFIX, landed_files, sha256_file

TIMEOUT_S = 600


class DownloadError(Exception):
    pass


def content_length(headers: str) -> int | None:
    """Content-Length of the LAST response in a curl --dump-header file (after redirects)."""
    blocks = [b for b in headers.replace("\r\n", "\n").split("\n\n") if b.strip()]
    if not blocks:
        return None
    for line in blocks[-1].splitlines():
        k, _, v = line.partition(":")
        if k.strip().lower() == "content-length":
            return int(v.strip())
    return None


def _fetch(url: str, user_agent: str, dest: Path) -> str:
    """One GET with curl, written to dest. Returns the sha256. Raises DownloadError on an HTTP
    error, a network error or a short body.

    curl, not urllib: on 2026-12-03 Netflix's server sent Content-Length 931542 and closed the
    connection after about 134 KB; urllib's read() returned end-of-file without an error, so a
    truncated file looked complete. curl
    exits 18 on a short transfer, and the size is also checked against Content-Length here.
    No --retry: one request per file per run."""
    hdr = dest.with_name(dest.name + ".headers")
    cmd = [
        "curl", "--fail", "--silent", "--show-error", "--location", "--proto", "=https",
        "--max-time", str(TIMEOUT_S), "--user-agent", user_agent,
        "--dump-header", str(hdr), "--output", str(dest), url,
    ]  # fmt: skip
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise DownloadError(f"curl exit {proc.returncode}: {proc.stderr.strip()}")
        expected = content_length(hdr.read_text(encoding="latin-1"))
    finally:
        hdr.unlink(missing_ok=True)
    size = dest.stat().st_size
    if expected is not None and size != expected:
        raise DownloadError(f"got {size} bytes, Content-Length says {expected}")
    return sha256_file(dest)


def download_source(source: Source, user_agent: str, run_ts: str) -> list[str]:
    """Download every URL of one source. Returns error messages (empty if all succeeded)."""
    errors: list[str] = []
    known = {f.sha256 for f in landed_files(source)}
    source.landing_dir.mkdir(parents=True, exist_ok=True)
    for url in source.urls:
        name = Path(unquote(urlparse(url).path)).name
        tmp = source.landing_dir / f"{PARTIAL_PREFIX}{name}"
        try:
            digest = _fetch(url, user_agent, tmp)
        except (DownloadError, OSError) as exc:
            tmp.unlink(missing_ok=True)
            errors.append(
                f"{source.name}: GET {url} failed ({exc}). Not retried. Add the file by hand "
                f"under {source.landing_dir}/."
            )
            continue
        if digest in known:
            tmp.unlink()
            print(f"{source.name}: {name} unchanged (sha256 {digest[:12]}), nothing landed")
            continue
        dest_dir = source.landing_dir / "download" / run_ts
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / name
        shutil.move(tmp, dest)
        known.add(digest)
        print(f"{source.name}: landed {dest.relative_to(source.landing_dir.parent.parent)} "
              f"sha256 {digest[:12]}")  # fmt: skip
    return errors


def download(sources: dict[str, Source], user_agent: str, names: list[str]) -> int:
    run_ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    errors: list[str] = []
    for name in names:
        errors += download_source(sources[name], user_agent, run_ts)
    for e in errors:
        print(f"ERROR: {e}", file=sys.stderr)
    return 1 if errors else 0
