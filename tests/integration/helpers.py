"""Helpers for the integration tests: Trino CLI, psql and S3 GET, all through the running stack."""

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def _env() -> dict[str, str]:
    env = {}
    for line in (ROOT / ".env").read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            env[k] = v
    return env


def _compose(*args: str, stdin: str | None = None) -> str:
    out = subprocess.run(
        ["docker", "compose", "-f", str(ROOT / "compose.yaml"), *args],
        input=stdin,
        capture_output=True,
        text=True,
        check=True,
    )
    return out.stdout


def trino(sql: str) -> list[list[str]]:
    """Run one statement through the Trino CLI inside the container; return CSV rows."""
    out = _compose("exec", "-T", "trino", "trino", "--output-format=CSV_UNQUOTED", "--execute", sql)
    return [line.split(",") for line in out.splitlines() if line]


def trino_tsv(sql: str) -> list[list[str]]:
    """As trino(), but tab-separated, for values that contain commas (none may contain a tab)."""
    out = _compose("exec", "-T", "trino", "trino", "--output-format=TSV", "--execute", sql)
    return [line.split("\t") for line in out.splitlines() if line]


def psql(sql: str, db: str = "iceberg_catalog") -> list[str]:
    env = _env()
    out = _compose(
        "exec", "-T", "postgres", "psql", "-U", env["POSTGRES_USER"], "-d", db,
        "-At", "-c", sql,
    )  # fmt: skip
    return out.splitlines()


def s3_get(path: str) -> bytes:
    env = _env()
    out = subprocess.run(
        [
            "curl", "-sS", "--fail", "--aws-sigv4", "aws:amz:garage:s3",
            "--user", f"{env['GARAGE_DEFAULT_ACCESS_KEY']}:{env['GARAGE_DEFAULT_SECRET_KEY']}",
            f"http://127.0.0.1:3900/{path}",
        ],
        capture_output=True,
        check=True,
    )  # fmt: skip
    return out.stdout


def iceberg_metadata(schema: str, table: str) -> dict:
    """Current Iceberg table metadata, read without Trino (Postgres location, Garage file)."""
    (location,) = psql(
        "SELECT metadata_location FROM iceberg_tables "
        f"WHERE table_namespace = '{schema}' AND table_name = '{table}'"
    )
    prefix = "s3://warehouse/"
    assert location.startswith(prefix), location
    return json.loads(s3_get("warehouse/" + location[len(prefix) :]))
