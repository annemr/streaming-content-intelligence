"""History rules: Top 10 history only grows, IMDb only on demand, IMDb
retention. Expected outcomes are worked out by hand from those rules; Trino is a fake that
answers the few queries used and records every statement."""

import json
import os
from datetime import UTC, datetime

import pytest

from ingestion import pipeline, retention
from ingestion import trino_load as tl
from ingestion.config import Source
from ingestion.contracts import ContractError

H = "week\tcategory\tweekly_rank"


def top10(tmp_path, name: str, weeks: list[str]):
    p = tmp_path / name
    p.write_text(H + "\n" + "".join(f"{w}\tFilms\t{i + 1}\n" for i, w in enumerate(weeks)))
    return p


def src(name="netflix_top10_global", lo=2, hi=4):
    return Source(name=name, page="", urls=(), pattern="*.tsv", format="tsv", header=H,
                  min_rows=lo, max_rows=hi, grain=("week",))  # fmt: skip


class HistoryTrino:
    """Answers check_top10_history's queries: known load_ids, the latest loaded row count and
    max(week) per source."""

    def __init__(self, prev: dict[str, tuple[int, str]] | None = None, known=()):
        self.prev = prev or {}
        self.known = list(known)

    def q(self, sql):
        if sql.startswith("SELECT load_id FROM"):
            return [[k] for k in self.known]
        if sql.startswith("SELECT row_count FROM"):
            for name, (rows, _) in self.prev.items():
                if f"'{name}'" in sql:
                    return [[rows]]
            return []
        if sql.startswith("SELECT max(week) FROM iceberg.raw."):
            return [[self.prev[sql.rsplit(".", 1)[1]][1]]]
        raise AssertionError(sql)


def items(tmp_path, *files):
    out = []
    for i, weeks in enumerate(files):
        p = top10(tmp_path, f"f{i}.tsv", weeks)
        out.append(pipeline.ToLoad("netflix_top10_global", "netflix_top10_global", p, H,
                                   len(weeks), None, max_week=pipeline.max_week(p)))  # fmt: skip
    return out


SOURCES = {"netflix_top10_global": src(), "netflix_top10_countries": src("netflix_top10_countries")}


@pytest.fixture(autouse=True)
def repo_root(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "ROOT", tmp_path)


def test_max_week_is_the_latest_iso_week(tmp_path):
    # the latest week is not the last line (the countries file is not sorted by week)
    p = top10(tmp_path, "f.tsv", ["2026-11-23", "2026-11-30", "2021-07-04"])
    assert pipeline.max_week(p) == "2026-11-30"


def test_first_load_uses_the_sources_toml_range(tmp_path):
    ok = items(tmp_path, ["2026-11-23", "2026-11-30"])  # 2 rows, range [2, 4]
    pipeline.check_top10_history(HistoryTrino(), ok, SOURCES)
    one = items(tmp_path, ["2026-11-30"])
    with pytest.raises(ContractError, match=r"1 rows, allowed \[2, 4\] \(first-load range"):
        pipeline.check_top10_history(HistoryTrino(), one, SOURCES)


@pytest.mark.parametrize(
    ("weeks", "message"),
    [
        # previous load: 4 rows ending 2026-11-30, so allowed [4, 6]
        (["2026-11-30"] * 3, r"3 rows, allowed \[4, 6\] \(previous load had 4\)"),
        (["2026-12-07"] * 7, r"7 rows, allowed \[4, 6\]"),
        (["2026-11-23"] * 5, "ends at week 2026-11-23, older than week 2026-11-30 already loaded"),
    ],
)
def test_a_shrinking_exploding_or_older_file_is_refused(tmp_path, weeks, message):
    t = HistoryTrino({"netflix_top10_global": (4, "2026-11-30")})
    with pytest.raises(ContractError, match=message):
        pipeline.check_top10_history(t, items(tmp_path, weeks), SOURCES)


