"""Write-audit-publish pieces that need no stack: the TSV read keeps the Hive TEXTFILE
semantics of the old load path, the audits read
the branch and compare with main's snapshot, and backfill refuses a file that is not the one
the manifest names. Expected values are written from those rules, not from the code's output."""

from datetime import UTC, datetime

import pytest

from ingestion import audit, pipeline, trino_load, wap
from ingestion.config import Source

T0 = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


def test_tsv_read_keeps_quotes_backslashes_and_empty_fields_and_only_whole_n_is_null(tmp_path):
    p = tmp_path / "f.tsv"
    # Last line has no newline (the probe's case too).
    p.write_bytes(b'a\tb\tc\n"q"\tx\\y\t\n\\N\ta\\Nb\t""')
    t = wap.read_tsv(p, ["a", "b", "c"])
    assert t.to_pylist() == [
        {"a": '"q"', "b": "x\\y", "c": ""},
        {"a": None, "b": "a\\Nb", "c": '""'},
    ]
    assert all(str(f.type) == "string" for f in t.schema)


@pytest.mark.parametrize("batch_rows", [1, 2, 3, 7, 100])
def test_batched_read_gives_the_same_rows_in_chunks_of_at_most_batch_rows(tmp_path, batch_rows):
    p = tmp_path / "f.tsv"
    p.write_bytes(b"a\tb\n" + b"".join(f"{i}\t\\N\n".encode() for i in range(7)))
    chunks = list(wap.read_tsv_batches(p, ["a", "b"], batch_rows=batch_rows))
    assert [c.num_rows for c in chunks] == [min(batch_rows, 7 - i) for i in range(0, 7, batch_rows)]
    rows = [r for c in chunks for r in c.to_pylist()]
    assert rows == [{"a": str(i), "b": None} for i in range(7)]


def test_batched_read_of_a_header_only_file_yields_nothing(tmp_path):
    p = tmp_path / "f.tsv"
    p.write_text("a\tb\n")
    assert list(wap.read_tsv_batches(p, ["a", "b"], batch_rows=2)) == []


def test_batched_read_crosses_pyarrow_block_boundaries(tmp_path, monkeypatch):
    # Small blocks make open_csv return many small record batches; chunks are still exact.
    real = wap._csv_options

    def small_blocks(columns):
        ro, po, co = real(columns)
        return (
            wap.pacsv.ReadOptions(column_names=ro.column_names, skip_rows=1, block_size=64),
            po,
            co,
        )

    monkeypatch.setattr(wap, "_csv_options", small_blocks)
    p = tmp_path / "f.tsv"
    p.write_text("a\tb\n" + "".join(f"{i}\tvalue-{i}\n" for i in range(500)))
    chunks = list(wap.read_tsv_batches(p, ["a", "b"], batch_rows=120))
    assert [c.num_rows for c in chunks] == [120, 120, 120, 120, 20]
    assert [r["a"] for c in chunks for r in c.to_pylist()] == [str(i) for i in range(500)]


def test_tsv_read_skips_only_the_header(tmp_path):
    p = tmp_path / "f.tsv"
    p.write_text("a\tb\n1\t2\n3\t4\n")
    assert wap.read_tsv(p, ["a", "b"]).num_rows == 2


def test_branch_name_is_a_safe_identifier_per_load():
    assert wap.branch_name("netflix_top10_global-37fbd92dcf9b8c43") == (
        "audit_netflix_top10_global_37fbd92dcf9b8c43"
    )


def checks(table, base=11):
    return audit.checks(
        table, branch="audit_x", base_snapshot_id=base, load_id="lid", sha256="s",
        expected_rows=40, loaded_at=T0,
    )  # fmt: skip


def test_every_table_gets_the_three_generic_audits_on_the_branch():
    cs = checks("imdb_title_basics")
    assert [c.name for c in cs] == [
        "rows_match_file", "rows_carry_file_hash", "other_loads_unchanged",
    ]  # fmt: skip
    assert all("FOR VERSION AS OF 'audit_x'" in c.sql for c in cs)
    assert "abs(count(*) - 40)" in cs[0].sql
    assert "FOR VERSION AS OF 11" in cs[2].sql  # other loads compared with main's snapshot


