"""Needs `make up`. Triage / verification write-back and the read-back export against Neo4j."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from lma.config import get_settings
from lma.graph.build import build_project
from lma.graph.store import GraphStore
from lma.graph.verify.rebuild import canonical, diff_store
from lma.ingest.manifest import load_manifest
from lma.ir import EdgeKind, IRGraph

pytestmark = pytest.mark.integration
MANIFEST = Path(__file__).parents[1] / "fixtures" / "acme" / "manifest.yaml"
PROJECT = "writeback-it"


@pytest.fixture
async def loaded() -> AsyncIterator[tuple[GraphStore, IRGraph]]:
    store = GraphStore.from_settings(get_settings())
    g, _ = build_project(load_manifest(MANIFEST))
    await store.replace_project(PROJECT, g)
    try:
        yield store, g
    finally:
        await store.delete_project(PROJECT)
        await store.close()


async def test_set_node_and_edge_props(loaded: tuple[GraphStore, IRGraph]) -> None:
    store, g = loaded
    node = next(iter(g.nodes))
    n = await store.set_node_props(
        PROJECT, [{"id": node, "props": {"hotspot_score": 0.5}}, {"id": "nope", "props": {}}]
    )
    assert n == 1
    call = next(e for e in g.edges.values() if e.kind is EdgeKind.CALLS)
    m = await store.set_edge_props(
        PROJECT, EdgeKind.CALLS, [{"src": call.src, "dst": call.dst, "props": {"verify": "x"}}]
    )
    assert m == 1
    nodes, edges = await store.export_project(PROJECT)
    assert next(r for r in nodes if r["id"] == node)["hotspot_score"] == 0.5
    assert any(
        e["type"] == "CALLS" and e["src"] == call.src and e.get("verify") == "x" for e in edges
    )


async def test_readback_matches_ir(loaded: tuple[GraphStore, IRGraph]) -> None:
    store, g = loaded
    nodes, edges = await store.export_project(PROJECT)
    assert diff_store(canonical(g), nodes, edges).differences == 0
