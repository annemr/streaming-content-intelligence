"""Load one TSV into iceberg.raw.<table> by write-audit-publish (it
was once an INSERT from the `landing` Hive catalog). Raw tables, the manifest and
retirement records are still created and written through Trino.

The pyarrow read keeps the semantics the Hive TEXTFILE path had (checked on this stack,
as probed): tab separator, header skipped, quotes and
backslashes kept as they are, \\N read as NULL, empty field read as '', last line without a
newline read. A backfill of every loaded file reproduced the published rows byte for byte.

trino client 0.340.0 (trino/dbapi.py): connect(host, port, user, catalog, schema,
max_attempts, request_timeout, ...); isolation_level defaults to AUTOCOMMIT. max_attempts=1 so a
statement is never sent twice.
"""

import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime

import trino

from ingestion import s3

RAW_SCHEMA = "iceberg.raw"
LANDING_SCHEMA = "landing.files"
MANIFEST = f"{RAW_SCHEMA}.load_manifest"
# Loads removed by IMDb retention: their manifest rows stay as history.
RETIRED = f"{RAW_SCHEMA}.load_retired"
META_COLUMNS = ["_load_id", "_source_file", "_file_sha256", "_loaded_at"]
_IDENT = re.compile(r"^[a-z_][a-z0-9_]*$")


def ident(name: str) -> str:
    n = name.lower()
    if not _IDENT.match(n):
        raise ValueError(f"unsafe identifier {name!r}")
    return n


