"""Upload a file byte-for-byte to Garage (S3 API) with curl's SigV4 signing.

Same method as tests/integration/helpers.py (s3_get): curl --aws-sigv4 "aws:amz:garage:s3",
Garage published on 127.0.0.1:3900 (compose.yaml), credentials from .env. No new dependency.
"""

import subprocess
from pathlib import Path

from ingestion.config import ROOT

ENDPOINT = "http://127.0.0.1:3900"
BUCKET = "warehouse"


def _env() -> dict[str, str]:
    env = {}
    for line in (ROOT / ".env").read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            env[k] = v
    return env


def _curl(*args: str) -> subprocess.CompletedProcess:
    """curl with SigV4. The credentials go to curl on stdin as a config file (`-K -`, a
    `user = "key:secret"` line), not on the command line, where `ps` would show them."""
    env = _env()
    config = f'user = "{env["GARAGE_DEFAULT_ACCESS_KEY"]}:{env["GARAGE_DEFAULT_SECRET_KEY"]}"\n'
    return subprocess.run(
        ["curl", "-sS", "--fail", "-K", "-", "--aws-sigv4", "aws:amz:garage:s3", *args],
        input=config.encode(),
        capture_output=True,
        check=True,
    )


def put(local: Path, key: str) -> str:
    """Upload local to s3://warehouse/<key>; returns that URI. Overwrites (idempotent)."""
    _curl("-T", str(local), f"{ENDPOINT}/{BUCKET}/{key}")
    return f"s3://{BUCKET}/{key}"


def size(key: str) -> int:
    """Content-Length of an object (HEAD), to confirm the upload is whole."""
    out = _curl("--head", f"{ENDPOINT}/{BUCKET}/{key}").stdout.decode("latin-1")
    for line in out.splitlines():
        k, _, v = line.partition(":")
        if k.strip().lower() == "content-length":
            return int(v.strip())
    raise RuntimeError(f"no Content-Length for {key}")


def delete(key: str) -> None:
    """Delete s3://warehouse/<key> (used only by the guard test to remove its probe file)."""
    _curl("-X", "DELETE", f"{ENDPOINT}/{BUCKET}/{key}")
