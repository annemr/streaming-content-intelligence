"""Loader crash safety and reload rules (ingestion/trino_load.py, ingestion/pipeline.py), with a
fake Trino that records every statement and a fake write-audit-publish layer that
records every step. Expected order and outcomes: write the branch, audit, publish, count on
main, upload; a failed audit publishes and uploads nothing and writes no manifest row; a count
mismatch writes no manifest row; known load_ids are skipped; one strictly
increasing loaded_at per file."""

import os
from datetime import UTC, datetime, timedelta

import pytest

from ingestion import audit, pipeline, trino_load, wap
from ingestion.landing import LandedFile, landed_at


class FakeTrino:
    def __init__(self, known=(), iceberg_count=None, last=None):
        self.sql: list[str] = []
        self.known = list(known)
        self.iceberg_count = iceberg_count  # what count(*) for a load_id returns
        self.last = last
        self.manifest: list[str] = []

    def q(self, sql: str):
        self.sql.append(sql)
        if sql.startswith("SELECT load_id FROM"):
            return [[k] for k in self.known]
        if sql.startswith("SELECT max(loaded_at)"):
            return [[self.last]]
        if sql.startswith("SELECT count(*), count(DISTINCT load_id)"):
            n = len(self.known) + len(self.manifest)
            return [[n, n]]
        if sql.startswith("SHOW COLUMNS FROM"):
            return [[c] for c in self.columns]
        if sql.startswith("SELECT count(*) FROM iceberg.raw."):
            return [[self.iceberg_count]]
        if sql.startswith("INSERT INTO iceberg.raw.load_manifest"):
            self.manifest.append(sql)
        return []


@pytest.fixture
def no_s3(monkeypatch):
    sizes = {}

    def put(local, key):
        sizes[key] = local.stat().st_size
        return f"s3://warehouse/{key}"

    monkeypatch.setattr(trino_load.s3, "put", put)
    monkeypatch.setattr(trino_load.s3, "size", lambda key: sizes[key])


@pytest.fixture
def fake_wap(monkeypatch):
    """Records each write-audit-publish step; `failures` is what the audits return."""
    state = {"steps": [], "writes": [], "failures": []}

    def write_branch(tbl, *, data, load_id, source_file, sha256, loaded_at):
        state["steps"].append("write")
        n = sum(chunk.num_rows for chunk in data) - state.get("lose_rows", 0)
        state["writes"].append((load_id, n, loaded_at))
        return wap.Written(wap.branch_name(load_id), 7, n)

    def run(t, checks_):
        state["steps"].append("audit")
        state["checks"] = [c.name for c in checks_]
        return list(state["failures"])

    monkeypatch.setattr(wap, "load_table", lambda table: object())
    monkeypatch.setattr(wap, "write_branch", write_branch)
    monkeypatch.setattr(wap, "publish", lambda tbl, w: state["steps"].append("publish"))
    monkeypatch.setattr(audit, "run", run)
    put = trino_load.s3.put
    monkeypatch.setattr(
        trino_load.s3,
        "put",
        lambda local, key: (state["steps"].append("upload"), put(local, key))[1],
    )
    return state


def tsv(tmp_path, name="f.tsv", rows=2):
    p = tmp_path / name
    # Content depends on the name, so different files get different sha256 / load_ids.
    p.write_text("a\tb\n" + "".join(f"{i}\t{name}\n" for i in range(rows)))
    return p


T0 = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


def load_one(t, tmp_path):
    return trino_load.load_tsv(
        t, table="tbl", columns=["a", "b"], local=tsv(tmp_path), load_id="tbl-0123",
        landed_path="data/x/f.tsv", sha256="ab", expected_rows=2, loaded_at=T0,
    )  # fmt: skip


