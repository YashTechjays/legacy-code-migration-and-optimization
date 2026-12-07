"""B2 (.NET -> FastAPI) Mode B parts that need no Docker: C# signature and DTO parsing,
the spec from the graph (recorded sidecar output), cases, rule pack, gating, compare."""

from __future__ import annotations

import json
import shutil
import time
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from lma.envresolver.resolve import core_entry
from lma.graph.build import build_project
from lma.ingest.manifest import load_manifest
from lma.ir import IRGraph
from lma.modeb.compare import body_equal, compare_case
from lma.modeb.run import ModeBConfig, visible_spec
from lma.modeb.sources import source_for
from lma.modeb.sources.dotnet import WINDOWS, DotnetSource
from lma.modeb.sources.dotnet_runtime import scrub_config, web_project
from lma.modeb.sources.dotnet_spec import (
    binding_source,
    build_dotnet_spec,
    connection_names,
    database_name,
    dotnet_endpoints,
    make_dotnet_cases,
    method_params,
    reach,
)
from lma.modeb.sources.php import PhpSource
from lma.paths.b2_dotnet_python import load_rule_pack

FIX = Path(__file__).parents[1] / "fixtures" / "dotnet"
CORE = FIX / "core-api"
SIDECAR = json.loads((FIX / "core-api.sidecar.json").read_text())
LEGACY = json.loads((FIX / "legacy-orders.sidecar.json").read_text())
REPO = "orders-api"
SEEDED = {"id", "name", "email", "created_at", "sku", "unit_price", "tax_rate", "customer_id",
          "status", "total", "note", "order_id", "product_id", "quantity"}  # fmt: skip
TODAY = date(2026, 12, 7)


@pytest.fixture(scope="module")
def core() -> tuple[Any, IRGraph]:
    m = load_manifest(CORE / "manifest.yaml")
    g, _ = build_project(m, dotnet_runner=lambda _root: SIDECAR)
    return m, g


def _spec(core: tuple[Any, IRGraph], name: str) -> Any:
    m, g = core
    pack = load_rule_pack()
    for verb, route, action in dotnet_endpoints(g, REPO):
        if f"{verb} {route}" == name:
            s = build_dotnet_spec(m.project, REPO, CORE / REPO, g, verb, route, action, pack,
                                  "shop")  # fmt: skip
            s.cases = make_dotnet_cases(s, pack, SEEDED, TODAY)
            return s
    raise AssertionError(name)


def test_endpoints_from_the_graph(core: tuple[Any, IRGraph]) -> None:
    _, g = core
    names = {f"{v} {r}" for v, r, _ in dotnet_endpoints(g, REPO)}
    assert names == {"GET /api/customers/{id}/stats", "POST /api/orders", "GET /api/orders/{id}",
                     "GET /api/Quote", "GET /api/reports/sales"}  # fmt: skip


def test_method_params_and_binding_sources() -> None:
    text = (CORE / REPO / "Controllers/QuoteController.cs").read_text()
    ps = method_params(text, "Get", 15)
    assert ps is not None
    assert [(p.name, p.type, p.source, p.default) for p in ps] == [
        ("price", "decimal", "query", None),
        ("qty", "int", "query", "1"),
        ("taxRate", "decimal", "query", "0.2m"),
        ("discountPct", "decimal", "query", "0m"),
    ]
    text = (CORE / REPO / "Controllers/CustomersController.cs").read_text()
    ps = method_params(text, "Stats", 14) or []
    route = "/api/customers/{id}/stats"
    assert [binding_source(p, route) for p in ps] == ["route", "query"]
    text = (CORE / REPO / "Controllers/OrdersController.cs").read_text()
    (body,) = method_params(text, "Create", 35) or []
    assert (body.type, body.source) == ("CreateOrderRequest", "body")


def test_reach_follows_interfaces_to_implementations(core: tuple[Any, IRGraph]) -> None:
    _, g = core
    got = reach(
        g,
        f"Function:{REPO}:OrdersApi.Controllers.QuoteController::Get(decimal,int,decimal,decimal)",
    )
    assert (
        f"Function:{REPO}:OrdersApi.Services.Pricing::Quote(decimal,int,decimal,decimal)" in got
    )  # DI: IPricing -> Pricing


