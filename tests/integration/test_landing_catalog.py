"""Guard for the `landing` catalog: Trino 483's Hive file metastore, which the 483
docs do not document. Runs in `make smoke`; a Trino upgrade must pass it before the new image
digest is accepted.

Checks the exact behaviour the ingestion relies on, on a made-up 3-row file: TEXTFILE with a
tab separator, header skipped, quotes and backslashes kept, \\N read as NULL, empty field read as
'', a last line without a newline read; the metastore files are written on Garage under the
versioned catalog directory; a table defined before a Trino restart is still there after it
(the catalog directory is on Garage, not in the container).
"""

import time
from pathlib import Path

import pytest

from ingestion import s3
from tests.integration.helpers import _compose, s3_get, trino

pytestmark = pytest.mark.integration

CATALOG_DIR = "hive-metastore/trino-483/"
TSV = 'a\tb\tc\n1\t"Ordinary Men: The ""X"""\tN/A\n2\t\\N\tÜnïcødé 오징어\n3\t\tback\\slash'


def _restart_trino() -> None:
    _compose("restart", "trino")
    for _ in range(60):
        try:
            trino("SELECT 1")
            return
        except Exception:  # noqa: BLE001 - Trino still starting
            time.sleep(2)
    raise AssertionError("Trino did not come back within 120 s")


def test_file_metastore_textfile_semantics_and_storage(tmp_path: Path):
    tag = f"guard_{int(time.time())}"
    local = tmp_path / "probe.tsv"
    local.write_bytes(TSV.encode("utf-8"))
    folder = f"landing/_guard/{tag}"
    s3.put(local, f"{folder}/probe.tsv")
    trino(f"CREATE SCHEMA landing.{tag}")
    try:
        trino(
            f"CREATE TABLE landing.{tag}.t (a varchar, b varchar, c varchar) WITH ("
            "format = 'TEXTFILE', textfile_field_separator = U&'\\0009',"
            f" skip_header_line_count = 1, external_location = 's3://warehouse/{folder}/')"
        )
        rows = trino(
            f"SELECT a, coalesce(b, '<NULL>'), c FROM landing.{tag}.t ORDER BY a"
        )  # CSV_UNQUOTED, so a comma-free fixture
        assert rows == [
            ["1", '"Ordinary Men: The ""X"""', "N/A"],
            ["2", "<NULL>", "Ünïcødé 오징어"],
            ["3", "", "back\\slash"],
        ]
        # The metastore writes its files on Garage, under the versioned catalog directory.
        listing = s3_get(f"warehouse?list-type=2&prefix={CATALOG_DIR}{tag}/").decode()
        assert f"<Key>{CATALOG_DIR}{tag}/t/.trinoSchema</Key>" in listing
    finally:
        trino(f"DROP TABLE IF EXISTS landing.{tag}.t")
        trino(f"DROP SCHEMA IF EXISTS landing.{tag}")
        s3.delete(f"{folder}/probe.tsv")  # the test's own probe file, nothing else


def test_table_definition_survives_a_trino_restart(tmp_path: Path):
    tag = f"guard_restart_{int(time.time())}"
    local = tmp_path / "probe.tsv"
    local.write_bytes(TSV.encode("utf-8"))
    folder = f"landing/_guard/{tag}"
    s3.put(local, f"{folder}/probe.tsv")
    trino(f"CREATE SCHEMA landing.{tag}")
    try:
        trino(
            f"CREATE TABLE landing.{tag}.t (a varchar, b varchar, c varchar) WITH ("
            "format = 'TEXTFILE', textfile_field_separator = U&'\\0009',"
            f" skip_header_line_count = 1, external_location = 's3://warehouse/{folder}/')"
        )
        _restart_trino()
        assert trino(f"SELECT count(*) FROM landing.{tag}.t") == [["3"]]
    finally:
        trino(f"DROP TABLE IF EXISTS landing.{tag}.t")
        trino(f"DROP SCHEMA IF EXISTS landing.{tag}")
        s3.delete(f"{folder}/probe.tsv")  # the test's own probe file, nothing else