def test_load_writes_a_branch_audits_publishes_then_uploads(tmp_path, no_s3, fake_wap):
    t = FakeTrino(iceberg_count=2)
    assert load_one(t, tmp_path) == (2, "s3://warehouse/landing/tbl/tbl-0123/f.tsv")
    assert fake_wap["steps"] == ["write", "audit", "publish", "upload"]
    assert fake_wap["writes"] == [("tbl-0123", 2, T0)]
    assert fake_wap["checks"][:3] == [
        "rows_match_file", "rows_carry_file_hash", "other_loads_unchanged",
    ]  # fmt: skip
    assert t.sql == ["SELECT count(*) FROM iceberg.raw.tbl WHERE _load_id = 'tbl-0123'"]


def test_a_failed_audit_publishes_uploads_and_counts_nothing(tmp_path, no_s3, fake_wap):
    fake_wap["failures"] = ["weeks_are_sundays: 40 violations"]
    t = FakeTrino(iceberg_count=2)
    with pytest.raises(wap.AuditFailed, match=r"not published: weeks_are_sundays: 40 violations"):
        load_one(t, tmp_path)
    assert fake_wap["steps"] == ["write", "audit"]
    assert t.sql == []


def test_count_mismatch_on_main_fails_before_the_upload(tmp_path, no_s3, fake_wap):
    t = FakeTrino(iceberg_count=1)  # main has 1 row of the load, the file 2
    with pytest.raises(RuntimeError, match="Iceberg has 1 rows, file has 2"):
        load_one(t, tmp_path)
    assert fake_wap["steps"] == ["write", "audit", "publish"]
    assert not any("load_manifest" in s for s in t.sql)


def test_a_failed_audit_in_make_ingest_exits_2_with_no_manifest_row(
    tmp_path, no_s3, fake_wap, monkeypatch, capsys
):
    fake_wap["failures"] = ["numbers_valid: 1 violations"]
    it = item(tmp_path, "a.tsv")
    t = FakeTrino(iceberg_count=2)
    t.columns = ["a", "b", *trino_load.META_COLUMNS]
    monkeypatch.setattr(pipeline, "DATA", tmp_path)
    monkeypatch.setattr(pipeline, "ROOT", tmp_path)
    monkeypatch.setattr(pipeline, "prepare", lambda sources, imdb=True: [it])
    monkeypatch.setattr(pipeline, "check_top10_history", lambda t, items, sources: None)
    monkeypatch.setattr(trino_load, "Trino", lambda: t)
    monkeypatch.setattr(trino_load, "ensure_schemas", lambda t: None)
    assert pipeline.run({}, imdb=False) == 2
    assert capsys.readouterr().err.startswith("AUDIT FAILED: iceberg.raw.tbl load tbl-")
    assert t.manifest == []


def item(tmp_path, name, landed_only=None):
    p = tsv(tmp_path, name)
    return pipeline.ToLoad(
        "src", "tbl", p, "a\tb", 2, None, landed_only, 2 if landed_only else None
    )


def run_load_all(monkeypatch, t, items):
    monkeypatch.setattr(pipeline, "ROOT", items[0].path.parent)  # paths are repo-relative
    monkeypatch.setattr(trino_load, "Trino", lambda: t)
    monkeypatch.setattr(trino_load, "ensure_schemas", lambda t: None)
    t.columns = ["a", "b", *trino_load.META_COLUMNS]
    return pipeline.load_all(items)


def test_known_files_are_skipped_and_new_ones_get_increasing_loaded_at(
    tmp_path, no_s3, fake_wap, monkeypatch
):
    a, b = item(tmp_path, "a.tsv"), item(tmp_path, "b.tsv")
    a_id = pipeline.load_id("tbl", pipeline.sha256_file(a.path))
    # A previous run loaded a; its loaded_at is in the future of this machine's clock, so the
    # next loads must still come after it.
    future = datetime(2999, 1, 1, tzinfo=UTC)
    t = FakeTrino(known=[a_id], iceberg_count=2, last=future)
    assert run_load_all(monkeypatch, t, [a, item(tmp_path, "c.tsv"), b]) == 2
    written = fake_wap["writes"]
    assert len(written) == 2 and not any(w[0] == a_id for w in written)
    us = timedelta(microseconds=1)
    assert [w[2] for w in written] == [future + us, future + 2 * us]
    assert t.sql[-1].startswith("SELECT count(*), count(DISTINCT load_id)")