def test_spec_quote(core: tuple[Any, IRGraph]) -> None:
    s = _spec(core, "GET /api/Quote")
    assert s.name == "GET /api/Quote" and s.slug == "orders-api-get-api-quote"
    assert s.inputs == {"QUERY": ["price", "qty", "taxRate", "discountPct"]}
    assert s.files == ["Controllers/QuoteController.cs", "Services/Pricing.cs"]
    assert s.reads == [] and s.writes == [] and not s.unsupported
    assert "qty <= 0" in s.input_bounds and "discountPct > 100" in s.input_bounds
    rules = {r["id"] for r in s.rules}
    assert {"decimal", "math-round", "api-controller-validation", "route-case"} <= rules
    by_why = {c.why: c for c in s.cases}
    mid = by_why["price='2.675': midpoint: decimal ToEven gives 2.68, a float gives 2.67"]
    assert mid.query["price"] == "2.675" and mid.path == "/api/Quote"
    assert any(c.path == "/api/quote" for c in s.cases)  # routing ignores case in .NET
    assert any(c.query.get("discountPct") == "100.01" for c in s.cases)  # just above a bound
    assert sum(c.hidden for c in s.cases) == len(s.cases) // 3


def test_spec_create_order_body_cases(core: tuple[Any, IRGraph]) -> None:
    s = _spec(core, "POST /api/orders")
    assert s.reads == ["customers", "products"] and s.writes == ["orders"]
    props = {p["json"]: p for p in (s.body_model or {})["properties"]}
    assert props["customerId"]["validation"] == {"Required": []}
    line = {p["json"]: p for p in props["lines"]["model"]["properties"]}
    assert line["quantity"]["validation"] == {"Range": ["1", "1000"]}
    first = json.loads(s.cases[0].json_body or "")
    assert first == {"customerId": 1, "lines": [{"sku": "sku-1", "quantity": 1}], "note": "note-1"}
    whys = [c.why for c in s.cases]
    for w in (
        "body: lines.0.quantity above Range",
        "body: malformed JSON",
        "body: PascalCase property names",
        "body: customerId number as a string",
    ):
        assert w in whys
    assert next(c for c in s.cases if c.why == "body: malformed JSON").json_body == "{"


def test_spec_reports_dates_and_cultures(core: tuple[Any, IRGraph]) -> None:
    s = _spec(core, "GET /api/reports/sales")
    assert s.cases[0].query == {"from": "2026-11-07", "to": "2026-12-08", "culture": "en-US"}
    assert {c.query.get("culture") for c in s.cases} >= {"de-DE", "fr-FR", "xx-XX"}
    assert {"linq-groupby", "culture", "datetime"} <= {r["id"] for r in s.rules}


def test_visible_spec_drops_php_session_contract(core: tuple[Any, IRGraph]) -> None:
    s = _spec(core, "GET /api/orders/{id}")
    rec = {"results": [{"id": c.id, "hidden": c.hidden} for c in s.cases], "seed": [],
           "tables": []}  # fmt: skip
    vis = visible_spec(s, rec)
    assert all(not c["hidden"] for c in vis["cases"]) and "contract" not in vis
    assert vis["rules"] and vis["params"][0]["source"] == "route"


def test_connection_names_and_database_never_secrets() -> None:
    root = CORE / REPO
    assert connection_names(root) == ["Shop"]
    assert database_name(root, "Shop") == "shop"


def test_rule_pack_guards() -> None:
    pack = load_rule_pack()
    naive = "x = round(float(q['price']), 2)\n"
    hits = pack.guards(["decimal", "math-round"], naive)
    assert len(hits) == 2 and "float()" in hits[0]
    assert pack.guards(["decimal", "math-round"], "x = math_round(Decimal(p), 2)\n") == []
    assert pack.guards(["json-web-defaults"], naive) == []  # only rules that applied


def test_netfx_endpoints_are_specs_but_gated(tmp_path: Path) -> None:
    m = load_manifest(FIX / "manifest.yaml", tmp_path)
    g, _ = build_project(m, dotnet_runner=lambda _root: LEGACY)
    repo = next(r for r in m.repos if r.name == "legacy-orders")
    prep = DotnetSource().prepare(m, repo, m.repo_root(repo), g, ModeBConfig(),
                                  lambda _e, _d: None)  # fmt: skip
    assert prep.specs and prep.runtime is None
    assert all(s.unsupported[0] == WINDOWS for s in prep.specs)
    assert prep.runtime_info["gate"] == WINDOWS


