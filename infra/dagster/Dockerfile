# Dagster webserver image, started only with the `dagster` Compose profile.
# Both base images are pinned by tag AND digest. Age rule: the
# newest python tag pushed at least 14 days before 2026-12-02 (3.12.15-slim-trixie, pushed
# 2026-10-22; 3.12.16 was pushed 2026-11-28). uv 0.13.8 is the version used on the host.
# Python packages come from uv.lock only (`--locked`), so they match what the tests ran against.
FROM ghcr.io/astral-sh/uv:0.13.8@sha256:5cc1805e2426484abca4ad46ea783bab281fdb225fd82d8ce6d66a81254bac85 AS uv

FROM python:3.12.15-slim-trixie@sha256:a0f57064cbdcd6285fa45f51237ab0b35ea8ebaed06a1f5973e89e19dfb86704
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project --no-default-groups --group dbt --group dagster
ENV PATH="/app/.venv/bin:${PATH}" \
    DAGSTER_HOME=/dagster_home \
    DAGSTER_DBT_TARGET_PATH=/tmp/dbt_target
COPY infra/dagster/dagster.yaml /dagster_home/dagster.yaml
# dbt/ and orchestration/ are mounted read-only by compose.yaml; nothing is written to them.
