"""Large write through Trino to Garage (a failed multipart write reopens the storage choice).

TPC-H scale factor 1 `lineitem` has 6,001,215 rows: that constant comes from the TPC-H
specification (scale factor x 6,000,000 approx, exact value fixed by the generator), not from
this code's output. Trino's S3 streaming part size is 32 MB by default (Trino 483 S3 docs), so
a data file above 32 MB is expected to go through a multipart upload. The test proves the file
size and the row count; it does not observe the multipart calls on Garage.
Run with `make smoke-large`.
"""

import pytest
from helpers import iceberg_metadata, trino

pytestmark = [pytest.mark.integration, pytest.mark.large]

TABLE = "iceberg.smoke_large.lineitem"
TPCH_SF1_LINEITEM_ROWS = 6_001_215
PART_SIZE_BYTES = 32 * 1024 * 1024


@pytest.fixture(scope="module", autouse=True)
def lineitem():
    trino("CREATE SCHEMA IF NOT EXISTS iceberg.smoke_large")
    trino(f"DROP TABLE IF EXISTS {TABLE}")
    trino(f"CREATE TABLE {TABLE} AS SELECT * FROM tpch.sf1.lineitem")
    yield
    trino(f"DROP TABLE IF EXISTS {TABLE}")
    trino("DROP SCHEMA IF EXISTS iceberg.smoke_large")


def test_ctas_wrote_every_row():
    assert trino(f"SELECT count(*) FROM {TABLE}") == [[str(TPCH_SF1_LINEITEM_ROWS)]]


def test_iceberg_metadata_in_garage_agrees_on_the_row_count():
    # Independent of Trino's query path: Postgres gives the location, curl reads it from Garage.
    meta = iceberg_metadata("smoke_large", "lineitem")
    current = next(s for s in meta["snapshots"] if s["snapshot-id"] == meta["current-snapshot-id"])
    assert current["summary"]["total-records"] == str(TPCH_SF1_LINEITEM_ROWS)


def test_at_least_one_data_file_is_larger_than_one_multipart_part():
    sizes = [
        int(r[0])
        for r in trino('SELECT file_size_in_bytes FROM iceberg.smoke_large."lineitem$files"')
    ]
    assert max(sizes) > PART_SIZE_BYTES
