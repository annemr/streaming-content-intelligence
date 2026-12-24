"""`make transform` guard: every raw table staging reads must exist, or it says what to run.

Expected table names are written out by hand from the sources and the manifest, not taken
from the code under test.
"""

from ingestion import raw_check

SOURCES = {name: None for name in (
    "netflix_top10_global", "netflix_top10_countries", "netflix_www", "imdb_title_basics",
    "imdb_title_episode", "imdb_title_ratings", "imdb_title_akas",
)}  # fmt: skip
ALL = [
    "imdb_title_akas", "imdb_title_basics", "imdb_title_episode", "imdb_title_ratings",
    "load_manifest", "load_retired", "netflix_top10_countries", "netflix_top10_global",
    "netflix_www",
]  # fmt: skip


class FakeTrino:
    def __init__(self, tables):
        self.tables = tables
        self.sql = []

    def q(self, sql):
        self.sql.append(sql)
        return [[t] for t in self.tables]


def test_passes_when_every_table_exists(capsys):
    t = FakeTrino(ALL)
    assert raw_check.run(SOURCES, t) == 0
    assert t.sql == ["SHOW TABLES FROM iceberg.raw"]
    assert "raw tables present" in capsys.readouterr().out


def test_fails_naming_the_missing_tables_and_the_command(capsys):
    t = FakeTrino([n for n in ALL if n not in ("imdb_title_akas", "load_manifest")])
    assert raw_check.run(SOURCES, t) == 2
    out = capsys.readouterr().out
    assert "iceberg.raw has no table imdb_title_akas, load_manifest" in out
    assert "run make ingest-imdb" in out


def test_an_empty_raw_schema_fails():
    assert raw_check.run(SOURCES, FakeTrino([])) == 2
