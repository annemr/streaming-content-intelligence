# DataJunction core server, started only with the `datajunction` Compose profile.
# DataJunction publishes PyPI packages but no official server image (its release workflow,
# .github/workflows/publish.yml at v0.0.287, publishes to PyPI and npm only), so the image is built here.
# The base images are pinned by tag and digest, as for Dagster (infra/dagster/Dockerfile). Python
# packages come from requirements.txt, which pins every package with its hash
# (datajunction-server 0.0.287, the newest release before the project cutoff of 2026-11-16).
FROM ghcr.io/astral-sh/uv:0.13.8@sha256:5cc1805e2426484abca4ad46ea783bab281fdb225fd82d8ce6d66a81254bac85 AS uv

FROM python:3.12.15-slim-trixie@sha256:a0f57064cbdcd6285fa45f51237ab0b35ea8ebaed06a1f5973e89e19dfb86704
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY infra/datajunction/requirements.txt ./
RUN uv venv /app/.venv && uv pip install --python /app/.venv/bin/python --require-hashes -r requirements.txt
ENV PATH="/app/.venv/bin:${PATH}"
# Run as an unprivileged user (the API needs no root; its file cache is in /tmp).
RUN useradd --system --no-create-home dj
USER dj
# The metadata schema is migrated with the alembic scripts shipped in the package, then the API
# starts. WRITER_DB__URI and READER_DB__URI come from compose.yaml (pydantic-settings nesting).
# The migration runs in a subshell: uvicorn must start from /app, because inside the package directory
# `import mcp` would find DataJunction's own mcp/ folder instead of the mcp library.
CMD ["sh", "-c", "(cd /app/.venv/lib/python3.12/site-packages/datajunction_server && alembic -x uri=\"$WRITER_DB__URI\" upgrade head) && exec uvicorn datajunction_server.api.main:app --host 0.0.0.0 --port 8000"]
