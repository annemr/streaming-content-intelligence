"""Write-audit-publish for raw loads: write a validated TSV to an Iceberg branch with
pyiceberg, audit the branch in Trino, then fast-forward main to it.

pyiceberg 0.12.0 APIs, read from the installed source before use:
- catalog/sql.py: SqlCatalog(name, uri=..., warehouse=..., s3.*), init_catalog_tables; it detects
  the catalog's v1 schema (iceberg_type column, infra/postgres/init/01-iceberg-catalog.sql).
- table/__init__.py: Table.overwrite(df, overwrite_filter=..., branch=...), Table.append(df,
  branch=...), refresh(),
  current_snapshot(), metadata.refs, metadata.snapshot_by_id().
- table/update/snapshot.py: ManageSnapshots.create_branch(snapshot_id, branch_name),
  set_current_snapshot(ref_name=...) (moves main to the ref's snapshot), remove_branch(name).
  A write to a branch that does not exist creates it with no parent (_validate_target_branch,
  _current_branch_head_id), so a branch is always created from main's snapshot first.
pyarrow 26.0.1 csv (_csv.pyx docstrings): read_csv, open_csv (a CSVStreamingReader of record
batches), ReadOptions(column_names, skip_rows),
ParseOptions(delimiter, quote_char,
escape_char, double_quote, newlines_in_values), ConvertOptions(column_types, null_values,
strings_can_be_null, quoted_strings_can_be_null).
"""

import warnings
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from functools import cache
from pathlib import Path

import pyarrow as pa
import pyarrow.csv as pacsv
from pyiceberg.catalog.sql import SqlCatalog
from pyiceberg.expressions import EqualTo
from pyiceberg.table import Table

from ingestion import s3

CATALOG_NAME = "lakehouse"  # iceberg.jdbc-catalog.catalog-name (infra/trino/etc/catalog)
NAMESPACE = "raw"
POSTGRES = "127.0.0.1:55432"  # compose.yaml publishes postgres 5432 here


class AuditFailed(Exception):
    """A load's branch failed an audit, or could not be published; main was not moved."""


def branch_name(load_id: str) -> str:
    return "audit_" + load_id.replace("-", "_")


@cache
def catalog() -> SqlCatalog:
    env = s3._env()
    return SqlCatalog(
        CATALOG_NAME,
        **{
            "uri": f"postgresql+psycopg2://{env['POSTGRES_USER']}:{env['POSTGRES_PASSWORD']}"
            f"@{POSTGRES}/iceberg_catalog",
            "init_catalog_tables": "false",
            "warehouse": "s3://warehouse/",
            "s3.endpoint": s3.ENDPOINT,
            "s3.region": "garage",
            "s3.access-key-id": env["GARAGE_DEFAULT_ACCESS_KEY"],
            "s3.secret-access-key": env["GARAGE_DEFAULT_SECRET_KEY"],
        },
    )


# Rows per write on the branch: a file is read and written in chunks
# of at most this many rows, each its own commit on the branch, so memory does not grow with the
# file. Chosen by measurement.
BATCH_ROWS = 250_000
# pyiceberg 0.12.0 TableProperties.METRICS_MODE_COLUMN_CONF_PREFIX + column (io/pyarrow.py).
LOAD_ID_METRICS = "write.metadata.metrics.column._load_id"


def _csv_options(columns: list[str]):
    """Hive TEXTFILE semantics of the old load path:
    header skipped, tab separated, quotes and backslashes kept, a field that is exactly \\N is
    NULL, an empty field is '', a blank line is a row (and then fails the field count)."""
    return (
        pacsv.ReadOptions(column_names=columns, skip_rows=1),
        pacsv.ParseOptions(
            delimiter="\t",
            quote_char=False,
            escape_char=False,
            double_quote=False,
            newlines_in_values=False,
            ignore_empty_lines=False,
        ),  # fmt: skip
        pacsv.ConvertOptions(
            column_types={c: pa.string() for c in columns},
            null_values=["\\N"],
            strings_can_be_null=True,
            quoted_strings_can_be_null=False,
        ),
    )


def read_tsv(path: Path, columns: list[str]) -> pa.Table:
    """The whole file as all-string columns (_csv_options)."""
    ro, po, co = _csv_options(columns)
    return pacsv.read_csv(path, read_options=ro, parse_options=po, convert_options=co)


def read_tsv_batches(
    path: Path, columns: list[str], batch_rows: int = BATCH_ROWS
) -> Iterator[pa.Table]:
    """The file in chunks of at most batch_rows rows (open_csv streams it), same semantics."""
    ro, po, co = _csv_options(columns)
    buf: list[pa.RecordBatch] = []
    n = 0
    for rb in pacsv.open_csv(path, read_options=ro, parse_options=po, convert_options=co):
        while rb.num_rows:
            take = min(batch_rows - n, rb.num_rows)
            buf.append(rb.slice(0, take))
            n += take
            rb = rb.slice(take)
            if n == batch_rows:
                yield pa.Table.from_batches(buf)
                buf, n = [], 0
    if buf:
        yield pa.Table.from_batches(buf)


