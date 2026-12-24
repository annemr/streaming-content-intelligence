# Streaming Content Intelligence Platform

A lakehouse I built on an 8 GB laptop to answer one question: does a Netflix title's first charted week tell you how long it will last?

Built with Apache Iceberg, Trino, dbt, Dagster, DataJunction, Streamlit, Garage and Postgres, on Docker.

**Result:** don't judge a title by its first charted week alone. A run's first charted week is its first week in the global Top 10, which may come long after the title's release. Across 4,056 runs in Netflix's global Top 10 from 2021-07-04 to 2026-12-06, the top fifth by hours in the first charted week stayed for a median of 4 to 5 weeks, and the bottom fifth for 1 to 2. But big launches also lose a slightly larger share of their viewing each week: among the runs with a half-life (42% to 53% per list), half-life against hours in the first charted week has Spearman ρ −0.16 to −0.18. Full results and method: [MEMO.md](MEMO.md); new releases against catalog titles: [docs/analysis/release-cohorts-results.md](docs/analysis/release-cohorts-results.md). New releases and catalog titles differ. A first charted week predicts weeks charted much less for catalog films (ρ 0.23 and 0.44) than for new-release films (0.72 and 0.71). Even the biggest catalog films stayed a median of 2 weeks, against 4 for the biggest new releases.

![Median weeks in the Top 10 by quintile of hours in the first charted week, per list](docs/analysis/staying-power/figures/fig2_weeks_by_quintile.svg)

## The problem

Netflix publishes two kinds of viewing data. Every week there is a Top 10 per list (films and TV, English and non-English), globally and for each country. Twice a year there is a What We Watched report with hours for every title. Neither has an identifier that other datasets use, and Netflix revises the weekly files after publication. I wanted to know whether a strong first week predicts a long run. To answer that honestly I needed:
- a weekly history loaded so that a bad file can't reach it;
- a title model that treats each season as its own run;
- a link to IMDb for release years and title types;
- metric definitions fixed before I looked at the answer.

All of it had to fit in the 4,918 MB the WSL VM gets on my laptop.

## Architecture

```mermaid
flowchart LR
    NF["Netflix Top 10 TSVs and<br/>What We Watched reports"] --> DL["make download<br/>git-ignored data/raw"]
    IM["IMDb non-commercial<br/>datasets"] --> DL
    DL --> ING["ingestion (Python, pyiceberg)<br/>write to a branch, audit, publish"]
    ING --> RAW[("Iceberg raw tables<br/>Garage storage, JDBC catalog on Postgres")]
    RAW --> STG["dbt on Trino: staging"]
    STG --> MAT["title matcher<br/>Netflix to IMDb"]
    MAT --> MARTS["dbt on Trino: marts and metric models"]
    STG --> MARTS
    MARTS --> DJ["DataJunction<br/>governed metrics"]
    DJ --> DASH["Streamlit dashboard"]
    MARTS --> AN["staying-power analysis<br/>saved SQL, figures"]
    AN --> MEMO["MEMO.md"]
    AN --> DASH
    DAG["Dagster weekly schedule"] -.-> ING
    DAG -.-> STG
```

Each load is written to its own Iceberg branch, audited in Trino, and published only if every check passes. dbt builds staging, a dimensional model at the grains Netflix publishes, and one model per metric. DataJunction registers the metrics on top of those models. The dashboard runs only the SQL that DataJunction generates, so the numbers on screen can't drift from the semantic layer.

![Weeks charted: the 10 longest runs, Films (English)](docs/assets/dashboard-weeks-charted.png)

