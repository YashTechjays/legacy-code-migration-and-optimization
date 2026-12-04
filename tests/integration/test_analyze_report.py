"""Needs `make up`. Loads demo-targets into Neo4j and checks analyze_report end to end."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from lma.config import get_settings
from lma.graph.build import build_project
from lma.graph.store import GraphStore
from lma.ingest.manifest import load_manifest
from lma.mcp_server.tools import GraphTools

pytestmark = pytest.mark.integration
MANIFEST = Path(__file__).parents[2] / "demo-targets" / "manifest.yaml"
PROJECT = "demo-opt-it"


@pytest.fixture
async def tools() -> AsyncIterator[GraphTools]:
    store = GraphStore.from_settings(get_settings())
    g, _ = build_project(load_manifest(MANIFEST))
    await store.replace_project(PROJECT, g)
    try:
        yield GraphTools(store, PROJECT)
    finally:
        await store.delete_project(PROJECT)
        await store.close()


async def test_analyze_monthly_revenue(tools: GraphTools) -> None:
    out = await tools.analyze_report("monthly revenue report")
    res = out["results"]
    assert res["report"]["name"] == "monthly_revenue"
    hops = {
        (c["from"].split(":")[0], c["rel"], c["to"].split(":")[0]) for c in res["dependency_chain"]
    }
    assert {
        ("Report", "DEPENDS_ON", "Function"),
        ("Function", "CALLS", "StoredProc"),
        ("StoredProc", "DEPENDS_ON", "DbView"),
        ("DbView", "DEPENDS_ON", "DbTable"),
    } <= hops
    assert all(c["cite"] for c in res["dependency_chain"])
    assert res["impact"]["rank"] == 1 and res["impact"]["of_reports"] == 2
    assert res["query_stats"][0]["cite"] == "[reports/seed_query_stats.json:L6-L6]"
    steps = [s["step"] for s in res["suggestions"]]
    assert steps[:5] == ["rewrite", "index", "materialized_view", "cache", "pre_generate"]
    index = res["suggestions"][1]["actions"]
    assert any(a["proposed_ddl"].startswith("CREATE INDEX ix_invoices_order_id") for a in index)
    writers = {w["function"] for t in res["tables"].values() for w in t["writers"]}
    assert writers == {"Function:shop-web:place_order", "Function:billing-api:create_invoice"}
    # every cite inside the result is also in the evidence list (citation check can verify)
    cites = {e["cite"] for e in out["evidence"]}
    assert {c for s in res["suggestions"] for c in s["evidence"]} <= cites
    assert out["notes"][0].startswith("Recommendations only")


async def test_unknown_report_lists_known_ones(tools: GraphTools) -> None:
    out = await tools.analyze_report("payroll")
    assert out["results"] is None
    assert "monthly_revenue" in out["notes"][0]


async def test_db_usage_includes_sql_objects(tools: GraphTools) -> None:
    res = (await tools.find_db_usage("orders"))["results"]
    objs = {o["object"] for o in res["sql_objects_reading_it"]}
    assert objs == {
        "DbView:default:v_monthly_revenue",
        "StoredProc:default:sp_monthly_revenue_report",
    }
    assert res["reader_repos"] == ["billing-api", "reports"]  # code readers unchanged
