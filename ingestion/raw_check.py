"""`make transform` guard: every raw table that staging reads must exist in iceberg.raw.

dbt would also fail on a missing table, but with a Trino error that does not say what to run. This
check fails first, names the missing tables and says how to create them.
"""

from ingestion import trino_load as tl


def required_tables(sources) -> list[str]:
    """The raw tables staging reads: one per configured source, plus the load manifest and the
    retired loads (IMDb run resolution)."""
    return sorted(sources) + [tl.MANIFEST.rsplit(".", 1)[1], tl.RETIRED.rsplit(".", 1)[1]]


def missing_tables(t, sources) -> list[str]:
    have = {r[0] for r in t.q(f"SHOW TABLES FROM {tl.RAW_SCHEMA}")}
    return [name for name in required_tables(sources) if name not in have]


def run(sources, t=None) -> int:
    t = t or tl.Trino()
    missing = missing_tables(t, sources)
    if missing:
        print(
            f"ERROR: {tl.RAW_SCHEMA} has no table {', '.join(missing)}. "
            "run make ingest-imdb (it loads Netflix and IMDb), then make transform again."
        )
        return 2
    print(f"raw tables present: {', '.join(required_tables(sources))}")
    return 0
