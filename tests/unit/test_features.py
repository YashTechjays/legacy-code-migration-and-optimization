"""Feature mapper: deterministic clusters (checked against demo-targets/EXPECTED.md), model
naming with cited rules only, graph rows, and the get_summary / list_features tools."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from lma.gateway.oneshot import Completion
from lma.mcp_server.summary_tools import SummaryTools
from lma.summarise.cache import Entry, MemorySummaryStore
from lma.summarise.expect import check, load_spec
from lma.summarise.feature_store import feature_rows
from lma.summarise.features import map_features, slugify
from lma.summarise.graphview import ProjectGraph
from lma.summarise.naming import FeatureNamer
from tests.unit.test_summarise import demo_graph

SPEC = Path(__file__).resolve().parents[1] / "fixtures" / "features" / "demo_expected.yaml"
CITE = re.compile(r"\[[A-Za-z0-9._-]+/[^\]\s:]+:L\d+-L\d+\]")


@pytest.fixture(scope="module")
def graph() -> ProjectGraph:
    return demo_graph()


def test_demo_clusters_match_expected(graph: ProjectGraph) -> None:
    fm = map_features(graph)
    assert (fm.entry_count, fm.group_count, len(fm.clusters)) == (7, 4, 4)
    results = check(graph, fm, load_spec(SPEC))
    failed = [c for c in results if not c.ok]
    assert not failed, failed
    assert len(results) >= 25
    assert fm.unreached == ["Function:shop-web:notify_by_email", "Function:shop-web:notify_by_sms"]
    ids = sorted(c.id for c in fm.clusters)
    assert ids == [
        "Feature:billing-api:api-invoice",
        "Feature:reports:cron-daily-revenue",
        "Feature:reports:monthly-revenue",
        "Feature:shop-web:checkout",
    ]
    checkout = next(c for c in fm.clusters if c.id == "Feature:shop-web:checkout")
    assert checkout.shares_tables_with == {
        "Feature:billing-api:api-invoice": ["orders"],
        "Feature:reports:cron-daily-revenue": ["orders"],
        "Feature:reports:monthly-revenue": ["orders"],
    }


def _g(nodes: list[dict[str, Any]], edges: list[tuple[str, str, str]]) -> ProjectGraph:
    rows = [{"type": t, "src": s, "dst": d, "ev_repo": "r", "ev_path": "x.php",
             "ev_line_start": 1, "ev_line_end": 1} for s, t, d in edges]  # fmt: skip
    return ProjectGraph.from_export("p", nodes, rows)


def _fn(name: str, **kw: Any) -> dict[str, Any]:
    return {"id": f"Function:r:{name}", "kind": "Function", "name": name, "repo": "r",
            "path": f"{name}.php", "line_start": 1, "line_end": 5, **kw}  # fmt: skip


def _ep(name: str) -> dict[str, Any]:
    return {"id": f"Endpoint:r:ANY /{name}.php", "kind": "Endpoint", "name": f"ANY /{name}.php",
            "repo": "r", "path": f"{name}.php", "line_start": 1, "line_end": 5}  # fmt: skip


def test_shared_code_and_merge_rules() -> None:
    pages = ["a", "b", "c", "d"]
    nodes = [_fn(f"{p}#main", is_file_main=True) for p in pages] + [_ep(p) for p in pages]
    nodes += [_fn("db_query"), _fn("cart_add"), _fn("cart_total")]
    nodes.append({"id": "DbTable:default:cart", "kind": "DbTable", "name": "cart"})
    edges = [(f"Function:r:{p}#main", "EXPOSES", f"Endpoint:r:ANY /{p}.php") for p in pages]
    edges += [(f"Function:r:{p}#main", "CALLS", "Function:r:db_query") for p in pages]
    for p in ("a", "b"):  # a and b share their cart code: one feature
        edges += [(f"Function:r:{p}#main", "CALLS", "Function:r:cart_add"),
                  (f"Function:r:{p}#main", "CALLS", "Function:r:cart_total")]  # fmt: skip
    edges.append(("Function:r:cart_add", "WRITES", "DbTable:default:cart"))
    fm = map_features(_g(nodes, edges))
    by_id = {c.id: c for c in fm.clusters}
    assert set(by_id) == {"Feature:r:a", "Feature:r:c", "Feature:r:d", "Feature:r:shared-code"}
    a = by_id["Feature:r:a"]
    assert [e.name for e in a.entries] == ["ANY /a.php", "ANY /b.php"]
    assert "Function:r:db_query" not in a.members  # reached by 4 groups: shared
    assert by_id["Feature:r:shared-code"].members == {"Function:r:db_query"}
    assert any("Jaccard" in r for r in a.rule)
    assert a.writes == {"cart": "[r/x.php:L1-L1]"}


def test_handlers_in_one_class_are_one_feature() -> None:
    nodes = [_fn("Ctl::List"), _fn("Ctl::Edit"), _ep("list"), _ep("edit"),
             {"id": "Class:r:Ctl", "kind": "Class", "name": "Ctl", "repo": "r"}]  # fmt: skip
    edges = [("Function:r:Ctl::List", "EXPOSES", "Endpoint:r:ANY /list.php"),
             ("Function:r:Ctl::Edit", "EXPOSES", "Endpoint:r:ANY /edit.php"),
             ("Class:r:Ctl", "CONTAINS", "Function:r:Ctl::List"),
             ("Class:r:Ctl", "CONTAINS", "Function:r:Ctl::Edit")]  # fmt: skip
    fm = map_features(_g(nodes, edges))
    assert len(fm.clusters) == 1 and "handlers in the same class" in fm.clusters[0].rule


def test_slugify() -> None:
    assert slugify("ANY /checkout.php") == "checkout"
    assert slugify("CRON cron/daily_revenue.php") == "cron-daily-revenue"
    assert slugify("DELETE /api/Brands/{id}") == "api-brands"


class FakeNamer:
    model = "fake"

    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def complete(self, system: str, prompt: str) -> Completion:
        self.prompts.append(prompt)
        shown = CITE.findall(prompt)
        rules = [
            {"text": "a rule from the code", "cite": shown[-1]},
            {"text": "cites lines never shown", "cite": "[shop-web/checkout.php:L900-L900]"},
            {"text": "a rule with no citation"},
        ]
        if "checkout" in prompt:
            rules.append({"text": "the customer is notified by email", "cite": shown[-1]})
        body = {"name": "Some Feature", "description": "Does business.", "rules": rules,
                "unknowns": ["which notify_by_* handler runs"]}  # fmt: skip
        return Completion(text=json.dumps(body), model="fake", cost_usd=0.002)


async def test_naming_keeps_only_cited_rules_and_caches(graph: ProjectGraph) -> None:
    fm = map_features(graph)
    store, model = MemorySummaryStore(), FakeNamer()
    namer = FeatureNamer(graph, store, model, model_name="fake")
    named = await namer.name_all(fm)
    assert namer.stats.calls == 4 and namer.stats.hits == 0
    for n in named:
        assert n.name == "Some Feature" and n.status == "ok"
        assert all(r["text"] != "a rule with no citation" for r in n.rules)
        assert {d["why"] for d in n.dropped} == {"outside spans", "no citation"}
    checkout = next(n for n in named if n.cluster.id == "Feature:shop-web:checkout")
    assert (
        "UNRESOLVED dynamic call `$handler`"
        in model.prompts[[n.cluster.id for n in named].index(checkout.cluster.id)]
    )
    assert "ck_live_9fQ2mX7pL4vT8rW1zY6nB3hJ" not in "\n".join(model.prompts)
    # the expectation checker catches the guessed notification channel
    results = {c.name: c.ok for c in check(graph, fm, load_spec(SPEC), named)}
    assert (
        results[
            "Feature:shop-web:checkout rules do not guess "
            "(\\bnotify_by_(email|sms)\\b|\\b(by|via) (e-?mail|sms)\\b)"
        ]
        is False
    )
    again = FeatureNamer(graph, store, FakeNamer(), model_name="fake")
    named2 = await again.name_all(fm)
    assert again.stats.hits == 4 and again.stats.calls == 0 and again.stats.hit_rate == 1.0
    assert [n.status for n in named2] == ["hit"] * 4


async def test_naming_uses_member_summaries_and_caps(graph: ProjectGraph) -> None:
    fm = map_features(graph)
    store = MemorySummaryStore()
    await store.put(Entry(key="k1", project="demo", node_id="Function:billing-api:create_invoice",
                          level="function", model="m", prompt_version="v", content_hash=None,
                          data={"summary": "Creates the invoice.", "cite":
                                "[billing-api/api/invoice.php:L4-L12]", "claims": []}))  # fmt: skip
    await store.set_current("demo", "Function:billing-api:create_invoice", "k1", "function")
    model = FakeNamer()
    namer = FeatureNamer(graph, store, model, model_name="fake")
    named = await namer.name_all(fm, max_features=1)
    assert namer.stats.calls == 1 and [n.status for n in named].count("not_named") == 3
    assert namer.stats.used_summaries == 1 and "Creates the invoice." in model.prompts[0]
    none = FeatureNamer(graph, MemorySummaryStore(), None, model_name="fake")
    det = await none.name_all(fm)
    assert {n.status for n in det} == {"deterministic"} and none.stats.calls == 0
    assert det[0].description.endswith("(deterministic, not named by a model).")


async def test_feature_rows(graph: ProjectGraph) -> None:
    fm = map_features(graph)
    named = await FeatureNamer(graph, MemorySummaryStore(), FakeNamer(),
                               model_name="fake").name_all(fm)  # fmt: skip
    nodes, edges = feature_rows(graph, named)
    checkout = next(n for n in nodes if n["id"] == "Feature:shop-web:checkout")
    assert checkout["uid"] == "demo|Feature:shop-web:checkout" and checkout["kind"] == "Feature"
    assert checkout["tables_written"] == ["orders"] and checkout["tables_read"] == []
    assert checkout["calls_features"] == ["Feature:billing-api:api-invoice"]
    assert (checkout["path"], checkout["line_start"]) == ("checkout.php", 1)
    assert json.loads(checkout["rules_json"])
    roles = {e["src"]: e["props"]["role"] for e in edges if e["dst"] == checkout["uid"]}
    assert roles["demo|Endpoint:shop-web:ANY /checkout.php"] == "entry"
    assert roles["demo|Function:shop-web:checkout.php#main"] == "handler"
    assert roles["demo|Function:shop-web:place_order"] == "member"
    assert "demo|Function:shop-web:notify_by_email" not in roles


class FakeGraphStore:
    def __init__(self, rows: dict[str, list[dict[str, Any]]]) -> None:
        self.rows = rows

    async def query(self, cypher: str, **params: Any) -> list[dict[str, Any]]:
        for key, rows in self.rows.items():
            if key in cypher:
                return rows
        return []


async def test_get_summary_tool() -> None:
    store = MemorySummaryStore()
    data = {"summary": "Places orders.", "cite": "[shop-web/checkout.php:L10-L17]",
            "claims": [{"text": "writes orders", "cite": "[shop-web/checkout.php:L12-L12]"}],
            "children": [], "name": "place_order"}  # fmt: skip
    await store.put(Entry("k", "demo", "Function:shop-web:place_order", "function", "m", "v",
                          "hash-old", data))  # fmt: skip
    await store.set_current("demo", "Function:shop-web:place_order", "k", "function")
    gs = FakeGraphStore({"n.content_hash AS h": [{"h": "hash-new", "fh": "f"}]})

    async def resolve(ref: str) -> dict[str, Any] | None:
        return {"id": "Function:shop-web:place_order"} if ref == "place_order" else None

    tools = SummaryTools(gs, "demo", store, resolve)  # type: ignore[arg-type]
    out = await tools.get_summary("place_order")
    assert out["results"]["summary"] == "Places orders."
    assert [e["cite"] for e in out["evidence"]] == [
        "[shop-web/checkout.php:L10-L17]", "[shop-web/checkout.php:L12-L12]"]  # fmt: skip
    assert any("stale" in n for n in out["notes"])
    missing = await tools.get_summary("nope")
    assert missing["results"] is None and "lma summarise" in missing["notes"][0]
    bad = await tools.get_summary("x" * 500)
    assert bad["results"] is None and "at most" in bad["notes"][0]
    assert (await tools.get_summary(""))["notes"] == ["node_id is required"]


async def test_list_features_tool() -> None:
    feature = {"id": "Feature:shop-web:checkout", "name": "Checkout", "feature_kind": "feature",
               "repo": "shop-web", "path": "checkout.php", "line_start": 1, "line_end": 29,
               "entries": ["Endpoint:shop-web:ANY /checkout.php"], "tables_written": ["orders"],
               "rules_json": json.dumps([{"text": "new orders are pending",
                                          "cite": "[shop-web/checkout.php:L12-L12]"}])}  # fmt: skip
    gs = FakeGraphStore({
        "BELONGS_TO": [{"f": feature["id"], "m": "Function:shop-web:place_order",
                        "role": "member", "e": {"ev_repo": "shop-web", "ev_path": "checkout.php",
                                                "ev_line_start": 10, "ev_line_end": 17}}],
        "MATCH (f:Feature": [{"f": feature}],
    })  # fmt: skip

    async def resolve(ref: str) -> dict[str, Any] | None:
        return None

    tools = SummaryTools(gs, "demo", MemorySummaryStore(), resolve)  # type: ignore[arg-type]
    out = await tools.list_features(query="orders", include_members=True)
    item = out["results"][0]
    assert item["rules"][0]["text"] == "new orders are pending"
    assert item["member_nodes"][0]["cite"] == "[shop-web/checkout.php:L10-L17]"
    cites = {e["cite"] for e in out["evidence"]}
    assert cites == {"[shop-web/checkout.php:L1-L29]", "[shop-web/checkout.php:L12-L12]",
                     "[shop-web/checkout.php:L10-L17]"}  # fmt: skip
    assert (await tools.list_features(query="invoices"))["results"] == []
    assert "at most" in (await tools.list_features(repo="r\nx"))["notes"][0]


async def test_mcp_schema_rejects_bad_input() -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    from lma.mcp_server.server import build_server

    server = build_server("demo", ["get_summary", "list_features"])
    with pytest.raises(ToolError):
        await server.call_tool("get_summary", {"node_id": ""})
    with pytest.raises(ToolError):
        await server.call_tool("list_features", {"limit": 0})