def test_a_newer_or_same_week_file_within_the_limits_passes(tmp_path):
    t = HistoryTrino({"netflix_top10_global": (4, "2026-11-30")})
    pipeline.check_top10_history(t, items(tmp_path, ["2026-11-30"] * 4), SOURCES)  # restated
    pipeline.check_top10_history(t, items(tmp_path, ["2026-12-07"] * 6), SOURCES)


def test_files_of_one_run_are_checked_against_each_other_in_order(tmp_path):
    t = HistoryTrino({"netflix_top10_global": (4, "2026-11-30")})
    # first new file: 5 rows to 2026-12-07; second: 5 rows to 2026-11-30, older than the first
    run = items(tmp_path, ["2026-12-07"] * 5, ["2026-11-30"] * 5)
    with pytest.raises(ContractError, match="f1.tsv ends at week 2026-11-30, older than week "
                       "2026-12-07"):  # fmt: skip
        pipeline.check_top10_history(t, run, SOURCES)


def test_a_file_already_loaded_is_not_checked_again(tmp_path):
    old = items(tmp_path, ["2026-11-23"])[0]  # would be refused: 1 row and an older week
    lid = pipeline.load_id(old.table, pipeline.sha256_file(old.path))
    t = HistoryTrino({"netflix_top10_global": (4, "2026-11-30")}, known=[lid])
    pipeline.check_top10_history(t, [old], SOURCES)


def test_make_ingest_never_runs_the_imdb_filter(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "DATA", tmp_path)
    monkeypatch.setattr(pipeline, "prepare_top10", lambda s: [])
    monkeypatch.setattr(pipeline, "prepare_www", lambda s: [])

    def no_imdb(*a):
        raise AssertionError("IMDb filter ran")

    monkeypatch.setattr(pipeline, "prepare_imdb", no_imdb)
    assert pipeline.run({}, load=False, imdb=False) == 0
    with pytest.raises(AssertionError, match="IMDb filter ran"):
        pipeline.run({}, load=False, imdb=True)


def imdb_run_rows(runs):
    """Manifest rows for IMDb runs given as [(filter_set, day, {table: load_id}, {table: reused
    load_id})], oldest first."""
    rows = []
    for sid, day, loads, reused in runs:
        at = datetime(2026, 11, day, tzinfo=UTC)
        rows += [[lid, tbl, "loaded", json.dumps({"filter_set": sid}), at]
                 for tbl, lid in loads.items()]  # fmt: skip
        rows += [[f"{lid}-reused-{sid}", tbl, "reused",
                  json.dumps({"filter_set": sid, "reuses": lid}), at]
                 for tbl, lid in reused.items()]  # fmt: skip
    return rows


class RetentionTrino:
    def __init__(self, loads: dict[str, list[str]], runs=()):
        self.loads = loads  # table -> live load_ids, newest first
        self.rows = imdb_run_rows(runs)
        self.sql: list[str] = []

    def q(self, sql):
        self.sql.append(sql)
        if sql.startswith("SELECT load_id, source, kind, derived_from, loaded_at FROM"):
            return self.rows
        if sql.startswith("SELECT load_id FROM iceberg.raw.load_manifest WHERE source"):
            table = sql.split("source = '")[1].split("'")[0]
            return [[x] for x in self.loads.get(table, [])]
        return []


