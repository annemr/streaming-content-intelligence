"""IMDb run reuse (an unchanged file reuses its load), with fake Trino connections.

- An IMDb extract byte-identical to a loaded one is recorded under the new run as a `reused`
  manifest row pointing to the existing load_id; no rows are copied.
- Runs are ordered by when they started (their earliest manifest row). Ingest refuses to add
  rows to a run that started before the newest complete run.
- Retention never deletes a load that a kept run references.
Expected values are written from the rules above, not from the code's output."""

import json
from datetime import UTC, datetime

import pytest

from ingestion import imdb_runs, pipeline, retention, trino_load

T = [datetime(2026, 11, d, 10, 0, tzinfo=UTC) for d in range(1, 31)]  # T[d - 1] = Nov d
TABLES = ["imdb_title_basics", "imdb_title_episode", "imdb_title_ratings", "imdb_title_akas"]
ROWS_QUERY = "SELECT load_id, source, kind, derived_from, loaded_at FROM"


def four(ids):
    """table -> load_id for all four IMDb tables, in TABLES order."""
    return dict(zip(TABLES, ids, strict=True))


def run_rows(sid, at, loads, reused=None):
    """Manifest rows of one IMDb run: `loads` maps table -> load_id (kind loaded); `reused` maps
    table -> the existing load_id it points to (kind reused)."""
    rows = [[lid, tbl, "loaded", json.dumps({"filter_set": sid}), at] for tbl, lid in loads.items()]
    for tbl, target in (reused or {}).items():
        derived = json.dumps({"filter_set": sid, "reuses": target})
        rows.append([f"{target}-reused-{sid}", tbl, "reused", derived, at])
    return rows


class FakeTrino:
    def __init__(self, manifest_rows, known=(), retired=()):
        self.rows = manifest_rows
        self.known = list(known)
        self.retired = list(retired)
        self.sql: list[str] = []
        self.columns: list[str] = []

    def q(self, sql: str):
        self.sql.append(sql)
        if sql.startswith(ROWS_QUERY):
            return self.rows
        if sql.startswith("SELECT load_id FROM"):
            return [[k] for k in self.known]
        if sql.startswith("SELECT count(*), count(DISTINCT load_id)"):
            return [[1, 1]]
        if sql.startswith("SELECT DISTINCT load_id FROM iceberg.raw.load_retired"):
            return [[x] for x in self.retired]
        if sql.startswith("SELECT max(loaded_at)"):
            return [[None]]
        if sql.startswith("SHOW COLUMNS FROM"):
            return [[c] for c in self.columns]
        return []


def imdb_item(tmp_path, table, sid, content="tconst\tx\ntt1\t1\n"):
    p = tmp_path / f"{table}-{sid}.tsv"
    p.write_text(content)
    return pipeline.ToLoad(table, table, p, "tconst\tx", 1, json.dumps({"filter_set": sid}))


def load(monkeypatch, t, items):
    monkeypatch.setattr(pipeline, "ROOT", items[0].path.parent)
    monkeypatch.setattr(trino_load, "Trino", lambda: t)
    monkeypatch.setattr(trino_load, "ensure_schemas", lambda t: None)
    return pipeline.load_all(items)


def manifest_inserts(t):
    return [s for s in t.sql if s.startswith("INSERT INTO iceberg.raw.load_manifest")]


def test_an_identical_extract_under_a_new_run_is_recorded_as_reused(tmp_path, monkeypatch):
    item = imdb_item(tmp_path, "imdb_title_ratings", "s2")
    lid = pipeline.load_id("imdb_title_ratings", pipeline.sha256_file(item.path))
    t = FakeTrino(run_rows("s1", T[0], four(["b1", "e1", lid, "a1"])), known=[lid])
    assert load(monkeypatch, t, [item]) == 0  # no new rows loaded
    assert not any(s.startswith("INSERT INTO iceberg.raw.imdb_title_ratings") for s in t.sql)
    (ins,) = manifest_inserts(t)
    assert f"'{lid}-reused-s2', 'imdb_title_ratings', 'reused'" in ins
    assert '"filter_set": "s2"' in ins and f'"reuses": "{lid}"' in ins


