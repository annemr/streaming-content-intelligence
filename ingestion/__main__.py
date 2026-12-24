"""Entry point: `uv run python -m ingestion <command>`, one of download, prepare, ingest,
ingest-imdb, imdb-retention, check-raw, backfill (see the Makefile)."""

import argparse
import sys

from ingestion.config import load_config


def main(argv: list[str] | None = None) -> int:
    user_agent, sources = load_config()
    parser = argparse.ArgumentParser(prog="python -m ingestion")
    sub = parser.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("download", help="one GET per source URL into data/raw/ (no retries)")
    d.add_argument("--source", action="append", choices=sorted(sources), help="default: all")
    sub.add_parser("prepare", help="validate, convert .xlsx, filter IMDb (no Trino)")
    sub.add_parser("ingest", help="Netflix only: prepare and load what is new")
    sub.add_parser("ingest-imdb", help="Netflix and IMDb: filter IMDb, load what is new")
    sub.add_parser("imdb-retention", help="keep the last 2 IMDb loads and the latest raw download")
    sub.add_parser("check-raw", help="fail unless every raw table staging reads exists")
    b = sub.add_parser("backfill", help="reload loaded files of a raw table (write-audit-publish)")
    b.add_argument("table", choices=sorted(sources))
    b.add_argument("load_id", nargs="*", help="default: every loaded, unretired load")
    args = parser.parse_args(argv)

    if args.cmd == "download":
        from ingestion.download import download

        return download(sources, user_agent, args.source or sorted(sources))
    if args.cmd == "check-raw":
        from ingestion import raw_check

        return raw_check.run(sources)
    if args.cmd == "imdb-retention":
        from ingestion import retention

        return retention.run(sources)
    if args.cmd == "backfill":
        from ingestion.pipeline import backfill

        return backfill(sources, args.table, args.load_id or None)
    from ingestion.pipeline import run

    if args.cmd == "prepare":
        return run(sources, load=False, imdb=True)
    return run(sources, load=True, imdb=args.cmd == "ingest-imdb")


if __name__ == "__main__":
    sys.exit(main())
