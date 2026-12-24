"""Register the metrics in DataJunction core 0.0.287 and ask it for SQL.

Endpoints and bodies come from the installed 0.0.287 source:
/basic/user/, /basic/login/, /engines/, /catalogs/,
/namespaces/{ns}/, /nodes/source/, /nodes/dimension/, /nodes/metric/, /nodes/{node}/link/
(join links only) and /sql/.

Each metric aggregates one column of its dbt metric model (dbt/models/marts/metrics) with SUM or
MAX. That equals the metric's value at its defined grain (docs/metrics.md). DataJunction does not
enforce the grain: a query above it is not a defined metric (docs/limitations.md).

Registration is an upsert: a node that exists already (409) is read back and, if its query or its
columns differ from the definition here, updated with PATCH /nodes/{name}/ (UpdateNode in
models/node.py); each update is printed. A join link that exists is updated in place by the API
(api/nodes.py, add_complex_dimension_link). A second run with nothing changed updates nothing.
The local user's password comes from DJ_PASSWORD in .env (make env).
Usage: uv run python -m semantic.datajunction   (needs `make up PROFILES="datajunction"`)
"""

import os
from pathlib import Path

import requests
import trino

DJ = os.environ.get("DJ_URL", "http://127.0.0.1:8000")
CATALOG, SCHEMA, NS = "iceberg", "analytics", "streaming"
ROOT = Path(__file__).resolve().parent.parent

# Dimension nodes: name -> (primary key, query over the source nodes).
DIMENSIONS = {
    "title": (
        ["title_key"],
        "SELECT title_key, title, content_type, language_group FROM streaming.src_dim_title",
    ),
    "season": (
        ["season_key"],
        "SELECT season_key, title_key, season_title, is_not_applicable"
        " FROM streaming.src_dim_season",
    ),
    "week": (
        ["week_end"],
        # The half-year of the week's Sunday (a week across 30 June has days in two half-years).
        "SELECT date_day AS week_end, half_year FROM streaming.src_dim_date"
        " WHERE date_day = week_end",
    ),
    "list": (
        ["category"],
        "SELECT DISTINCT category, content_type, language_group"
        " FROM streaming.src_fct_title_week_global",
    ),
    "report_period": (
        ["report_period"],
        "SELECT report_period, report_start, report_end FROM streaming.src_dim_report_period",
    ),
    "content_type": (
        ["content_type"],
        "SELECT DISTINCT content_type FROM streaming.src_dim_title WHERE content_type IS NOT NULL",
    ),
}

# Metric model -> (metric name, aggregation, {model column: dimension node}).
METRICS = {
    "mtr_title_week_views": (
        "runtime_normalized_views",
        "SUM(runtime_normalized_views)",
        {"title_key": "title", "season_key": "season", "week_end": "week", "category": "list"},
    ),
    "mtr_run_weeks_charted": (
        "weeks_charted",
        "SUM(weeks_charted)",
        {"title_key": "title", "season_key": "season", "category": "list"},
    ),
    "mtr_run_half_life": (
        "decay_half_life_weeks",
        "MAX(half_life_weeks)",
        {"title_key": "title", "season_key": "season", "category": "list"},
    ),
    "mtr_run_country_reach": (
        "country_reach",
        "SUM(country_reach)",
        {"title_key": "title", "season_key": "season"},
    ),
    "mtr_title_share_halfyear": (
        "title_catalog_share",
        "SUM(title_share)",
        {"title_key": "title", "report_period": "report_period"},
    ),
    "mtr_content_type_share_halfyear": (
        "content_type_catalog_share",
        "SUM(content_type_share)",
        {"content_type": "content_type", "report_period": "report_period"},
    ),
    # Netflix's published weekly hours, for the dashboard's decay line.
    "mtr_title_week_hours": (
        "weekly_hours_viewed",
        "SUM(weekly_hours_viewed)",
        {"title_key": "title", "season_key": "season", "week_end": "week", "category": "list"},
    ),
}

SOURCE_TABLES = [
    "dim_title",
    "dim_season",
    "dim_date",
    "dim_report_period",
    "fct_title_week_global",
    *METRICS,
]


def _password() -> str:
    if "DJ_PASSWORD" in os.environ:
        return os.environ["DJ_PASSWORD"]
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith("DJ_PASSWORD="):
            return line.split("=", 1)[1]
    raise SystemExit(
        "DJ_PASSWORD missing from .env: echo DJ_PASSWORD=$(openssl rand -hex 16) >> .env"
    )