def test_rerunning_the_same_run_writes_no_second_reused_row(tmp_path, monkeypatch):
    item = imdb_item(tmp_path, "imdb_title_ratings", "s2")
    lid = pipeline.load_id("imdb_title_ratings", pipeline.sha256_file(item.path))
    rows = run_rows("s1", T[0], four(["b1", "e1", lid, "a1"]))
    rows += run_rows("s2", T[1], {}, reused={"imdb_title_ratings": lid})
    t = FakeTrino(rows, known=[lid, f"{lid}-reused-s2"])
    assert load(monkeypatch, t, [item]) == 0
    assert manifest_inserts(t) == []


def test_an_extract_loaded_by_this_same_run_is_not_marked_reused(tmp_path, monkeypatch):
    item = imdb_item(tmp_path, "imdb_title_ratings", "s1")
    lid = pipeline.load_id("imdb_title_ratings", pipeline.sha256_file(item.path))
    t = FakeTrino(run_rows("s1", T[0], four(["b1", "e1", lid, "a1"])), known=[lid])
    assert load(monkeypatch, t, [item]) == 0
    assert manifest_inserts(t) == []


def test_ingest_refuses_to_add_rows_to_a_run_older_than_the_newest_complete_run(
    tmp_path, monkeypatch
):
    # s1 started Nov 1 and loaded basics only (interrupted); s2 started Nov 2 and is complete.
    rows = run_rows("s1", T[0], {"imdb_title_basics": "b1"})
    rows += run_rows("s2", T[1], four(["b2", "e2", "r2", "a2"]))
    t = FakeTrino(rows)
    with pytest.raises(imdb_runs.RunOrderError, match=r"s1.*started.*before.*s2"):
        load(monkeypatch, t, [imdb_item(tmp_path, "imdb_title_episode", "s1")])
    assert manifest_inserts(t) == []
    assert not any(s.startswith("INSERT INTO iceberg.raw.imdb_") for s in t.sql)


def test_ingest_refuses_to_reuse_into_a_run_older_than_the_newest_complete_run(
    tmp_path, monkeypatch
):
    # The reuse path has the same guard: an identical extract for the old run s1 is refused.
    item = imdb_item(tmp_path, "imdb_title_ratings", "s1")
    lid = pipeline.load_id("imdb_title_ratings", pipeline.sha256_file(item.path))
    rows = run_rows("s1", T[0], {"imdb_title_basics": "b1"})
    rows += run_rows("s2", T[1], four(["b2", "e2", lid, "a2"]))
    t = FakeTrino(rows, known=[lid])
    with pytest.raises(imdb_runs.RunOrderError, match=r"s1.*started.*before.*s2"):
        load(monkeypatch, t, [item])
    assert manifest_inserts(t) == []


def test_ingest_refuses_to_reuse_a_load_that_retention_removed(tmp_path, monkeypatch):
    # Its rows are gone: a reused row pointing to it would stage an empty table.
    item = imdb_item(tmp_path, "imdb_title_ratings", "s9")
    lid = pipeline.load_id("imdb_title_ratings", pipeline.sha256_file(item.path))
    t = FakeTrino(run_rows("s1", T[0], four(["b1", "e1", lid, "a1"])), known=[lid], retired=[lid])
    with pytest.raises(imdb_runs.RetiredLoadError, match=r"removed.*cannot be reused"):
        load(monkeypatch, t, [item])
    assert manifest_inserts(t) == []


def test_make_ingest_reports_a_refusal_and_exits_2(tmp_path, monkeypatch, capsys):
    rows = run_rows("s1", T[0], {"imdb_title_basics": "b1"})
    rows += run_rows("s2", T[1], four(["b2", "e2", "r2", "a2"]))
    t = FakeTrino(rows)
    item = imdb_item(tmp_path, "imdb_title_episode", "s1")
    monkeypatch.setattr(pipeline, "DATA", tmp_path)
    monkeypatch.setattr(pipeline, "ROOT", tmp_path)
    monkeypatch.setattr(pipeline, "prepare", lambda sources, imdb=True: [item])
    monkeypatch.setattr(pipeline, "check_top10_history", lambda t, items, sources: None)
    monkeypatch.setattr(trino_load, "Trino", lambda: t)
    monkeypatch.setattr(trino_load, "ensure_schemas", lambda t: None)
    assert pipeline.run({}) == 2
    err = capsys.readouterr().err
    assert err.startswith("REFUSED: IMDb run s1 started at") and "newest complete run s2" in err


