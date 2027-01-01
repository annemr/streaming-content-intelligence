# streaming-content-intelligence
# `make check` = lint + tests + `dbt parse` (offline: never needs Trino).
# `make check-dbt` = `dbt build` on the sample data and the golden fixtures against Trino, plus
#                    the golden tests (needs `make up`; no real raw data needed).
# `make transform`  = `dbt build` on the real raw tables: staging and the marts that need only
#                    staging, then source freshness. `make match` builds the matcher's
#                    output and the marts that depend on it.
# `make all`   = full rebuild from raw: check, ingest, ingest-imdb, transform, match.

SHELL := /usr/bin/env bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

UV ?= uv
COMPOSE_FILE ?= compose.yaml
# Space-separated Compose profiles to enable, e.g. `make up PROFILES="dagster dj"`.
PROFILES ?=
PROFILE_FLAGS := $(foreach p,$(PROFILES),--profile $(p))

# Trino as seen from the host (compose publishes it on 127.0.0.1 only).
TRINO_HOST ?= 127.0.0.1
TRINO_PORT ?= 8080
export DBT_TRINO_HOST := $(TRINO_HOST)
export DBT_TRINO_PORT := $(TRINO_PORT)
DBT_FLAGS := --project-dir dbt --profiles-dir dbt

.PHONY: help setup sync lint test dbt-parse trino-up check check-dbt check-pinned check-dagster transform transform-dev match match-golden semantic dashboard weekly schedule-install docs all env up down smoke smoke-large download ingest ingest-imdb imdb-retention backfill

help:
	@echo "Targets: setup sync lint test dbt-parse check check-dbt check-dagster transform transform-dev match match-golden semantic dashboard weekly schedule-install docs all env up down smoke smoke-large download ingest ingest-imdb imdb-retention backfill"
	@echo "  make check                        offline: lint, tests, dbt parse"
	@echo "  make check-dbt / check-dagster    need the stack up: dbt build + golden tests / Dagster CLI test"
	@echo "  make env                          once per clone: create .env with random secrets"
	@echo "  make smoke / make smoke-large     need the stack up: Iceberg demo + tests / TPC-H sf1 write"
	@echo "  make download                     one GET per source file into data/raw/ (no retries)"
	@echo "  make ingest                       needs the stack up: load new landed files into iceberg.raw"
	@echo "  make backfill TABLE=<t> [LOADS=..] needs the stack up: reload loaded files of a raw table"
	@echo "  make transform-dev                needs make transform first: dev sample (raw_dev) + staging in analytics_dev"
	@echo "  make match / match-golden         need the stack up: title matcher + dbt checks / golden report"
	@echo "  make semantic                     needs PROFILES=\"datajunction\" up: register the metrics"
	@echo "  make dashboard                    Streamlit dashboard on http://127.0.0.1:8501 (needs make semantic)"
	@echo "  make setup                        once per clone: install deps and the git pre-commit hook"
	@echo "  make up PROFILES=\"<profile> ...\"  to start optional Compose services"

setup: sync
	$(UV) run pre-commit install

sync:
	$(UV) sync --locked

lint: sync
	$(UV) run ruff check .
	$(UV) run ruff format --check .
	$(UV) run sqlfluff lint .

test: sync
	$(UV) run pytest

# Offline: parses the dbt project (models, tests, contracts, Jinja) without a connection. `dbt
# compile` is not used because it opens a Trino connection.
dbt-parse: sync
	$(UV) run dbt parse $(DBT_FLAGS)

check: lint test dbt-parse

# Fails loudly, before anything else runs, when Trino is not up.
trino-up:
	@curl -fsS --max-time 5 http://$(TRINO_HOST):$(TRINO_PORT)/v1/info >/dev/null 2>&1 || { \
	  echo "ERROR: Trino is not reachable at $(TRINO_HOST):$(TRINO_PORT). run make up" >&2; exit 1; }

