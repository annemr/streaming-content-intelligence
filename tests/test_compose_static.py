"""Static checks on the local lakehouse files. They need the docker CLI, not a running stack.

Expected values are hand-written from the pinned digests and tags and the stack's rules
(heap cap at most 2 GB, core services have no profile). None are copied from program output.
"""

import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Pinned versions, copied by hand.
PINNED_IMAGES = {
    "garage": (
        "dxflrs/garage:v2.5.0@sha256:"
        "677e5b758e4425a325b811c425c026bf35a4bf42f7ddbaa773de3f4fd779a5a5"
    ),
    "postgres": (
        "postgres:18.7-trixie@sha256:"
        "64c8b0d31e4ab6ea665e8426ea406a94bf52de3c05b3a4a8bf713704eefa9328"
    ),
    "trino": (
        "trinodb/trino:483@sha256:db58cc93e593a2706553745f276bb119c9810e69918be56ecde088ba7ccb0534"
    ),
}

# Sentinels: if one of these shows up inside a committed file, a secret leaked into git.
SENTINELS = {
    "POSTGRES_USER": "sentinel_pg_user",
    "POSTGRES_PASSWORD": "sentinel_pg_password_9f3a",
    "GARAGE_RPC_SECRET": "sentinel_rpc_secret_1c7e",
    "GARAGE_ADMIN_TOKEN": "sentinel_admin_token_5b2d",
    "GARAGE_DEFAULT_ACCESS_KEY": "sentinel_access_key_77aa",
    "GARAGE_DEFAULT_SECRET_KEY": "sentinel_secret_key_42cc",
    "DJ_SECRET": "sentinel_dj_0a1b",  # 16 characters, as the A128GCM key must be
}


def _compose_config(*profiles: str) -> dict:
    env = {**os.environ, **SENTINELS}
    profile_flags = [arg for p in profiles for arg in ("--profile", p)]
    out = subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            str(ROOT / "compose.yaml"),
            *profile_flags,
            "config",
            "--format",
            "json",
        ],  # fmt: skip
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(out.stdout)


def test_core_services_are_exactly_garage_postgres_trino_with_pinned_digests():
    services = _compose_config()["services"]
    core = {name: svc for name, svc in services.items() if not svc.get("profiles")}
    assert set(core) == {"garage", "postgres", "trino"}
    for name, image in PINNED_IMAGES.items():
        assert core[name]["image"] == image


def test_every_image_is_pinned_by_tag_and_digest_never_latest():
    for name, svc in _compose_config()["services"].items():
        image = svc["image"]
        assert re.fullmatch(r"[\w./-]+:[\w.-]+@sha256:[0-9a-f]{64}", image), (name, image)
        assert ":latest" not in image, name


def test_every_core_service_has_a_healthcheck():
    for name in PINNED_IMAGES:
        assert "healthcheck" in _compose_config()["services"][name], name


def test_no_secret_is_written_into_committed_files():
    committed = [ROOT / "compose.yaml"]
    committed += [p for p in (ROOT / "infra").rglob("*") if p.is_file()]
    for path in committed:
        text = path.read_text()
        # Secrets must arrive only through environment variables.
        assert not re.search(
            r"(?i)(password|secret|token)\s*[:=]\s*['\"]?[A-Za-z0-9+/=_-]{8,}", text
        ), path
    rendered = json.dumps(_compose_config("dagster", "datajunction"))  # every profiled service too
    for key, value in SENTINELS.items():
        # The sentinel proves each variable is really wired into the rendered config.
        assert value in rendered, key
    for path in committed:
        for value in SENTINELS.values():
            assert value not in path.read_text(), path


def test_env_example_lists_every_variable_compose_needs():
    keys = {
        line.split("=", 1)[0]
        for line in (ROOT / ".env.example").read_text().splitlines()
        if "=" in line and not line.startswith("#")
    }
    assert set(SENTINELS) <= keys
    assert not {k for k in keys if k.startswith("MINIO_")}


def test_garage_config_is_single_node_and_holds_no_secrets():
    toml = (ROOT / "infra/garage/garage.toml").read_text()
    assert re.search(r"^replication_factor\s*=\s*1\s*$", toml, re.M)
    assert re.search(r'^s3_region\s*=\s*"garage"\s*$', toml, re.M)
    assert "rpc_secret" not in toml
    assert "admin_token" not in toml


def test_trino_heap_is_capped_at_or_below_2g():
    # Never above -Xmx2G: the whole WSL VM is capped at 5 GB.
    jvm = (ROOT / "infra/trino/etc/jvm.config").read_text().splitlines()
    xmx = [line for line in jvm if line.startswith("-Xmx")]
    assert len(xmx) == 1
    m = re.fullmatch(r"-Xmx(\d+)([MG])", xmx[0])
    assert m, xmx[0]
    megabytes = int(m.group(1)) * (1024 if m.group(2) == "G" else 1)
    assert 512 <= megabytes <= 2048
    assert not any("MaxRAMPercentage" in line for line in jvm)


def test_trino_native_memory_settings_are_the_decided_pair():
    # Periodic native-heap trim every 10 s plus a glibc arena cap of
    # 4, together. Values hand-written from the memory budget.
    jvm = (ROOT / "infra/trino/etc/jvm.config").read_text().splitlines()
    trim = [line for line in jvm if "TrimNativeHeapInterval" in line]
    assert trim == ["-XX:TrimNativeHeapInterval=10000"]
    assert not any("NativeMemoryTracking" in line for line in jvm)
    env = _compose_config()["services"]["trino"]["environment"]
    assert env.get("MALLOC_ARENA_MAX") == "4"