def test_top10_gets_the_anomaly_audits_and_history_only_when_main_has_a_snapshot():
    names = [c.name for c in checks("netflix_top10_global")]
    assert names[3:] == [
        "weeks_are_sundays", "weeks_contiguous", "categories_known", "ranks_complete",
        "categories_complete", "numbers_valid", "history_kept",
    ]  # fmt: skip
    first = [c.name for c in checks("netflix_top10_countries", base=None)]
    assert "history_kept" not in first
    other = next(
        c for c in checks("netflix_top10_countries", base=None) if c.name == "other_loads_unchanged"
    )
    assert "FOR VERSION AS OF" in other.sql and "<> 'lid'" in other.sql


def test_countries_lists_are_per_country_and_two_categories():
    cs = {c.name: c.sql for c in checks("netflix_top10_countries")}
    assert "GROUP BY country_iso2, week, category" in cs["ranks_complete"]
    assert "count(DISTINCT category) <> 2" in cs["categories_complete"]


class ManifestTrino:
    def __init__(self, rows):
        self.rows = rows

    def q(self, sql):
        if sql.startswith("SELECT load_id, landed_path"):
            return self.rows
        return []


SRC = {"tbl": Source(name="tbl", page="", urls=(), pattern="*.tsv", format="tsv", header="a\tb",
                     min_rows=1, max_rows=10)}  # fmt: skip


def run_backfill(monkeypatch, tmp_path, rows, load_ids=None):
    monkeypatch.setattr(pipeline, "DATA", tmp_path)
    monkeypatch.setattr(pipeline, "ROOT", tmp_path)
    monkeypatch.setattr(trino_load, "Trino", lambda: ManifestTrino(rows))
    loaded = []
    monkeypatch.setattr(trino_load, "ensure_raw_table", lambda t, table, columns: None)
    monkeypatch.setattr(trino_load, "load_tsv", lambda t, **kw: (loaded.append(kw), (2, "u"))[1])
    return pipeline.backfill(SRC, "tbl", load_ids), loaded


def test_backfill_reloads_with_the_manifest_load_id_and_loaded_at(tmp_path, monkeypatch):
    f = tmp_path / "f.tsv"
    f.write_text("a\tb\n1\t2\n3\t4\n")
    rows = [["tbl-1", "f.tsv", pipeline.sha256_file(f), 2, T0]]
    code, loaded = run_backfill(monkeypatch, tmp_path, rows)
    assert code == 0
    assert [(k["load_id"], k["loaded_at"], k["expected_rows"]) for k in loaded] == [
        ("tbl-1", T0, 2)
    ]


def test_backfill_refuses_a_file_whose_bytes_differ_from_the_manifest(
    tmp_path, monkeypatch, capsys
):
    f = tmp_path / "f.tsv"
    f.write_text("a\tb\n1\t2\n3\t4\n")
    code, loaded = run_backfill(monkeypatch, tmp_path, [["tbl-1", "f.tsv", "0" * 64, 2, T0]])
    assert (code, loaded) == (2, [])
    assert "sha256 differs from the manifest" in capsys.readouterr().err


def test_backfill_refuses_an_unknown_load_id(tmp_path, monkeypatch, capsys):
    code, loaded = run_backfill(monkeypatch, tmp_path, [["tbl-1", "f.tsv", "x", 2, T0]], ["nope"])
    assert (code, loaded) == (2, [])
    assert "not a loaded, unretired load of tbl: ['nope']" in capsys.readouterr().err


def test_backfill_refuses_a_missing_file(tmp_path, monkeypatch, capsys):
    code, _ = run_backfill(monkeypatch, tmp_path, [["tbl-1", "gone.tsv", "x", 2, T0]])
    assert code == 2 and "is not on disk" in capsys.readouterr().err


@pytest.mark.parametrize("rows_in_manifest", [1, 3])
def test_backfill_refuses_a_row_count_other_than_the_manifest(
    tmp_path, monkeypatch, capsys, rows_in_manifest
):
    f = tmp_path / "f.tsv"
    f.write_text("a\tb\n1\t2\n3\t4\n")
    rows = [["tbl-1", "f.tsv", pipeline.sha256_file(f), rows_in_manifest, T0]]
    code, loaded = run_backfill(monkeypatch, tmp_path, rows)
    assert (code, loaded) == (2, [])
    assert "contract range" in capsys.readouterr().err