def lit(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def ts_lit(t: datetime) -> str:
    if t.tzinfo is None:
        raise ValueError(f"naive datetime {t!r}: loaded_at must carry a time zone")
    return f"TIMESTAMP '{t.astimezone(UTC).strftime('%Y-%m-%d %H:%M:%S.%f')} UTC'"


class Trino:
    def __init__(self, session_properties: dict[str, str] | None = None) -> None:
        # Same variables the Makefile exports for dbt (TRINO_HOST / TRINO_PORT there).
        host = os.environ.get("DBT_TRINO_HOST", "127.0.0.1")
        port = int(os.environ.get("DBT_TRINO_PORT", "8080"))
        self.conn = trino.dbapi.connect(
            host=host, port=port, user="ingestion", source="sip-ingestion",
            max_attempts=1, request_timeout=900, session_properties=session_properties,
        )  # fmt: skip

    def q(self, sql: str) -> list[list]:
        cur = self.conn.cursor()
        try:
            cur.execute(sql)
            return cur.fetchall()
        finally:
            cur.close()


def ensure_schemas(t: Trino) -> None:
    t.q(f"CREATE SCHEMA IF NOT EXISTS {RAW_SCHEMA}")
    t.q(f"CREATE SCHEMA IF NOT EXISTS {LANDING_SCHEMA}")
    t.q(
        f"CREATE TABLE IF NOT EXISTS {MANIFEST} ("
        "load_id varchar, source varchar, kind varchar, file_name varchar, landed_path varchar,"
        " sha256 varchar, size_bytes bigint, row_count bigint, trino_row_count bigint,"
        " s3_location varchar, derived_from varchar, loaded_at timestamp(6) with time zone)"
    )
    t.q(
        f"CREATE TABLE IF NOT EXISTS {RETIRED} ("
        "load_id varchar, retired_at timestamp(6) with time zone, reason varchar)"
    )


def ensure_raw_table(t: Trino, table: str, columns: list[str]) -> None:
    cols = ", ".join(f"{ident(c)} varchar" for c in columns)
    meta = "_load_id varchar, _source_file varchar, _file_sha256 varchar, "
    meta += "_loaded_at timestamp(6) with time zone"
    t.q(f"CREATE TABLE IF NOT EXISTS {RAW_SCHEMA}.{ident(table)} ({cols}, {meta})")
    have = [r[0] for r in t.q(f"SHOW COLUMNS FROM {RAW_SCHEMA}.{ident(table)}")]
    want = [ident(c) for c in columns] + META_COLUMNS
    if have != want:
        raise RuntimeError(f"{RAW_SCHEMA}.{table} columns {have} != expected {want}")


def known_load_ids(t: Trino) -> set[str]:
    return {r[0] for r in t.q(f"SELECT load_id FROM {MANIFEST}")}


def retired_load_ids(t: Trino) -> set[str]:
    """Load_ids removed by make imdb-retention (their rows are gone; manifest rows stay)."""
    return {r[0] for r in t.q(f"SELECT DISTINCT load_id FROM {RETIRED}")}


def latest_loaded_rows(t: Trino, source: str) -> int | None:
    """Row count of the latest loaded file of a source (None if it has none)."""
    rows = t.q(
        f"SELECT row_count FROM {MANIFEST} WHERE source = {lit(source)} AND kind = 'loaded'"
        " ORDER BY loaded_at DESC, load_id DESC LIMIT 1"
    )
    return rows[0][0] if rows else None


def max_value(t: Trino, table: str, column: str) -> str | None:
    """max() of a varchar column over every load of a raw table."""
    return t.q(f"SELECT max({ident(column)}) FROM {RAW_SCHEMA}.{ident(table)}")[0][0]


def max_loaded_at(t: Trino) -> datetime | None:
    """Latest loaded_at in the manifest (None if empty); new loads must come after it."""
    return t.q(f"SELECT max(loaded_at) FROM {MANIFEST}")[0][0]


def check_manifest_grain(t: Trino) -> None:
    """The manifest's grain is load_id: one row per file."""
    n, d = t.q(f"SELECT count(*), count(DISTINCT load_id) FROM {MANIFEST}")[0]
    if n != d:
        raise RuntimeError(f"{MANIFEST}: {n} rows but {d} distinct load_ids")


@dataclass(frozen=True)
class ManifestRow:
    load_id: str
    source: str
    kind: str  # "loaded" (rows in iceberg.raw.<table>) or "landed_only" (file kept, not loaded)
    file_name: str
    landed_path: str
    sha256: str
    size_bytes: int
    row_count: int
    trino_row_count: int | None
    s3_location: str | None
    derived_from: str | None


def write_manifest(t: Trino, m: ManifestRow, loaded_at: datetime) -> None:
    def opt(v):
        return "NULL" if v is None else (str(v) if isinstance(v, int) else lit(v))

    t.q(
        f"INSERT INTO {MANIFEST} VALUES ({lit(m.load_id)}, {lit(m.source)}, {lit(m.kind)},"
        f" {lit(m.file_name)}, {lit(m.landed_path)}, {lit(m.sha256)}, {m.size_bytes},"
        f" {m.row_count}, {opt(m.trino_row_count)}, {opt(m.s3_location)},"
        f" {opt(m.derived_from)}, {ts_lit(loaded_at)})"
    )


def load_tsv(
    t: Trino,
    *,
    table: str,
    columns: list[str],
    local,
    load_id: str,
    landed_path: str,
    sha256: str,
    expected_rows: int,
    loaded_at: datetime,
) -> tuple[int, str]:
    """Write-audit-publish one validated TSV. Returns (rows counted in Iceberg for this
    load_id on main, s3 URI of the landing copy).

    1. pyiceberg replaces this load_id's rows on a fresh branch audit_<load_id> made from main,
       in chunks of wap.BATCH_ROWS rows.
    2. Trino audits the branch (ingestion/audit.py). A failure raises wap.AuditFailed: main is
       not moved, nothing is uploaded, no manifest row is written; the branch stays for
       inspection and the next run replaces it.
    3. main is fast-forwarded to the branch head and the branch is removed.
    4. Trino counts the load's rows on main, then the file is copied to the landing zone.
    """
    from ingestion import audit, wap

    tbl = wap.load_table(table)
    # The file is streamed in chunks, so memory does not grow with its size.
    w = wap.write_branch(
        tbl, data=wap.read_tsv_batches(local, columns), load_id=load_id,
        source_file=landed_path, sha256=sha256, loaded_at=loaded_at,
    )  # fmt: skip
    if w.rows != expected_rows:
        # Only the branch was written; main is unchanged and the next run replaces the branch.
        raise RuntimeError(
            f"{local.name}: pyarrow read {w.rows} rows, file has {expected_rows};"
            f" branch {w.branch} not published"
        )
    failures = audit.run(
        t,
        audit.checks(
            table,
            branch=w.branch,
            base_snapshot_id=w.base_snapshot_id,
            load_id=load_id,
            sha256=sha256,
            expected_rows=expected_rows,
            loaded_at=loaded_at,
        ),  # fmt: skip
    )
    if failures:
        raise wap.AuditFailed(
            f"{RAW_SCHEMA}.{table} load {load_id} not published: " + "; ".join(failures)
            + f". main is unchanged; branch {w.branch} kept for inspection."
        )  # fmt: skip
    wap.publish(tbl, w)
    target = f"{RAW_SCHEMA}.{ident(table)}"
    (n,) = t.q(f"SELECT count(*) FROM {target} WHERE _load_id = {lit(load_id)}")[0]
    if n != expected_rows:
        # The audit counted the branch; main must agree. No manifest row is written, so the
        # next run loads the file again and its overwrite replaces these rows.
        raise RuntimeError(
            f"{target} load {load_id}: Iceberg has {n} rows, file has {expected_rows}"
        )
    key = f"landing/{ident(table)}/{load_id}/{local.name}"
    uri = s3.put(local, key)
    if s3.size(key) != local.stat().st_size:
        raise RuntimeError(f"upload of {local.name} is not whole")
    return n, uri