# `dbt build` on the sample data and the fixtures against Trino, then the golden tests (hand-computed
# rows) and the "tests can fail" proofs. Run it after any change to dbt.
# Fixture mode: the raw source points at the target schema. The fixture seeds
# load first, because dbt does not know that the staging models read them; the build then runs
# the sample, staging on the fixtures and every test.
check-dbt: trino-up sync
	$(UV) run dbt seed $(DBT_FLAGS) --select tag:fixture --vars '{use_fixtures: true}'
	$(UV) run dbt build $(DBT_FLAGS) --exclude tag:fixture --vars '{use_fixtures: true}'
	$(UV) run pytest -m dbt tests/integration

# The pinned analysis schema (analysis/pinned.py): the copy still matches its manifest and tag, and
# Trino's plan for every published analysis query reads only that schema. Needs the stack up and
# the pinned schema made; not in CI, which has no real data.
check-pinned: trino-up sync
	$(UV) run python -m analysis.pinned verify
	$(UV) run pytest -m pinned tests/integration

# Dagster CLI materialization on the host, run storage in the `dagster` database on Postgres.
check-dagster: trino-up sync
	$(UV) run pytest -m dagster tests/integration

# Ingestion. Raw files land in the git-ignored data/raw/<source>/:
# `make download` fetches them (one GET per file, no retries), or they are added by hand there.
# `make ingest` validates, converts .xlsx, filters IMDb, and loads what is new into iceberg.raw.
download: sync
	$(UV) run python -m ingestion download

# Netflix only. IMDb is refreshed on demand (monthly) with ingest-imdb.
ingest: trino-up sync
	$(UV) run python -m ingestion ingest

ingest-imdb: trino-up sync
	$(UV) run python -m ingestion ingest-imdb

# Backfill: reload loaded files of one raw table through write-audit-publish, keeping
# their load_id and loaded_at. LOADS: space-separated load_ids (default: every loaded load).
backfill: trino-up sync
	@test -n "$(TABLE)" || { echo "usage: make backfill TABLE=<raw table> [LOADS=\"<load_id> ...\"]"; exit 2; }
	$(UV) run python -m ingestion backfill $(TABLE) $(LOADS)

# Deletes data: IMDb loads older than the newest 2 and older raw IMDb downloads.
imdb-retention: trino-up sync
	$(UV) run python -m ingestion imdb-retention

# Staging on the real raw tables (iceberg.raw) into schema analytics (plus the marts
# that do not depend on the matcher): contracts, grain
# tests and source tests, then source freshness (R7; an error-level breach fails the target).
# Stops first, naming what to run, if a raw table is missing.
transform: trino-up sync
	$(UV) run python -m ingestion check-raw
	DBT_SCHEMA=analytics $(UV) run dbt build $(DBT_FLAGS) --exclude tag:sample tag:fixture source:matching+
	DBT_SCHEMA=analytics $(UV) run dbt source freshness $(DBT_FLAGS)

# Dev sample: builds iceberg.raw_dev (about 3% of Netflix title
# families by hash, the golden titles, their IMDb candidates) from the full staging, then the same
# dbt build as `make transform` on it, into schema analytics_dev. Needs `make transform` first.
transform-dev: trino-up sync
	$(UV) run python -m devsample
	DBT_SCHEMA=analytics_dev $(UV) run dbt build $(DBT_FLAGS) --exclude tag:sample tag:fixture source:matching+ --vars '{raw_schema: raw_dev}'
	DBT_SCHEMA=analytics_dev $(UV) run dbt source freshness $(DBT_FLAGS) --vars '{raw_schema: raw_dev}'

# Full rebuild from the landed raw files: both ingests, so it includes Netflix
# and IMDb, then staging. Needs the stack up and the raw files under data/raw/ (make download).
all: check ingest ingest-imdb transform match