class Client:
    def __init__(self) -> None:
        self.s = requests.Session()

    def call(self, method: str, path: str, ok=(200, 201), **kw) -> requests.Response:
        r = self.s.request(method, DJ + path, timeout=120, **kw)
        if r.status_code not in ok:
            raise RuntimeError(f"{method} {path} -> {r.status_code}: {r.text[:2000]}")
        return r

    def login(self) -> None:
        pw = _password()
        form = {"email": "sip@localhost", "username": "sip", "password": pw}
        self.call("POST", "/basic/user/", ok=(201, 409), data=form)
        self.call("POST", "/basic/login/", data={"username": "sip", "password": pw})

    def sql(self, metric: str, dimensions: list[str], filters: list[str] = ()) -> str:
        r = self.call(
            "GET",
            "/sql/",
            params={
                "metrics": [f"{NS}.{metric}"],
                "dimensions": [f"{NS}.{d}" for d in dimensions],
                "filters": list(filters),
                "engine_name": "trino",
                "engine_version": "483",
                "ignore_errors": "false",
            },
        )
        out = r.json()
        # DataJunction does not keep the requested order of the dimensions in its output, so the
        # SQL is wrapped to select them by name (from its "columns" metadata) in the order asked,
        # then the metric.
        names = {c["semantic_entity"]: c["name"] for c in out["columns"]}
        metric_cols = [c["name"] for c in out["columns"] if c["semantic_type"] == "metric"]
        order = [names[f"{NS}.{d}"] for d in dimensions] + metric_cols
        return f"SELECT {', '.join(order)} FROM ({out['sql']}) AS dj"


def _columns(table: str) -> list[dict]:
    cur = trino.dbapi.connect(
        host="127.0.0.1", port=8080, user="semantic", catalog=CATALOG
    ).cursor()
    cur.execute(
        "SELECT column_name, data_type FROM information_schema.columns "
        f"WHERE table_schema = '{SCHEMA}' AND table_name = '{table}' ORDER BY ordinal_position"
    )
    cols = [{"name": n, "type": t} for n, t in cur.fetchall()]
    if not cols:
        raise SystemExit(f"{SCHEMA}.{table} not found: run make transform first")
    return cols


# DataJunction stores Trino's `integer` as `int` (seen in 0.0.287 GET /nodes/{name}/).
TYPE_ALIASES = {"integer": "int"}


def _cols(cols: list[dict]) -> set:
    return {
        (x["name"], TYPE_ALIASES.get(str(x["type"]).lower(), str(x["type"]).lower())) for x in cols
    }


def _upsert(c: Client, kind: str, body: dict, changes: list[str]) -> None:
    """Create a node; if it exists, make its query and columns match `body`."""
    r = c.call("POST", f"/nodes/{kind}/", ok=(200, 201, 409), json=body)
    if r.status_code != 409:
        changes.append(f"created {body['name']}")
        return
    current = c.call("GET", f"/nodes/{body['name']}/").json()
    patch = {}
    if "query" in body and current.get("query") != body["query"]:
        patch["query"] = body["query"]
    if kind == "source" and _cols(current["columns"]) != _cols(body["columns"]):
        patch["columns"] = body["columns"]
    if patch:
        c.call("PATCH", f"/nodes/{body['name']}/", json=patch)
        changes.append(f"updated {body['name']}: {sorted(patch)}")


def register(c: Client) -> list[str]:
    changes: list[str] = []
    trino_engine = {"name": "trino", "version": "483", "dialect": "trino"}
    c.call("POST", "/engines/", ok=(201, 409), json=trino_engine)
    c.call("POST", "/catalogs/", ok=(201, 409), json={"name": CATALOG, "engines": []})
    c.call("POST", f"/catalogs/{CATALOG}/engines/", ok=(201, 409), json=[trino_engine])
    c.call("POST", f"/namespaces/{NS}/", ok=(201, 409))
    for table in SOURCE_TABLES:
        _upsert(c, "source", {
            "name": f"{NS}.src_{table}", "catalog": CATALOG, "schema_": SCHEMA, "table": table,
            "columns": _columns(table), "description": f"{SCHEMA}.{table}", "mode": "published",
        }, changes)  # fmt: skip
    for name, (pk, query) in DIMENSIONS.items():
        _upsert(c, "dimension", {
            "name": f"{NS}.{name}", "primary_key": pk, "query": query, "mode": "published",
            "description": f"{name} dimension",
        }, changes)  # fmt: skip
    for model, (metric, agg, links) in METRICS.items():
        src = f"{NS}.src_{model}"
        for col, dim in links.items():
            pk = DIMENSIONS[dim][0][0]
            c.call("POST", f"/nodes/{src}/link/", ok=(200, 201, 409), json={
                "dimension_node": f"{NS}.{dim}", "join_type": "left",
                "join_cardinality": "many_to_one", "join_on": f"{src}.{col} = {NS}.{dim}.{pk}",
            })  # fmt: skip
        _upsert(c, "metric", {
            "name": f"{NS}.{metric}", "query": f"SELECT {agg} FROM {src}", "mode": "published",
            "description": f"{metric} (docs/metrics.md), defined at its grain; {model}.",
        }, changes)  # fmt: skip
    return changes


def main() -> None:
    c = Client()
    c.login()
    for change in register(c):
        print(change)
    print(f"registered {len(METRICS)} metrics and {len(DIMENSIONS)} dimensions in {NS}")


if __name__ == "__main__":
    main()