def test_trino_iceberg_catalog_is_jdbc_on_postgres_and_s3_is_path_style():
    props = {}
    for line in (ROOT / "infra/trino/etc/catalog/iceberg.properties").read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            props[k.strip()] = v.strip()
    assert props["connector.name"] == "iceberg"
    assert props["iceberg.catalog.type"] == "jdbc"
    assert props["iceberg.jdbc-catalog.driver-class"] == "org.postgresql.Driver"
    assert props["iceberg.jdbc-catalog.default-warehouse-dir"] == "s3://warehouse/"
    assert props["fs.s3.enabled"] == "true"
    assert props["s3.path-style-access"] == "true"
    assert props["iceberg.jdbc-catalog.connection-password"] == "${ENV:POSTGRES_PASSWORD}"
    assert props["s3.aws-secret-key"] == "${ENV:GARAGE_DEFAULT_SECRET_KEY}"


def test_postgres_init_creates_the_iceberg_catalog_tables_and_the_datajunction_database():
    sql = "\n".join(p.read_text() for p in sorted((ROOT / "infra/postgres/init").glob("*.sql")))
    # Column names hand-read from Iceberg 1.11.0 JdbcUtil.java (V0 + V1 catalog, namespace table).
    for column in (
        "catalog_name",
        "table_namespace",
        "table_name",
        "metadata_location",
        "previous_metadata_location",
        "iceberg_type",
        "namespace",
        "property_key",
        "property_value",
    ):
        assert column in sql, column
    assert re.search(r"CREATE TABLE IF NOT EXISTS iceberg_tables", sql)
    assert re.search(r"CREATE TABLE IF NOT EXISTS iceberg_namespace_properties", sql)
    assert re.search(r"CREATE DATABASE datajunction", sql)


# --- Dagster on the shared Postgres, behind a Compose profile ---------


def test_postgres_is_published_on_localhost_55432_only():
    # PostgreSQL 16 on Windows holds 5432 and WSL shares localhost, so 127.0.0.1:55432.
    ports = _compose_config()["services"]["postgres"]["ports"]
    assert [(p["host_ip"], int(p["published"]), p["target"]) for p in ports] == [
        ("127.0.0.1", 55432, 5432)
    ]


def test_postgres_init_creates_the_dagster_database():
    sql = "\n".join(p.read_text() for p in sorted((ROOT / "infra/postgres/init").glob("*.sql")))
    assert re.search(r"CREATE DATABASE dagster\b", sql)


def test_dagster_service_is_profiled_pinned_limited_and_localhost_only():
    assert "dagster" not in _compose_config()["services"]  # not started without the profile
    svc = _compose_config("dagster")["services"]["dagster"]
    assert svc["profiles"] == ["dagster"]
    # Budget: about 2.2 GB of the 5 GB VM is free with the core stack at -Xmx1G.
    # Exactly the value set from a measurement (peak 856 MiB). Changing
    # it means a new measurement and an edit of the memory notes, not just of this number.
    assert int(svc["mem_limit"]) == 1280 * 1024 * 1024
    assert all(p["host_ip"] == "127.0.0.1" for p in svc["ports"])
    assert set(svc["depends_on"]) >= {"postgres", "trino"}
    assert all(c["condition"] == "service_healthy" for c in svc["depends_on"].values())
    assert ":latest" not in svc["image"]
    dockerfile = ROOT / svc["build"]["dockerfile"]
    froms = [ln for ln in dockerfile.read_text().splitlines() if ln.startswith("FROM ")]
    assert froms
    for line in froms:
        assert re.search(r"@sha256:[0-9a-f]{64}", line), line  # tag AND digest
        assert ":latest" not in line


def test_datajunction_service_is_profiled_pinned_limited_and_localhost_only():
    assert "datajunction" not in _compose_config()["services"]  # not started without the profile
    svc = _compose_config("datajunction")["services"]["datajunction"]
    assert svc["profiles"] == ["datajunction"]
    # Exactly the measured value (peak 347 MiB).
    assert int(svc["mem_limit"]) == 768 * 1024 * 1024
    assert all(p["host_ip"] == "127.0.0.1" for p in svc["ports"])
    assert svc["depends_on"]["postgres"]["condition"] == "service_healthy"
    assert svc["environment"]["SECRET"] == "sentinel_dj_0a1b"  # from the environment only
    assert svc["environment"]["WRITER_DB__URI"].endswith("@postgres:5432/datajunction")
    dockerfile = ROOT / svc["build"]["dockerfile"]
    text = dockerfile.read_text()
    froms = [ln for ln in text.splitlines() if ln.startswith("FROM ")]
    assert froms
    for line in froms:
        assert re.search(r"@sha256:[0-9a-f]{64}", line), line  # tag AND digest
    assert "--require-hashes" in text
    assert "\nUSER dj" in text


def _dagster_instance(path: str) -> dict:
    import yaml

    return yaml.safe_load((ROOT / path).read_text())["storage"]["postgres"]["postgres_db"]


def test_dagster_host_instance_uses_postgres_on_the_published_port_without_a_literal_secret():
    cfg = _dagster_instance("orchestration/dagster_home/dagster.yaml")
    assert (cfg["hostname"], cfg["port"], cfg["db_name"]) == ("127.0.0.1", 55432, "dagster")
    assert cfg["username"] == {"env": "POSTGRES_USER"}
    assert cfg["password"] == {"env": "POSTGRES_PASSWORD"}


def test_dagster_container_instance_uses_the_postgres_service_inside_compose():
    cfg = _dagster_instance("infra/dagster/dagster.yaml")
    assert (cfg["hostname"], cfg["port"], cfg["db_name"]) == ("postgres", 5432, "dagster")
    assert cfg["username"] == {"env": "POSTGRES_USER"}
    assert cfg["password"] == {"env": "POSTGRES_PASSWORD"}
