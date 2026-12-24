"""IMDb retention (ingestion/retention.py) against the real stack, in a throwaway schema: three
complete runs of a made-up one-table IMDb (a run names one load per table),
keep 2. Checks the rows of the oldest load are gone, the manifest
history stays, the load is recorded as retired, and its data files are really gone from Garage
(the reason for optimize + remove_orphan_files; see
as probed). Runs in `make smoke`."""

import subprocess
import time

import pytest

from ingestion import imdb_runs, retention, s3
from ingestion import trino_load as tl

pytestmark = pytest.mark.integration


def test_retention_removes_the_oldest_load_and_its_files(monkeypatch):
    schema = f"iceberg.retention_guard_{int(time.time())}"
    monkeypatch.setattr(tl, "RAW_SCHEMA", schema)
    monkeypatch.setattr(tl, "MANIFEST", f"{schema}.load_manifest")
    monkeypatch.setattr(tl, "RETIRED", f"{schema}.load_retired")
    monkeypatch.setattr(retention, "IMDB_TABLES", ["imdb_probe"])
    monkeypatch.setattr(imdb_runs, "TABLES", ("imdb_probe",))
    t = tl.Trino()
    t.q(f"CREATE SCHEMA {schema}")
    try:
        tl.ensure_schemas(t)
        t.q(f"CREATE TABLE {schema}.imdb_probe (k varchar, _load_id varchar)")
        for i, lid in enumerate(["p-old", "p-mid", "p-new"]):
            t.q(f"INSERT INTO {schema}.imdb_probe VALUES ('a{i}', '{lid}'), ('b{i}', '{lid}')")
            t.q(
                f"INSERT INTO {tl.MANIFEST} (load_id, source, kind, derived_from, loaded_at) "
                f"VALUES ('{lid}', 'imdb_probe', 'loaded', '{{\"filter_set\": \"run-{i}\"}}', "
                f"TIMESTAMP '2026-12-0{i + 1} 00:00:00 UTC')"
            )
        old_files = {
            r[0]
            for r in t.q(
                f"SELECT DISTINCT \"$path\" FROM {schema}.imdb_probe WHERE _load_id = 'p-old'"
            )
        }
        assert len(old_files) == 1
        key = next(iter(old_files)).removeprefix("s3://warehouse/")
        assert s3.size(key) > 0  # positive control: the old load's file is on Garage now

        retired = retention.drop_old_loads(t, tl.Trino(retention.ZERO_RETENTION), keep=2)

        assert retired == {"imdb_probe": ["p-old"]}
        rows = t.q(f"SELECT _load_id, count(*) FROM {schema}.imdb_probe GROUP BY 1 ORDER BY 1")
        assert rows == [["p-mid", 2], ["p-new", 2]]
        assert t.q(f"SELECT count(*) FROM {tl.MANIFEST}") == [[3]]  # history kept
        assert t.q(f"SELECT load_id FROM {tl.RETIRED}") == [["p-old"]]
        live = {r[0] for r in t.q(f'SELECT DISTINCT "$path" FROM {schema}.imdb_probe')}
        assert not old_files & live
        # The old data file is gone from Garage, not only from the table: HEAD gives 404, which
        # curl --fail reports as exit code 22.
        with pytest.raises(subprocess.CalledProcessError) as gone:
            s3.size(key)
        assert gone.value.returncode == 22
        # A second run removes nothing more.
        assert retention.drop_old_loads(t, tl.Trino(retention.ZERO_RETENTION), keep=2) == {}
    finally:
        for name in ("imdb_probe", "load_manifest", "load_retired"):
            t.q(f"DROP TABLE IF EXISTS {schema}.{name}")
        t.q(f"DROP SCHEMA IF EXISTS {schema}")
