-- Tables for Trino's Iceberg JDBC catalog. The Trino 483 docs say the JDBC catalog
-- "requires the metadata tables to already exist". DDL taken from Apache Iceberg 1.11.0,
-- core/src/main/java/org/apache/iceberg/jdbc/JdbcUtil.java:
--   V0_CREATE_CATALOG_SQL, V1_UPDATE_CATALOG_SQL, CREATE_NAMESPACE_PROPERTIES_TABLE_SQL.
-- Runs once, when the Postgres data directory is first created (POSTGRES_DB = iceberg_catalog).

CREATE TABLE IF NOT EXISTS iceberg_tables (
    catalog_name VARCHAR(255) NOT NULL,
    table_namespace VARCHAR(255) NOT NULL,
    table_name VARCHAR(255) NOT NULL,
    metadata_location VARCHAR(1000),
    previous_metadata_location VARCHAR(1000),
    PRIMARY KEY (catalog_name, table_namespace, table_name)
);

ALTER TABLE iceberg_tables ADD COLUMN IF NOT EXISTS iceberg_type VARCHAR(5);

CREATE TABLE IF NOT EXISTS iceberg_namespace_properties (
    catalog_name VARCHAR(255) NOT NULL,
    namespace VARCHAR(255) NOT NULL,
    property_key VARCHAR(255),
    property_value VARCHAR(1000),
    PRIMARY KEY (catalog_name, namespace, property_key)
);