def test_landed_only_file_is_recorded_once(tmp_path, no_s3, fake_wap, monkeypatch):
    raw = tmp_path / "r.xlsx"
    raw.write_bytes(b"x")
    lf = LandedFile("src_raw", raw, "f" * 64, 1)
    t = FakeTrino(iceberg_count=2)
    run_load_all(monkeypatch, t, [item(tmp_path, "a.tsv", lf)])
    assert [("landed_only" in m) for m in t.manifest] == [False, True]
    t2 = FakeTrino(known=[pipeline.load_id("src_raw", "f" * 64)], iceberg_count=2)
    run_load_all(monkeypatch, t2, [item(tmp_path, "b.tsv", lf)])
    assert [("landed_only" in m) for m in t2.manifest] == [False]


def test_landed_at_uses_the_download_folder_time_else_the_modification_time(tmp_path):
    d = tmp_path / "download" / "20261203T195727Z"
    d.mkdir(parents=True)
    (d / "f.tsv").write_text("x")
    assert landed_at(d / "f.tsv") == datetime(2026, 12, 3, 19, 57, 27, tzinfo=UTC)
    m = tmp_path / "manual" / "f.tsv"
    m.parent.mkdir()
    m.write_text("x")
    os.utime(m, (1_700_000_000, 1_700_000_000))
    assert landed_at(m) == datetime.fromtimestamp(1_700_000_000, tz=UTC)


def test_a_second_concurrent_run_is_refused(tmp_path, monkeypatch, capsys):
    import fcntl

    monkeypatch.setattr(pipeline, "DATA", tmp_path)
    with (tmp_path / ".ingest.lock").open("w") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert pipeline.run({}, load=False) == 3
    assert "another ingestion run" in capsys.readouterr().err


def test_ts_lit_converts_to_utc_and_refuses_a_naive_time():
    from datetime import timedelta, timezone

    ist = timezone(timedelta(hours=5, minutes=30))
    t = datetime(2026, 12, 4, 2, 0, 0, 5, tzinfo=ist)  # = 2026-12-03 20:30:00.000005 UTC
    assert trino_load.ts_lit(t) == "TIMESTAMP '2026-12-03 20:30:00.000005 UTC'"
    with pytest.raises(ValueError, match="naive"):
        trino_load.ts_lit(datetime(2026, 12, 3, 20, 30))


def test_landed_files_come_oldest_landed_first_not_in_path_order(tmp_path, monkeypatch):
    from ingestion import config
    from ingestion.config import Source
    from ingestion.landing import landed_files

    monkeypatch.setattr(config, "RAW", tmp_path)
    root = tmp_path / "src"
    newer = root / "download" / "20261203T100000Z" / "f.tsv"
    older = root / "download" / "20261201T100000Z" / "f.tsv"
    hand = root / "a-manual" / "f.tsv"  # sorts first by path, landed last by time
    for p, body in ((newer, "n"), (older, "o"), (hand, "h")):
        p.parent.mkdir(parents=True)
        p.write_text(body)
    t = datetime(2026, 12, 3, 12, tzinfo=UTC).timestamp()
    os.utime(hand, (t, t))
    src = Source(name="src", page="", urls=(), pattern="f.tsv", format="tsv", header="",
                 min_rows=0, max_rows=1, grain=("x",))  # fmt: skip
    assert [f.path for f in landed_files(src)] == [older, newer, hand]


def test_a_row_count_other_than_the_file_is_not_audited_or_published(tmp_path, no_s3, fake_wap):
    fake_wap["lose_rows"] = 1  # the branch got 1 row, the file has 2
    t = FakeTrino(iceberg_count=2)
    with pytest.raises(RuntimeError, match=r"pyarrow read 1 rows, file has 2; branch .* not"):
        load_one(t, tmp_path)
    assert fake_wap["steps"] == ["write"]
