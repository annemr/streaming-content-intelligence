-- Dagster's run, event-log and schedule storage gets its own database on the shared Postgres.
-- Runs once, when the Postgres data directory is first created. On a volume
-- that already exists, create it once by hand (CREATE DATABASE dagster).
CREATE DATABASE dagster;