def load_table(table: str, namespace: str = NAMESPACE) -> Table:
    return catalog().load_table((namespace, table))


@dataclass(frozen=True)
class Written:
    branch: str
    base_snapshot_id: int | None  # main when the branch was made
    rows: int = 0  # rows written for the load


def write_branch(
    tbl: Table, *, data: pa.Table | Iterable[pa.Table], load_id: str, source_file: str,
    sha256: str, loaded_at: datetime,
) -> Written:  # fmt: skip
    """Replace this load_id's rows on a fresh branch made from main. `data` is one table or an
    iterable of chunks (read_tsv_batches): the first chunk replaces the load's rows (overwrite
    filtered on _load_id), each later chunk is appended to the branch, one commit per chunk."""
    name = branch_name(load_id)
    tbl.refresh()
    if name in tbl.metadata.refs:
        tbl.manage_snapshots().remove_branch(name).commit()
        tbl.refresh()
    if tbl.properties.get(LOAD_ID_METRICS) != "full":
        # Exact _load_id bounds in every new data file (pyiceberg's default is truncate(16), and
        # load_ids share their first 16 characters), so replacing a load drops its files whole
        # instead of reading each one to filter it. A metadata-only commit on main.
        tbl.transaction().set_properties({LOAD_ID_METRICS: "full"}).commit_transaction()
        tbl.refresh()
    main = tbl.current_snapshot()
    base = main.snapshot_id if main is not None else None
    if base is not None:
        tbl.manage_snapshots().create_branch(snapshot_id=base, branch_name=name).commit()
    target = tbl.schema().as_arrow()
    chunks = [data] if isinstance(data, pa.Table) else data
    rows = 0
    first = True
    for chunk in chunks:
        chunk = _with_meta(chunk, target, load_id, source_file, sha256, loaded_at)
        rows += chunk.num_rows
        if first:
            _replace(tbl, chunk, load_id, name)
            first = False
        else:
            tbl.append(chunk, branch=name)
    if first:  # no rows at all: still take the load's old rows out
        _replace(tbl, target.empty_table(), load_id, name)
    return Written(name, base, rows)


def _with_meta(
    data: pa.Table, target: pa.Schema, load_id: str, source_file: str, sha256: str,
    loaded_at: datetime,
) -> pa.Table:  # fmt: skip
    n = data.num_rows
    meta = {
        "_load_id": pa.array([load_id] * n, pa.string()),
        "_source_file": pa.array([source_file] * n, pa.string()),
        "_file_sha256": pa.array([sha256] * n, pa.string()),
        "_loaded_at": pa.array([loaded_at] * n, pa.timestamp("us", tz="UTC")),
    }
    for k, v in meta.items():
        data = data.append_column(k, v)
    # Trino stores column names in lower case (IMDb headers are camelCase); the order must match.
    if [c.lower() for c in data.column_names] != target.names:
        raise ValueError(f"columns {data.column_names} do not match the table's {target.names}")
    return data.rename_columns(target.names).cast(target)


def _replace(tbl: Table, data: pa.Table, load_id: str, branch: str) -> None:
    with warnings.catch_warnings():
        # A new load has no rows to replace; pyiceberg 0.12.0 then warns (table/__init__.py,
        # Transaction.delete). Only that message is silenced.
        warnings.filterwarnings("ignore", message="Delete operation did not match any records")
        tbl.overwrite(data, overwrite_filter=EqualTo("_load_id", load_id), branch=branch)


def publish(tbl: Table, w: Written) -> int:
    """Fast-forward main to the branch head, then remove the branch. Refused if main moved
    since the branch was made (then the branch is not a descendant of main)."""
    tbl.refresh()
    main = tbl.current_snapshot()
    now = main.snapshot_id if main is not None else None
    if now != w.base_snapshot_id:
        raise AuditFailed(f"main moved from {w.base_snapshot_id} to {now}; not publishing")
    head = tbl.metadata.refs[w.branch].snapshot_id
    sid, ancestors = head, set()
    while sid is not None:
        ancestors.add(sid)
        sid = tbl.metadata.snapshot_by_id(sid).parent_snapshot_id
    if now is not None and now not in ancestors:
        raise AuditFailed(f"main {now} is not an ancestor of {w.branch}; not publishing")
    tbl.manage_snapshots().set_current_snapshot(ref_name=w.branch).commit()
    tbl.refresh()
    tbl.manage_snapshots().remove_branch(w.branch).commit()
    return head
