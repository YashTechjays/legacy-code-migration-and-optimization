"""Needs `make up` and the `demo` project ingested. Read-only on the shared demo graph:
clusters it against the demo expectations; the Postgres summary store and the Feature
write-back run under a throwaway project id and are deleted afterwards."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest

from lma.config import get_settings, postgres_dsn
from lma.graph.store import GraphStore
from lma.mcp_server.tools import GraphTools
from lma.summarise.cache import Entry, PostgresSummaryStore
from lma.summarise.expect import check, load_spec
from lma.summarise.feature_store import write_features
from lma.summarise.features import map_features
from lma.summarise.graphview import ProjectGraph
from lma.summarise.naming import FeatureNamer

pytestmark = pytest.mark.integration
SPEC = Path(__file__).resolve().parents[1] / "fixtures" / "features" / "demo_expected.yaml"


async def test_live_demo_graph_clusters_and_store_roundtrip() -> None:
    s = get_settings()
    store = GraphStore.from_settings(s)
    tmp = f"summ-it-{uuid.uuid4().hex[:8]}"
    summaries = PostgresSummaryStore(postgres_dsn(s))
    try:
        nodes, edges = await store.export_project("demo")
        if not nodes:
            pytest.skip("demo project not ingested")
        demo = ProjectGraph.from_export("demo", nodes, edges)
        fm = map_features(demo)
        assert all(c.ok for c in check(demo, fm, load_spec(SPEC))), "demo clusters drifted"

        # Postgres: put / current / list under a throwaway project
        await summaries.put(Entry("k-" + tmp, tmp, "Repo:x", "repo", "m", "v", None,
                                  {"summary": "s", "cite": None, "claims": []}, 0.01))  # fmt: skip
        await summaries.set_current(tmp, "Repo:x", "k-" + tmp, "repo")
        got = await summaries.current(tmp, "Repo:x")
        assert got is not None and got.data["summary"] == "s" and got.cost_usd == 0.01
        assert [e.node_id for e in await summaries.list_current(tmp, "repo")] == ["Repo:x"]

        # Feature write-back on a copy of the demo graph under the throwaway project id
        copy = ProjectGraph.from_export(tmp, nodes, edges)
        await store.driver.execute_query(
            "MATCH (n:Node {project_id: 'demo'}) WHERE n.kind <> 'Feature' "
            "WITH collect(n {.*, project_id: $p, uid: $p + '|' + n.id}) AS rows "
            "UNWIND rows AS r CREATE (c:Node) SET c = r",
            {"p": tmp},
        )
        named = await FeatureNamer(copy, summaries, None, model_name="none").name_all(
            map_features(copy)
        )
        written = await write_features(store, copy, named)
        assert written["features"] == 4 and written["belongs_to"] > 10
        tools = GraphTools(store, tmp, summaries)
        out = await tools.list_features(query="orders")
        assert {f["id"] for f in out["results"]} == {
            "Feature:shop-web:checkout", "Feature:billing-api:api-invoice",
            "Feature:reports:cron-daily-revenue", "Feature:reports:monthly-revenue",
        }  # fmt: skip
        assert out["evidence"]
    finally:
        await summaries.delete_project(tmp)
        await store.delete_project(tmp)
        await store.close()