# Title matching: the Python matcher writes iceberg.matching, then dbt checks its
# output (contract, coverage and grain tests) and builds the review queue (`source:matching+`,
# schema analytics). Excluded from `make transform`: on a clean checkout staging is built before
# the matcher runs.
match: trino-up sync
	$(UV) run python -m matching run
	DBT_SCHEMA=analytics $(UV) run dbt build $(DBT_FLAGS) --select source:matching+

# The golden check: the golden file's hash test, then the golden precision report.
# Needs the hand-checked, git-ignored data/matching-golden-imdb.tsv, so it is not part of `make all`.
match-golden: trino-up sync
	$(UV) run pytest -m local_data
	$(UV) run python -m matching.golden

# Register the metrics and dimensions in DataJunction (idempotent).
# Needs `make up PROFILES="datajunction"`, `make transform` and `make match` (the metric models).
semantic: sync
	$(UV) run python -m semantic.datajunction

# The dashboard (governed metrics from DataJunction, plus the saved analysis findings).
# Local only: bound to 127.0.0.1, and Streamlit's usage statistics are off.
dashboard: sync
	$(UV) run streamlit run dashboard/app.py --server.headless true --server.address 127.0.0.1 \
		--server.port 8501 --browser.gatherUsageStats false

# The weekly refresh. `make weekly` runs it now (same entry point as cron);
# `make schedule-install` puts the Tuesday run and the @reboot catch-up in the user's crontab
# (replacing an older copy of the block, keeping every other line). Logs: data/logs/weekly/.
weekly: sync
	$(UV) run python -m orchestration.weekly

schedule-install: sync
	$(UV) run python -m orchestration.schedule install

# dbt docs: catalog and docs site in dbt/target/ (needs Trino for the catalog).
# DBT_SCHEMA: the schema whose tables fill the catalog (default analytics; CI: dbt_sample).
docs: trino-up sync
	DBT_SCHEMA=$(or $(DBT_SCHEMA),analytics) $(UV) run dbt docs generate $(DBT_FLAGS)

# Creates .env with random secrets, once. Refuses to overwrite an existing .env.
# Formats follow the Garage v2.5.0 quick-start: access key "GK" + 32 hex, secret 64 hex, rpc secret 64 hex.
env:
	@test ! -f .env || { echo "ERROR: .env already exists; not overwriting it." >&2; exit 1; }
	@{ echo "POSTGRES_USER=lakehouse"; \
	   echo "POSTGRES_PASSWORD=$$(openssl rand -hex 16)"; \
	   echo "GARAGE_RPC_SECRET=$$(openssl rand -hex 32)"; \
	   echo "GARAGE_ADMIN_TOKEN=$$(openssl rand -base64 32)"; \
	   echo "GARAGE_DEFAULT_ACCESS_KEY=GK$$(openssl rand -hex 16)"; \
	   echo "GARAGE_DEFAULT_SECRET_KEY=$$(openssl rand -hex 32)"; \
	   echo "DJ_SECRET=$$(openssl rand -hex 8)"; \
	   echo "DJ_PASSWORD=$$(openssl rand -hex 16)"; } > .env
	@chmod 600 .env
	@echo "Wrote .env (random secrets, mode 600)."

# Needs the stack up (`make up`). Runs the tests marked `integration`, minus the slow `large` ones.
smoke: sync
	bash scripts/smoke.sh
	$(UV) run pytest -m "integration and not large and not dbt and not dagster and not pinned" tests/integration

# TPC-H sf1 lineitem CTAS: multipart write to Garage. Memory heavy.
smoke-large: sync
	$(UV) run pytest -m large tests/integration

up:
	@test -f $(COMPOSE_FILE) || { echo "ERROR: $(COMPOSE_FILE) not found. The local lakehouse is not set up." >&2; exit 1; }
	docker compose -f $(COMPOSE_FILE) $(PROFILE_FLAGS) up -d --wait

down:
	@test -f $(COMPOSE_FILE) || { echo "ERROR: $(COMPOSE_FILE) not found. The local lakehouse is not set up." >&2; exit 1; }
	docker compose -f $(COMPOSE_FILE) $(PROFILE_FLAGS) down