def test_sql_server_provider_is_gated(tmp_path: Path, core: tuple[Any, IRGraph]) -> None:
    root = tmp_path / "t"
    shutil.copytree(CORE, root)
    prog = root / REPO / "Program.cs"
    mysql = "o.UseMySql(cs, new MariaDbServerVersion(new Version(11, 4)))"
    prog.write_text(prog.read_text().replace(mysql, "o.UseSqlServer(cs)"))
    m = load_manifest(root / "manifest.yaml", tmp_path)
    _, g = core
    prep = DotnetSource().prepare(m, m.repos[0], m.repo_root(m.repos[0]), g, ModeBConfig(),
                                  lambda _e, _d: None)  # fmt: skip
    assert prep.runtime is None
    assert "sqlserver" in prep.runtime_info["gate"] and "MariaDB only" in prep.runtime_info["gate"]


def test_source_for_and_core_catalogue() -> None:
    assert isinstance(source_for("php"), PhpSource)
    assert isinstance(source_for("dotnet"), DotnetSource)
    with pytest.raises(ValueError):
        source_for("cobol")
    v, e = core_entry(["net8.0"]) or ("", {})
    assert v == "8.0" and "aspnet:8.0@sha256:" in e["runtime"]
    assert core_entry(["net472"]) is None and core_entry(["net5.0"]) is None


def test_web_project_and_scrub(tmp_path: Path) -> None:
    assert web_project(CORE / REPO, "Controllers/QuoteController.cs") == (
        CORE / REPO / "OrdersApi.csproj"
    )
    (tmp_path / "appsettings.json").write_text(json.dumps({
        "ConnectionStrings": {"Shop": "Server=x;Password=hunter2"},
        "Payment": {"ApiKey": "k-123", "Url": "https://pay.example"}, "Culture": "en-US",
    }))  # fmt: skip
    (tmp_path / "web.config").write_text("<configuration/>")
    keys = scrub_config(tmp_path)
    data = json.loads((tmp_path / "appsettings.json").read_text())
    assert keys == ["ConnectionStrings:Shop", "Payment:ApiKey"]
    assert data["ConnectionStrings"]["Shop"] == "lma-stand-in" and data["Culture"] == "en-US"
    assert "hunter2" not in (tmp_path / "appsettings.json").read_text()
    assert not (tmp_path / "web.config").exists()


# ------------------------------------------------------------------ compare (strict mode)
def test_strict_numbers_as_written() -> None:
    kind = "application/json"
    assert body_equal('{"a":2.50}', '{"a":2.5}', kind)[0]  # default mode: values
    assert not body_equal('{"a":2.50}', '{"a":2.5}', kind, strict=True)[0]
    assert not body_equal('{"a":10}', '{"a":10.0}', kind, strict=True)[0]
    assert body_equal('{"b":[1, 0.00]}', '{"b":[1,0.00]}', kind, strict=True)[0]


def test_strict_masks_only_near_now_timestamps_and_keeps_shape() -> None:
    now = time.time()
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now))
    later = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now + 30))
    kind = "application/json"
    a = json.dumps({"t": f"{stamp}.1234567Z", "s": "2026-01-05T10:01:00"})
    b = json.dumps({"t": f"{later}.123456Z", "s": "2026-01-05T10:01:00"})
    assert body_equal(a, b, kind, True, now, now + 30)[0]
    assert not body_equal(a, b.replace("Z", ""), kind, True, now, now + 30)[0]  # shape
    assert not body_equal(a, b.replace("2026-01-05T10", "2026-01-05 10"), kind, True, now,
                          now + 30)[0]  # fmt: skip
    assert not body_equal(a, b.replace("T10:01:00", "T11:01:00"), kind, True, now, now + 30)[0]


def test_trace_ids_masked_and_problem_json_parsed() -> None:
    t1 = "00-" + "a" * 32 + "-" + "b" * 16 + "-00"
    t2 = "00-" + "c" * 32 + "-" + "d" * 16 + "-00"
    rec = {"status": 404, "content_type": "application/problem+json", "location": None,
           "body": json.dumps({"status": 404, "traceId": t1}), "db_diff": {}}  # fmt: skip
    got = rec | {"body": json.dumps({"traceId": t2, "status": 404})}
    assert compare_case(rec, got, strict=True) == []
    assert compare_case(rec, got | {"body": json.dumps({"traceId": t2, "status": "404"})}, True)
