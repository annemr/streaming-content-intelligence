#!/usr/bin/env bash
# Smoke test: through Trino, create a schema and an Iceberg table, insert 3 rows,
# read them back, list the table's snapshots. Needs the stack up (`make up`).
# Output is for humans; the pass/fail checks live in tests/integration (run by `make smoke`).
set -euo pipefail
cd "$(dirname "$0")/.."

schema="smoke_demo_$(date +%s)"
t() { docker compose exec -T trino trino --output-format=ALIGNED --execute "$1"; }

echo "== trino: $(t 'SELECT version()' | sed -n 3p)"
t "CREATE SCHEMA iceberg.${schema}"
t "CREATE TABLE iceberg.${schema}.t (id integer, name varchar)"
t "INSERT INTO iceberg.${schema}.t VALUES (1, 'a'), (2, 'b'), (3, 'c')"
echo "== rows"
t "SELECT id, name FROM iceberg.${schema}.t ORDER BY id"
echo "== snapshots"
t "SELECT snapshot_id, operation, element_at(summary, 'added-records') AS added_records, element_at(summary, 'total-records') AS total_records FROM iceberg.${schema}.\"t\$snapshots\" ORDER BY committed_at"
t "DROP TABLE iceberg.${schema}.t"
t "DROP SCHEMA iceberg.${schema}"
echo "== done"
