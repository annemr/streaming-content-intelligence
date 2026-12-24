"""Downloader and landing zone (ingestion/download.py, ingestion/landing.py). No network: curl
is replaced by a fake that writes the body and headers a real server could send."""

import hashlib
import subprocess

import pytest

from ingestion import config, download
from ingestion.config import Source
from ingestion.landing import landed_files


def test_content_length_is_read_from_the_last_response_after_redirects():
    headers = (
        "HTTP/1.1 302 Found\r\nLocation: https://x/y\r\nContent-Length: 0\r\n\r\n"
        "HTTP/2 200\r\ncontent-type: text/plain\r\ncontent-length: 931542\r\n\r\n"
    )
    assert download.content_length(headers) == 931542
    assert download.content_length("HTTP/2 200\r\nconnection: close\r\n\r\n") is None


def fake_curl(body: bytes, header_lines: str, returncode: int = 0, stderr: str = ""):
    def run(cmd, capture_output, text):
        assert "--retry" not in cmd  # one request per file per run
        assert cmd[cmd.index("--user-agent") + 1].startswith("streaming-content-intelligence")
        out = cmd[cmd.index("--output") + 1]
        hdr = cmd[cmd.index("--dump-header") + 1]
        with open(out, "wb") as f:
            f.write(body)
        with open(hdr, "w") as f:
            f.write(header_lines)
        return subprocess.CompletedProcess(cmd, returncode, "", stderr)

    return run


UA = "streaming-content-intelligence/0.1 (test)"


def test_short_body_is_an_error(tmp_path, monkeypatch):
    # The 2026-12-03 failure: Content-Length 931542, connection closed after 133852 bytes.
    monkeypatch.setattr(
        download.subprocess, "run",
        fake_curl(b"x" * 133852, "HTTP/1.1 200 OK\r\nContent-Length: 931542\r\n\r\n"),
    )  # fmt: skip
    with pytest.raises(download.DownloadError, match="got 133852 bytes, Content-Length says"):
        download._fetch("https://example.invalid/f.tsv", UA, tmp_path / "f.tsv")


def test_curl_failure_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(
        download.subprocess, "run",
        fake_curl(b"", "", returncode=22, stderr="The requested URL returned error: 403"),
    )  # fmt: skip
    with pytest.raises(download.DownloadError, match="curl exit 22: .*403"):
        download._fetch("https://example.invalid/f.tsv", UA, tmp_path / "f.tsv")


def source(tmp_path, monkeypatch, urls=("https://example.invalid/data/f.tsv",)) -> Source:
    monkeypatch.setattr(config, "RAW", tmp_path / "raw")
    return Source("s", "https://example.invalid", tuple(urls), "*.tsv", "tsv", "h", 0, 10)


def test_whole_body_lands_once_then_identical_download_is_discarded(tmp_path, monkeypatch):
    src = source(tmp_path, monkeypatch)
    body = b"h\n1\n"
    monkeypatch.setattr(
        download.subprocess, "run", fake_curl(body, "HTTP/2 200\r\ncontent-length: 4\r\n\r\n")
    )
    assert download.download_source(src, UA, "20260101T000000Z") == []
    assert download.download_source(src, UA, "20260102T000000Z") == []
    files = landed_files(src)
    assert [f.path.relative_to(src.landing_dir).as_posix() for f in files] == [
        "download/20260101T000000Z/f.tsv"
    ]
    assert files[0].sha256 == hashlib.sha256(body).hexdigest()
    assert not list(src.landing_dir.glob(".partial-*"))


def test_refused_request_is_reported_and_lands_nothing(tmp_path, monkeypatch):
    src = source(tmp_path, monkeypatch)
    monkeypatch.setattr(
        download.subprocess, "run", fake_curl(b"", "", returncode=22, stderr="error: 403")
    )
    errors = download.download_source(src, UA, "20260101T000000Z")
    assert len(errors) == 1 and "Not retried" in errors[0] and "by hand" in errors[0]
    assert landed_files(src) == []


def test_files_added_by_hand_are_picked_up_and_partials_ignored(tmp_path, monkeypatch):
    src = source(tmp_path, monkeypatch)
    (src.landing_dir / "manual").mkdir(parents=True)
    (src.landing_dir / "manual" / "mine.tsv").write_text("h\n")
    (src.landing_dir / ".partial-x.tsv").write_text("h\n")
    (src.landing_dir / "notes.txt").write_text("not a tsv")
    assert [f.path.name for f in landed_files(src)] == ["mine.tsv"]