def test_retention_deletes_loads_no_kept_run_names_and_cleans_files_in_order():
    # Four complete runs (a load is kept while a kept run names it). Basics
    # changed every run; episode and ratings stopped changing after s1 (s2, s3 reuse e1, r1);
    # akas went back to a0's bytes in s2. Kept runs s3 and s2 name b3, b2, e1, r1, a1, a0, so
    # b1, b0, e0 and r0 go and akas loses nothing.
    b, e, r, a = "imdb_title_basics", "imdb_title_episode", "imdb_title_ratings", "imdb_title_akas"
    runs = [("s0", 1, {b: "b0", e: "e0", r: "r0", a: "a0"}, {}),
            ("s1", 2, {b: "b1", e: "e1", r: "r1", a: "a1"}, {}),
            ("s2", 3, {b: "b2"}, {e: "e1", r: "r1", a: "a0"}),
            ("s3", 4, {b: "b3"}, {e: "e1", r: "r1", a: "a1"})]  # fmt: skip
    live = {b: ["b3", "b2", "b1", "b0"], e: ["e1", "e0"], r: ["r1", "r0"], a: ["a1", "a0"]}
    t, maint = RetentionTrino(live, runs), RetentionTrino({})
    assert retention.drop_old_loads(t, maint) == {b: ["b1", "b0"], e: ["e0"], r: ["r0"]}
    tbl = "iceberg.raw.imdb_title_basics"
    writes = [s for s in t.sql if not s.startswith("SELECT")]
    assert writes[:2] == [
        f"DELETE FROM {tbl} WHERE _load_id IN ('b1', 'b0')",
        f"ALTER TABLE {tbl} EXECUTE optimize",
    ]
    assert maint.sql[:2] == [
        f"ALTER TABLE {tbl} EXECUTE expire_snapshots(retention_threshold => '0s')",
        f"ALTER TABLE {tbl} EXECUTE remove_orphan_files(retention_threshold => '0s')",
    ]
    assert len(maint.sql) == 6  # expire + remove_orphan for basics, episode, ratings
    retired = [s for s in writes if s.startswith("INSERT INTO iceberg.raw.load_retired")]
    assert [x.split("VALUES ('")[1].split("'")[0] for x in retired] == ["b1", "b0", "e0", "r0"]
    assert not any("imdb_title_akas" in s for s in writes)  # both akas loads named: untouched


def test_run_wires_lock_zero_retention_counts_and_raw_files(tmp_path, monkeypatch, capsys):
    from ingestion import config
    from ingestion.landing import sha256_file

    monkeypatch.setattr(pipeline, "DATA", tmp_path)
    monkeypatch.setattr(pipeline, "ROOT", tmp_path)
    monkeypatch.setattr(config, "RAW", tmp_path / "raw")
    sources = {
        n: Source(
            name=n,
            page="",
            urls=(),
            pattern="*.gz",
            format="tsv.gz",
            header="",
            min_rows=0,
            max_rows=1,
            grain=("x",),
        )  # fmt: skip
        for n in retention.IMDB_TABLES
    }
    base = tmp_path / "raw" / "imdb_title_ratings" / "download"
    old, new = base / "20261101T000000Z" / "r.gz", base / "20261201T000000Z" / "r.gz"
    for p in (old, new):
        p.parent.mkdir(parents=True)
        p.write_bytes(p.parent.name.encode())
    old_lid = pipeline.load_id("imdb_title_ratings", sha256_file(old))
    made: list[dict | None] = []
    sql: list[str] = []

    class Fake:
        def __init__(self, session_properties=None):
            made.append(session_properties)

        def q(self, s):
            sql.append(s)
            if s.startswith("SHOW TABLES"):
                return [["imdb_title_ratings"]]
            if s.startswith("SELECT load_id, source, kind, derived_from, loaded_at FROM"):
                # Three complete runs; ratings changed each time, so r1 is named by no kept run.
                return imdb_run_rows([
                    (f"s{i}", i, {"imdb_title_basics": f"b{i}", "imdb_title_episode": f"e{i}",
                                  "imdb_title_ratings": f"r{i}", "imdb_title_akas": f"a{i}"}, {})
                    for i in (1, 2, 3)])  # fmt: skip
            if s.startswith("SELECT load_id FROM iceberg.raw.load_manifest WHERE source"):
                return [["r3"], ["r2"], ["r1"]] if "imdb_title_ratings" in s else []
            if s.startswith("SELECT load_id FROM iceberg.raw.load_manifest"):
                return [[old_lid]]
            return []

    monkeypatch.setattr(tl, "Trino", Fake)
    assert retention.run(sources) == 0
    assert made == [None, retention.ZERO_RETENTION]
    assert retention.ZERO_RETENTION == {
        "iceberg.expire_snapshots_min_retention": "0s",
        "iceberg.remove_orphan_files_min_retention": "0s",
    }  # the two session property names read from the Trino 483 Iceberg plugin
    retired = [s for s in sql if s.startswith("INSERT INTO iceberg.raw.load_retired")]
    assert [("'r1'" in r, old_lid in r) for r in retired] == [(True, False), (False, True)]
    assert not old.exists() and new.exists()
    out = capsys.readouterr().out
    assert "imdb_title_basics\t(table not created yet)\t0" in out  # absent table, no crash
    assert "RESULT: 1 extract loads removed, 1 raw files deleted" in out
    with (tmp_path / ".ingest.lock").open("w") as held:
        import fcntl

        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert retention.run(sources) == 3


