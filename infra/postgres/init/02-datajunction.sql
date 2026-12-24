-- DataJunction gets its own database on the shared Postgres. The service
-- runs behind a Compose profile; this script only creates the empty database.
CREATE DATABASE datajunction;
