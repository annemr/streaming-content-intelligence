"""Write-audit-publish on the running stack, with a made-up Top 10 global table in a
probe schema; runs in `make smoke`.

A good drop (two Sunday weeks, 4 categories x 10 ranks) passes every audit and is published:
main moves to the branch head and Trino reads the rows. A bad drop (one more week, dated a
Monday) passes the file contract's checks (header, field count, unique grain) but fails the
Sunday and contiguity audits: main stays where it was and the branch is kept. Publishing is
refused when main moved after the branch was made. Every other audit is shown to fail on a drop
broken in the one way it checks, and history_kept compares a backfilled
older load with the load before it, not with a newer one."""

from datetime import UTC, date, datetime, timedelta

import pyarrow as pa
import pytest

from ingestion import audit, wap
from ingestion.trino_load import Trino, ident

pytestmark = pytest.mark.integration

NS = "wap_probe"
SCHEMA = f"iceberg.{NS}"
TABLE = "netflix_top10_global"
COLUMNS = [
    "week", "category", "weekly_rank", "show_title", "season_title", "weekly_hours_viewed",
    "runtime", "weekly_views", "cumulative_weeks_in_top_10",
]  # fmt: skip
CATS = ["Films (English)", "Films (Non-English)", "TV (English)", "TV (Non-English)"]
T0 = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)


def drop(weeks: list[date]) -> pa.Table:
    rows = [
        {"week": w.isoformat(), "category": c, "weekly_rank": str(r), "show_title": f"S{r}{c}",
         "season_title": "", "weekly_hours_viewed": str(1000 * r), "runtime": "1.5",
         "weekly_views": str(100 * r), "cumulative_weeks_in_top_10": "1"}
        for w in weeks for c in CATS for r in range(1, 11)
    ]  # fmt: skip
    return pa.Table.from_pylist(rows, schema=pa.schema([(c, pa.string()) for c in COLUMNS]))


