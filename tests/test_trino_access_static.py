"""Static checks on the access rules Trino loads. The live checks are in
tests/integration/test_analyst_read_only.py (make smoke)."""

import json
import re
from pathlib import Path

ETC = Path(__file__).resolve().parent.parent / "infra/trino/etc"


def first(section: str, user: str, **item: str) -> dict:
    """The first rule that matches, as Trino picks it (whole-name regex, a missing field is any)."""
    rules = json.loads((ETC / "rules.json").read_text())[section]
    wanted = {"user": user, **item}
    return next(r for r in rules if all(re.fullmatch(r.get(k, ".*"), v) for k, v in wanted.items()))


def test_trino_loads_the_rules():
    lines = (ETC / "access-control.properties").read_text().splitlines()
    settings = [x for x in lines if x and not x.startswith("#")]
    assert settings == ["access-control.name=file", "security.config-file=/etc/trino/rules.json"]


def test_analyst_is_read_only_on_the_frozen_schema_and_sees_nothing_else():
    assert first("catalogs", "analyst", catalog="iceberg")["allow"] == "read-only"
    for catalog in ("landing", "tpch", "system"):
        assert first("catalogs", "analyst", catalog=catalog)["allow"] == "none"
    for schema, allowed in {
        "analyst_frozen": ["SELECT"],
        "analyst_frozen_test_12": ["SELECT"],
        "analyst_frozen_old": [],
        "analytics": [],
        "raw": [],
    }.items():
        rule = first("tables", "analyst", catalog="iceberg", schema=schema, table="t")
        assert rule["privileges"] == allowed, schema
        assert rule["filter"] == "true", "without a row filter, table procedures are allowed"
        assert first("schemas", "analyst", catalog="iceberg", schema=schema)["owner"] is False


def test_analyst_gets_no_right_in_any_other_section():
    assert first("procedures", "analyst", catalog="iceberg", schema="system")["privileges"] == []
    assert first("functions", "analyst", catalog="iceberg", schema="system")["privileges"] == []
    assert first("queries", "analyst")["allow"] == ["execute"]
    assert first("system_information", "analyst")["allow"] == []
    rules = json.loads((ETC / "rules.json").read_text())
    assert rules["authorization"][0] == {
        "original_user": "analyst",
        "new_user": ".*",
        "new_role": ".*",
        "allow": False,
    }
    assert "impersonation" not in rules  # nobody may act as another user


def test_the_rules_for_everyone_else_never_match_analyst():
    # Trino lists a schema to a user if any rule with a right matches, not only the first one.
    for section, rules in json.loads((ETC / "rules.json").read_text()).items():
        key = "original_user" if section == "authorization" else "user"
        for rule in rules:
            if rule[key] != "analyst":
                assert rule[key] == "(?!analyst$).*", section
                assert not re.fullmatch(rule[key], "analyst")
                assert re.fullmatch(rule[key], "analyst2") and re.fullmatch(rule[key], "dbt")


def test_other_users_are_not_restricted():
    everything = {"SELECT", "INSERT", "DELETE", "UPDATE", "OWNERSHIP", "GRANT_SELECT"}
    for user in ("ingestion", "dbt", "dashboard", "semantic", "trino", "analyst2"):
        assert first("catalogs", user, catalog="iceberg")["allow"] == "all"
        rule = first("tables", user, catalog="iceberg", schema="raw", table="t")
        assert set(rule["privileges"]) == everything and "filter" not in rule
        assert first("schemas", user, catalog="iceberg", schema="raw")["owner"] is True
        procedure = first("procedures", user, catalog="iceberg", schema="system")
        assert "EXECUTE" in procedure["privileges"]
        assert (
            "EXECUTE" in first("functions", user, catalog="iceberg", schema="system")["privileges"]
        )
        assert set(first("queries", user)["allow"]) == {"execute", "view", "kill"}
        assert first("system_information", user)["allow"] == ["read"]