def test_the_newest_run_is_the_one_that_started_last_not_the_one_that_finished_last():
    # s1 started Nov 1 (basics), s2 started Nov 2 and completed, then s1 was completed Nov 5.
    rows = run_rows("s1", T[0], {"imdb_title_basics": "b1"})
    rows += run_rows("s2", T[1], four(["b2", "e2", "r2", "a2"]))
    rows += run_rows("s1", T[4], dict(zip(TABLES[1:], ["e1", "r1", "a1"], strict=True)))
    runs = imdb_runs.runs(rows)
    assert imdb_runs.newest(runs).filter_set == "s2"
    assert imdb_runs.newest_complete(runs).filter_set == "s2"


class RetentionTrino:
    def __init__(self, manifest_rows, live: dict[str, list[str]]):
        self.rows = manifest_rows
        self.live = live  # table -> live (loaded, not retired) load_ids, newest first
        self.sql: list[str] = []

    def q(self, sql):
        self.sql.append(sql)
        if sql.startswith(ROWS_QUERY):
            return self.rows
        if sql.startswith("SELECT load_id FROM iceberg.raw.load_manifest WHERE source"):
            table = sql.split("source = '")[1].split("'")[0]
            return [[x] for x in self.live.get(table, [])]
        return []


def test_retention_keeps_a_referenced_older_load_and_deletes_an_unreferenced_one():
    # Four complete runs. Ratings was unchanged since s1: s2 and s3 reuse r1. Keeping the two
    # newest runs (s3, s2) keeps r1 (referenced) and deletes r0 and the other s0/s1 loads.
    rows = run_rows("s0", T[0], four(["b0", "e0", "r0", "a0"]))
    rows += run_rows("s1", T[1], four(["b1", "e1", "r1", "a1"]))
    reuse_r1 = {"imdb_title_ratings": "r1"}
    rows += run_rows("s2", T[2], {"imdb_title_basics": "b2", "imdb_title_episode": "e2",
                                  "imdb_title_akas": "a2"}, reuse_r1)  # fmt: skip
    rows += run_rows("s3", T[3], {"imdb_title_basics": "b3", "imdb_title_episode": "e3",
                                  "imdb_title_akas": "a3"}, reuse_r1)  # fmt: skip
    live = {
        "imdb_title_basics": ["b3", "b2", "b1", "b0"],
        "imdb_title_episode": ["e3", "e2", "e1", "e0"],
        "imdb_title_ratings": ["r1", "r0"],
        "imdb_title_akas": ["a3", "a2", "a1", "a0"],
    }
    t, maint = RetentionTrino(rows, live), RetentionTrino([], {})
    assert retention.drop_old_loads(t, maint) == {
        "imdb_title_basics": ["b1", "b0"],
        "imdb_title_episode": ["e1", "e0"],
        "imdb_title_ratings": ["r0"],
        "imdb_title_akas": ["a1", "a0"],
    }
    deletes = [s for s in t.sql if s.startswith("DELETE FROM")]
    assert "DELETE FROM iceberg.raw.imdb_title_ratings WHERE _load_id IN ('r0')" in deletes
    assert not any("'r1'" in s for s in deletes)


def test_retention_keeps_every_load_of_a_run_started_after_the_newest_complete_run():
    # s3 is in progress (basics only); the newest complete runs are s2 and s1; s0 goes.
    rows = run_rows("s0", T[0], four(["b0", "e0", "r0", "a0"]))
    rows += run_rows("s1", T[1], four(["b1", "e1", "r1", "a1"]))
    rows += run_rows("s2", T[2], four(["b2", "e2", "r2", "a2"]))
    rows += run_rows("s3", T[3], {"imdb_title_basics": "b3"})
    live = {
        "imdb_title_basics": ["b3", "b2", "b1", "b0"],
        "imdb_title_episode": ["e2", "e1", "e0"],
        "imdb_title_ratings": ["r2", "r1", "r0"],
        "imdb_title_akas": ["a2", "a1", "a0"],
    }
    t, maint = RetentionTrino(rows, live), RetentionTrino([], {})
    assert retention.drop_old_loads(t, maint) == {
        "imdb_title_basics": ["b0"],
        "imdb_title_episode": ["e0"],
        "imdb_title_ratings": ["r0"],
        "imdb_title_akas": ["a0"],
    }