@pytest.fixture
def setup():
    t = Trino()
    t.q(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
    t.q(f"DROP TABLE IF EXISTS {SCHEMA}.{TABLE}")
    cols = ", ".join(f"{ident(c)} varchar" for c in COLUMNS)
    t.q(
        f"CREATE TABLE {SCHEMA}.{TABLE} ({cols}, _load_id varchar, _source_file varchar,"
        " _file_sha256 varchar, _loaded_at timestamp(6) with time zone)"
    )
    yield t, wap.load_table(TABLE, NS)
    t.q(f"DROP TABLE IF EXISTS {SCHEMA}.{TABLE}")
    t.q(f"DROP SCHEMA IF EXISTS {SCHEMA}")


def write_and_audit(t, tbl, data, lid, *, at=T0, audit_lid=None, sha=None, expected=None):
    """Write `data` as load `lid` on a branch and audit it. audit_lid / sha / expected override
    what the audits are told (to make the generic audits fail)."""
    w = wap.write_branch(tbl, data=data, load_id=lid, source_file="f.tsv", sha256=lid, loaded_at=at)
    cs = audit.checks(
        TABLE, branch=w.branch, base_snapshot_id=w.base_snapshot_id,
        load_id=audit_lid or lid, sha256=sha or lid,
        expected_rows=data.num_rows if expected is None else expected, loaded_at=at,
        schema=SCHEMA,
    )  # fmt: skip
    return w, audit.run(t, cs)


def main_count(t):
    return t.q(f"SELECT count(*) FROM {SCHEMA}.{TABLE}")[0][0]


def test_good_drop_is_published_and_bad_drop_is_blocked(setup):
    t, tbl = setup
    sun = date(2026, 11, 22)
    w1, failures = write_and_audit(t, tbl, drop([sun, sun + timedelta(7)]), "load-1")
    assert failures == []
    assert main_count(t) == 0  # written to the branch only
    wap.publish(tbl, w1)
    assert main_count(t) == 80
    tbl.refresh()
    published = tbl.current_snapshot().snapshot_id
    assert w1.branch not in tbl.metadata.refs  # removed after publishing

    bad = drop([sun, sun + timedelta(7), sun + timedelta(15)])  # 2026-12-07 is a Monday
    w2, failures = write_and_audit(t, tbl, bad, "load-2")
    assert sorted(f.split(":")[0] for f in failures) == ["weeks_are_sundays", "weeks_contiguous"]
    tbl.refresh()
    assert tbl.current_snapshot().snapshot_id == published
    assert main_count(t) == 80
    assert w2.branch in tbl.metadata.refs  # kept for inspection
    branch_rows = t.q(f"SELECT count(*) FROM {SCHEMA}.{TABLE} FOR VERSION AS OF '{w2.branch}'")
    assert branch_rows == [[80 + 120]]


def test_publish_is_refused_when_main_moved(setup):
    t, tbl = setup
    sun = date(2026, 11, 22)
    w1, _ = write_and_audit(t, tbl, drop([sun]), "load-1")
    wap.publish(tbl, w1)
    w2, failures = write_and_audit(t, tbl, drop([sun, sun + timedelta(7)]), "load-2")
    w3, _ = write_and_audit(t, tbl, drop([sun, sun + timedelta(7)]), "load-3")
    wap.publish(tbl, w3)  # main moves after w2's branch was made
    with pytest.raises(wap.AuditFailed, match="main moved"):
        wap.publish(tbl, w2)
    assert main_count(t) == 40 + 80


SUN = date(2026, 11, 22)
WEEKS = [SUN, SUN + timedelta(7), SUN + timedelta(14)]


def edited(t: pa.Table, fn) -> pa.Table:
    rows = t.to_pylist()
    rows = fn(rows)
    return pa.Table.from_pylist(rows, schema=t.schema)


def set_first(col, value, **match):
    def fn(rows):
        for r in rows:
            if all(r[k] == v for k, v in match.items()):
                r[col] = value
                break
        return rows

    return fn


BROKEN = {
    # rank 10 of one list becomes 11: ranks 1..9 and 11.
    "ranks_complete": edited(
        drop(WEEKS), set_first("weekly_rank", "11", weekly_rank="10", category=CATS[0])
    ),
    "categories_known": edited(
        drop(WEEKS), set_first("category", "Films (Other)", category=CATS[0])
    ),
    # one category is missing from the last week.
    "categories_complete": edited(
        drop(WEEKS),
        lambda rows: [
            r for r in rows if not (r["week"] == WEEKS[-1].isoformat() and r["category"] == CATS[3])
        ],
    ),
    "numbers_valid": edited(drop(WEEKS), set_first("weekly_hours_viewed", "-5")),
    "numbers_valid_text": edited(drop(WEEKS), set_first("runtime", "abc")),
    # the new file lost the first week of the published one.
    "history_kept": drop(WEEKS[1:]),
}


@pytest.mark.parametrize("name", sorted(BROKEN))
def test_each_top10_audit_fails_on_its_broken_drop(setup, name):
    t, tbl = setup
    w1, failures = write_and_audit(t, tbl, drop(WEEKS[:2]), "load-1")
    assert failures == []
    wap.publish(tbl, w1)
    _, failures = write_and_audit(t, tbl, BROKEN[name], "load-2", at=T0 + timedelta(days=1))
    assert name.removesuffix("_text") in [f.split(":")[0] for f in failures]


def test_generic_audits_fail(setup):
    t, tbl = setup
    w1, _ = write_and_audit(t, tbl, drop(WEEKS[:2]), "load-1")
    wap.publish(tbl, w1)
    later = T0 + timedelta(days=1)
    _, f = write_and_audit(t, tbl, drop(WEEKS), "load-2", at=later, expected=121)
    assert [x.split(":")[0] for x in f] == ["rows_match_file"]
    _, f = write_and_audit(t, tbl, drop(WEEKS), "load-2", at=later, sha="other")
    assert [x.split(":")[0] for x in f] == ["rows_carry_file_hash"]
    # load-1 is rewritten with 40 rows on the branch while the audit is about load-2 (0 rows).
    _, f = write_and_audit(t, tbl, drop([SUN]), "load-1", at=later, audit_lid="load-2", expected=0)
    assert "other_loads_unchanged" in [x.split(":")[0] for x in f]


def test_history_kept_compares_a_backfill_with_the_load_before_it(setup):
    t, tbl = setup
    w1, _ = write_and_audit(t, tbl, drop(WEEKS[:2]), "load-1", at=T0)
    wap.publish(tbl, w1)
    w2, f = write_and_audit(t, tbl, drop(WEEKS), "load-2", at=T0 + timedelta(days=7))
    assert f == []
    wap.publish(tbl, w2)
    # Backfill of the older load-1 (same rows, original loaded_at): load-2 is newer and has one
    # more week, but it is not "the load before", so history_kept passes.
    w3, f = write_and_audit(t, tbl, drop(WEEKS[:2]), "load-1", at=T0)
    assert f == []
    wap.publish(tbl, w3)
    assert main_count(t) == 80 + 120


def test_a_chunked_write_replaces_the_load_and_passes_the_audits(setup):
    t, tbl = setup
    w1, _ = write_and_audit(t, tbl, drop(WEEKS[:2]), "load-1")
    wap.publish(tbl, w1)
    # Reload load-1 with three weeks, written in chunks of 50 rows: 120 rows, 3 chunks.
    full = drop(WEEKS)
    chunks = [full.slice(i, 50) for i in range(0, full.num_rows, 50)]
    w = wap.write_branch(
        tbl, data=chunks, load_id="load-1", source_file="f.tsv", sha256="load-1", loaded_at=T0
    )
    assert w.rows == 120
    cs = audit.checks(
        TABLE, branch=w.branch, base_snapshot_id=w.base_snapshot_id, load_id="load-1",
        sha256="load-1", expected_rows=120, loaded_at=T0, schema=SCHEMA,
    )  # fmt: skip
    assert audit.run(t, cs) == []
    wap.publish(tbl, w)
    assert main_count(t) == 120  # the old 80 rows were replaced, not kept beside the new ones


def test_no_chunks_still_takes_the_load_out_and_a_failed_chunk_leaves_main(setup):
    t, tbl = setup
    w1, _ = write_and_audit(t, tbl, drop(WEEKS[:2]), "load-1")
    wap.publish(tbl, w1)
    tbl.refresh()
    published = tbl.current_snapshot().snapshot_id

    def failing():
        yield drop([SUN])
        raise OSError("disk gone between chunks")

    with pytest.raises(OSError, match="between chunks"):
        wap.write_branch(
            tbl, data=failing(), load_id="load-1", source_file="f.tsv", sha256="x", loaded_at=T0
        )
    tbl.refresh()
    assert tbl.current_snapshot().snapshot_id == published  # main untouched
    assert main_count(t) == 80
    # A rerun replaces the half-written branch; with no chunks the load's rows are taken out.
    w = wap.write_branch(
        tbl, data=[], load_id="load-1", source_file="f.tsv", sha256="x", loaded_at=T0
    )
    assert w.rows == 0
    n = t.q(f"SELECT count(*) FROM {SCHEMA}.{TABLE} FOR VERSION AS OF '{w.branch}'")[0][0]
    assert n == 0
    assert main_count(t) == 80
