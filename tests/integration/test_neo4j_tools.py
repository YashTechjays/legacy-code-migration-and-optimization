"""Needs `make up`. Loads the acme fixture into Neo4j and checks the tools end to end."""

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
MANIFEST = Path(__file__).parents[1] / "fixtures" / "acme" / "manifest.yaml"
PROJECT = "acme-it"


@pytest.fixture
async def tools() -> AsyncIterator[GraphTools]:
    store = GraphStore.from_settings(get_settings())
    g, _ = build_project(load_manifest(MANIFEST))
    counts = await store.replace_project(PROJECT, g)
    assert counts == {"nodes": len(g.nodes), "edges": len(g.edges)}
    try:
        yield GraphTools(store, PROJECT)
    finally:
        await store.delete_project(PROJECT)
        await store.close()


async def test_trace_checkout_crosses_into_billing(tools: GraphTools) -> None:
    out = await tools.trace_feature("shop-web/checkout.php")
    res = out["results"]
    assert res["repos_involved"] == ["billing-api", "shop-web"]
    assert res["tables"]["invoices"]["Function:billing-api:Invoices::create"] == "W"
    assert res["tables"]["orders"]["Function:shop-web:place_order"] == "W"
    coupled = {(c["repo"], c["table"]) for c in res["other_code_touching_same_tables"]}
    assert ("nightly-jobs", "invoices") in coupled
    assert all(e["cite"].startswith("[") for e in out["evidence"])


async def test_db_usage_writers_first(tools: GraphTools) -> None:
    res = (await tools.find_db_usage("invoices"))["results"]
    assert res["writer_repos"] == ["billing-api"]
    assert res["reader_repos"] == ["billing-api", "nightly-jobs"]


async def test_cross_repo_links(tools: GraphTools) -> None:
    res = (await tools.find_cross_repo_links())["results"]
    assert {(h["from_repo"], h["to_repo"]) for h in res["http_links"]} == {
        ("shop-web", "billing-api"),
        ("nightly-jobs", "billing-api"),
    }
    assert {s["table"] for s in res["shared_tables"]} == {"orders", "users", "invoices"}
    assert {u["target_kind"] for u in res["unresolved"]} == {"File", "Endpoint"}


async def test_project_isolation(tools: GraphTools) -> None:
    other = GraphTools(tools.store, "some-other-project")
    assert (await other.find_db_usage("invoices"))["results"]["usage"] == []


async def test_read_source_is_jailed(tools: GraphTools) -> None:
    assert (await tools.read_source("shop-web", "../../manifest.yaml"))["results"] is None
    ok = await tools.read_source("shop-web", "lib/cart.php", 13, 18)
    assert "customer_id == 42" in ok["results"]["source"]
