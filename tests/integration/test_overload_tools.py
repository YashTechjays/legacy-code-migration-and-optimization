"""Needs `make up`. The MCP lookups for C# overloads on the real Cypher: the legacy-solution
fixture graph (recorded sidecar output, no Docker) is loaded under its own project."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from lma.config import get_settings
from lma.graph.build import build_project
from lma.graph.store import GraphStore
from lma.ingest.manifest import load_manifest
from lma.mcp_server.tools import GraphTools

pytestmark = pytest.mark.integration
FIX = Path(__file__).parents[1] / "fixtures" / "dotnet"
PROJECT = "ovl-overloads-it"
ROUND = "Function:shop:Shop.Core.PriceCalculator::Round"
APPLY = "Function:shop:Shop.Core.DiscountPolicy::Apply(PriceCalculator,decimal)"


@pytest.fixture
async def tools() -> AsyncIterator[GraphTools]:
    sidecar = json.loads((FIX / "legacy-solution.sidecar.json").read_text())
    g, _ = build_project(
        load_manifest(FIX / "legacy-solution.manifest.yaml"), dotnet_runner=lambda _r: sidecar
    )
    store = GraphStore.from_settings(get_settings())
    await store.replace_project(PROJECT, g)
    try:
        yield GraphTools(store, PROJECT)
    finally:
        await store.delete_project(PROJECT)
        await store.close()


@pytest.mark.parametrize(
    "ref", [ROUND, "Shop.Core.PriceCalculator::Round", "PriceCalculator::Round"]
)
async def test_method_group_lists_every_overload(tools: GraphTools, ref: str) -> None:
    out = await tools.get_symbol(ref)
    res = out["results"]
    assert [o["symbol"]["signature"] for o in res["overloads"]] == [
        "Round(decimal)",
        "Round(decimal,int)",
    ]
    assert res["overloads"][1]["symbol"]["line_start"] == 21
    assert "2 overloads" in out["notes"][0]


async def test_exact_id_and_calls(tools: GraphTools) -> None:
    one = await tools.get_symbol(f"{ROUND}(decimal,int)")
    assert one["results"]["symbol"]["line_start"] == 21 and "notes" not in one
    callers = (await tools.get_callers(ROUND))["results"]
    assert {(c["symbol"]["id"], c["of"]) for c in callers} == {
        (APPLY, f"{ROUND}(decimal)"),
        (f"{ROUND}(decimal)", f"{ROUND}(decimal,int)"),
    }
    trace = (await tools.trace_feature(APPLY))["results"]
    assert {s["to"] for s in trace["steps"]} >= {f"{ROUND}(decimal)", f"{ROUND}(decimal,int)"}
    hood = (await tools.get_neighbourhood(ROUND))["results"]
    assert [c["id"] for c in hood["center"]] == [f"{ROUND}(decimal)", f"{ROUND}(decimal,int)"]
