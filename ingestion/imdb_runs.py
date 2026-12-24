"""IMDb ingest runs in the load manifest (staging rule R1; an unchanged file reuses its load).

A run is one `make ingest-imdb` filter set (`derived_from.filter_set`). Its files are its
manifest rows of kind `loaded` (rows in iceberg.raw.<table>) and `reused` (an extract
byte-identical to one already loaded: no rows copied, `derived_from.reuses` names the existing
load_id). A run is complete when it names exactly one load for each of the four IMDb tables.

Runs are ordered by when they started, their earliest manifest row, not by their newest row:
finishing an interrupted older run later must not make it look newest. Ingest refuses to add
rows to a run that started before the newest complete run (RunOrderError), and refuses to reuse a
load that retention removed (RetiredLoadError: its rows are gone). The same rules are in dbt
(`imdb_run_files()` and the test `assert_imdb_newest_run_complete`, which also fails on a run
naming a retired load); tests/test_imdb_runs.py and tests/integration/test_dbt_staging.py check
both. One difference: a manifest row without a filter set stops every Python caller here, while
dbt fails only if such rows form the newest run (none exist; both fail loudly).
"""

import json
from dataclasses import dataclass, field
from datetime import datetime

from ingestion import imdb_filter
from ingestion import trino_load as tl

TABLES = tuple(imdb_filter.IMDB_FILES.values())


class Refused(RuntimeError):
    """Ingest refuses to write; nothing of this IMDb file was written."""


class RunOrderError(Refused):
    """Rows would be added to an IMDb run older than the newest complete run."""


class RetiredLoadError(Refused):
    """An extract is identical to a load whose rows retention removed."""


@dataclass
class Run:
    filter_set: str
    started_at: datetime
    files: dict[str, list[str]] = field(default_factory=dict)  # table -> load_ids it names

    @property
    def complete(self) -> bool:
        return set(self.files) == set(TABLES) and all(len(v) == 1 for v in self.files.values())

    def load_ids(self) -> set[str]:
        return {lid for ids in self.files.values() for lid in ids}


def fetch(t) -> list:
    """Manifest rows (load_id, source, kind, derived_from, loaded_at) of the IMDb runs."""
    tables = ", ".join(tl.lit(x) for x in TABLES)
    return t.q(
        f"SELECT load_id, source, kind, derived_from, loaded_at FROM {tl.MANIFEST}"
        f" WHERE kind IN ('loaded', 'reused') AND source IN ({tables})"
    )


def filter_set(derived_from: str | None) -> str | None:
    return json.loads(derived_from).get("filter_set") if derived_from else None


def runs(rows) -> dict[str, Run]:
    out: dict[str, Run] = {}
    for load_id, source, kind, derived_from, loaded_at in rows:
        d = json.loads(derived_from) if derived_from else {}
        sid = d.get("filter_set")
        if sid is None:
            raise RuntimeError(f"{tl.MANIFEST}: IMDb row {load_id} has no filter_set")
        target = d.get("reuses") if kind == "reused" else load_id
        if target is None:
            raise RuntimeError(f"{tl.MANIFEST}: reused row {load_id} names no load (reuses)")
        r = out.setdefault(sid, Run(sid, loaded_at))
        r.started_at = min(r.started_at, loaded_at)
        r.files.setdefault(source, []).append(target)
    return out


def _by_start(rs, complete_only: bool = False) -> list[Run]:
    return sorted((r for r in rs.values() if r.complete or not complete_only),
                  key=lambda r: r.started_at, reverse=True)  # fmt: skip


def newest(rs: dict[str, Run]) -> Run | None:
    ordered = _by_start(rs)
    return ordered[0] if ordered else None


def newest_complete(rs: dict[str, Run]) -> Run | None:
    ordered = _by_start(rs, complete_only=True)
    return ordered[0] if ordered else None


def check_can_add(rs: dict[str, Run], sid: str) -> None:
    """Refuse to add rows to run `sid` if it started before the newest complete run."""
    run, done = rs.get(sid), newest_complete(rs)
    if run is None or done is None or run.filter_set == done.filter_set:
        return
    if run.started_at < done.started_at:
        raise RunOrderError(
            f"IMDb run {sid} started at {run.started_at} before the newest complete run "
            f"{done.filter_set} (started at {done.started_at}). Staging always uses the run that "
            "started last, so rows added to the older run would never be used, and completing "
            "it must not replace newer data. Refusing to load. A new `make ingest-imdb` with the "
            "current inputs starts a new run."
        )


def keep_load_ids(rs: dict[str, Run], keep: int) -> set[str] | None:
    """Loads retention must keep: those named by the newest `keep` complete runs and by any run
    that started after the newest complete run (one in progress or interrupted). None when no
    run is complete: then nothing may be deleted."""
    complete = _by_start(rs, complete_only=True)
    if not complete:
        return None
    kept = complete[:keep] + [r for r in rs.values() if r.started_at > complete[0].started_at]
    return {lid for r in kept for lid in r.load_ids()}