![Decay half-life: the distribution for one list, and one film's weekly hours](docs/assets/dashboard-half-life.png)

![Catalog share by content type over the half-year reports](docs/assets/dashboard-content-type-share.png)

There is also [a short tour of every page](docs/assets/dashboard-tour.gif). The screenshots come from a full-data run on a later Netflix download than the analysis (weeks to 2026-12-13, against 2026-12-06).

## How I verified it

- **Title matching held up on a holdout set.** I tuned the matching rules on a first golden set, then locked them and scored a holdout set of 50 titles they had never seen. The rules auto-matched 38 of the 49 scored titles, and 37 of those matches were correct (97.4% precision, with 38 of 49 auto-matched). The rest went to a review queue.
- **Every load goes through write-audit-publish.** Each file is written to its own Iceberg branch, audited in Trino, and published only if every audit passes. A seeded bad file was blocked and `main` did not move.
- **A backfill reproduces the same tables.** Reloading 17 loads into 7 raw tables left the digests of all 8 raw tables, the load manifest included, identical before and after.
- **Golden tests on hand-built inputs.** Staging, the metrics and the analysis queries each have small made-up inputs with expected values worked out by hand. All 10 deliberately broken versions of the analysis queries fail them.

## Problems I hit

- **Memory on an 8 GB laptop.** Trino failed the TPC-H sf1 write at `-Xmx512M` and `-Xmx768M` (exit 137), so it runs at `-Xmx1G`. Even then it used about 1.25 GiB outside the heap. Most of that was glibc: 96 malloc arenas held 1,209.3 MiB. I trimmed the native heap every 10 s and capped the arenas at 4. Trino's peak anonymous memory then stayed between 1,767.2 and 1,813.0 MiB, against up to 2,254.8 MiB in the control runs. The cost: 5 of 27 runs took more than 1.25 times as long as the same control run.
- **The matcher ran Trino out of heap.** Its first version wrote results with `INSERT ... VALUES`. The first run worked. The second, after I added release years from What We Watched, failed with a Java heap out-of-memory error in Trino. It now uploads the results to Garage as a TSV file, which Trino reads through an external table, the same path the raw loads use.

## How to run it

```
make env setup                     # .env with random secrets, dependencies, git hook
make up                            # Garage, Postgres, Trino
make download                      # one GET per source file into data/raw/
make ingest-imdb                   # Netflix and IMDb into iceberg.raw
make transform                     # dbt build: staging and the first marts
make match                         # title matcher, then the marts that need it
make up PROFILES="datajunction" && make semantic
make dashboard                     # http://127.0.0.1:8501
make check                         # offline: lint, tests, dbt parse
```

`make help` lists every target. Versions are pinned: container images by digest in [compose.yaml](compose.yaml), Python packages in [uv.lock](uv.lock), and DataJunction in [infra/datajunction/requirements.txt](infra/datajunction/requirements.txt).

## Repo layout

```
ingestion/          download, file contracts, write-audit-publish loads into Iceberg
dbt/                staging, dimensional model and metric models, on Trino
matching/           Netflix-to-IMDb title matcher
semantic/           DataJunction registration
dashboard/          Streamlit app
analysis/           staying-power queries, independent check, figures, report
orchestration/      Dagster weekly schedule
infra/              Trino, Garage, Postgres and DataJunction configuration
tests/              unit, golden and integration tests
docs/analysis/      predictions, results, figures and saved query outputs
docs/assets/        dashboard screenshots
```

## Limitations

- Only titles that reached a global Top 10 are in the analysis, so the result says nothing about titles that never charted.
- Netflix changes past weeks between downloads: [22 rows each way](docs/analysis/staying-power/results/x06_load_diff.txt) differed between two loads. Staging reads the latest load, so an earlier measurement may not reproduce exactly.
- Each list is ranked on its own, so weeks charted can't be compared across lists.

The full list, each with its status, is in [docs/limitations.md](docs/limitations.md).

## Data and licences

- **Netflix Top 10** (weekly TSVs) and **What We Watched** engagement reports, from Netflix's public Top 10 site and newsroom, for personal, non-commercial use.
- **IMDb non-commercial datasets** (`title.basics`, `title.episode`, `title.ratings`, `title.akas`), for personal, non-commercial use.

Raw files are never committed. `make download` fetches them into the git-ignored `data/` folder, and only code and aggregated outputs are in this repository. No per-title IMDb value is published.

The code is MIT-licensed. The data belongs to Netflix and IMDb and is not covered by this licence.

This project is not affiliated with Netflix; it uses Netflix's publicly published data.

Information courtesy of IMDb (https://www.imdb.com). Used with permission.

Built by Samhitha Annem · [LinkedIn](https://www.linkedin.com/in/samhitha-ar/)