def test_a_header_only_top10_file_is_a_contract_breach(tmp_path):
    p = top10(tmp_path, "f.tsv", [])
    with pytest.raises(ContractError, match="no data rows"):
        pipeline.max_week(p)


def test_retention_deletes_all_but_the_latest_raw_download(tmp_path, monkeypatch):
    from ingestion import config

    monkeypatch.setattr(config, "RAW", tmp_path / "raw")
    sources = {
        n: Source(
            name=n,
            page="",
            urls=(),
            pattern="*.tsv.gz",
            format="tsv.gz",
            header="",
            min_rows=0,
            max_rows=1,
            grain=("x",),
        )  # fmt: skip
        for n in retention.IMDB_TABLES
    }
    base = tmp_path / "raw" / "imdb_title_basics"
    old = base / "download" / "20261101T000000Z" / "title.basics.tsv.gz"
    new = base / "download" / "20261201T000000Z" / "title.basics.tsv.gz"
    for p in (old, new):
        p.parent.mkdir(parents=True)
        p.write_bytes(p.parent.name.encode())
    t = RetentionTrino({})
    t.q = lambda sql, _t=t: (_t.sql.append(sql), [])[1]  # manifest knows no load_id
    gone = retention.drop_old_raw_files(t, sources)
    assert gone == [str(old.relative_to(tmp_path))]
    assert new.exists() and not old.exists() and not old.parent.exists()
    assert (base / "download").exists()


def test_raw_file_order_does_not_depend_on_modification_time(tmp_path, monkeypatch):
    # The download folder time decides "latest", even if the older file was touched later.
    from ingestion import config
    from ingestion.landing import landed_files

    monkeypatch.setattr(config, "RAW", tmp_path)
    s = Source(name="imdb_title_basics", page="", urls=(), pattern="*.gz", format="tsv.gz",
               header="", min_rows=0, max_rows=1, grain=("x",))  # fmt: skip
    old = tmp_path / "imdb_title_basics" / "download" / "20261101T000000Z" / "a.gz"
    new = tmp_path / "imdb_title_basics" / "download" / "20261201T000000Z" / "a.gz"
    for p in (new, old):
        p.parent.mkdir(parents=True)
        p.write_bytes(p.parent.name.encode())
    os.utime(old, (2_000_000_000, 2_000_000_000))
    assert [f.path for f in landed_files(s)] == [old, new]


def test_retired_table_is_created_with_the_manifest():
    class T:
        sql: list[str] = []

        def q(self, s):
            self.sql.append(s)
            return []

    t = T()
    tl.ensure_schemas(t)
    assert any(s.startswith(f"CREATE TABLE IF NOT EXISTS {tl.RETIRED} (load_id varchar")
               for s in t.sql)  # fmt: skip


def test_prepare_refuses_a_header_only_top10_file(tmp_path, monkeypatch):
    # The real path: prepare_top10 requires at least one data row before max_week runs.
    from ingestion import config

    monkeypatch.setattr(config, "RAW", tmp_path / "raw")
    for name in pipeline.TOP10:
        d = tmp_path / "raw" / name / "manual"
        d.mkdir(parents=True)
        (d / "f.tsv").write_text(
            H + "\n" + ("2026-11-30\tFilms\t1\n" if "countries" in name else "")
        )
    with pytest.raises(ContractError, match=r"^f\.tsv: 0 data rows, contract range is \[1, "):
        pipeline.prepare_top10(SOURCES)
