"""Graph verification (lma/graph/verify): the compiler check on the fixture solution, from
the recorded sidecar outputs, and the second-build / Neo4j read-back diffs."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from lma.graph.build import build_project
from lma.graph.verify.compiler import check_calls
from lma.graph.verify.rebuild import build_twice, canonical, diff_canonical, diff_store
from lma.ingest.manifest import load_manifest
from lma.ir import IRGraph

FIX = Path(__file__).parents[1] / "fixtures" / "dotnet"
SIDECAR = json.loads((FIX / "legacy-solution.sidecar.json").read_text())
SEM = json.loads((FIX / "legacy-solution.semantic.json").read_text())
DEMO = Path(__file__).parents[2] / "demo-targets"
R = "shop"


def fn(name: str) -> str:
    return f"Function:{R}:{name}"


@pytest.fixture(scope="module")
def graph() -> IRGraph:
    g, _ = build_project(
        load_manifest(FIX / "legacy-solution.manifest.yaml"), dotnet_runner=lambda _root: SIDECAR
    )
    return g


def test_merged_duplicate_is_contradicted(graph: IRGraph) -> None:
    res = check_calls(graph, R, SEM)
    by = {(e.src, e.dst): e for e in res.edges}
    slug = by[
        (fn("Shop.Web.Checkout::Page_Load(object,EventArgs)"), fn("Shop.Common.Text::Slug(string)"))
    ]
    assert slug.status == "contradicted"
    assert "Shop.Web/Text.cs" in slug.detail and "Shop.Core/Text.cs" in slug.detail
    assert (slug.path, slug.line) == ("Shop.Web/Checkout.aspx.cs", 17)


def test_other_calls_confirmed(graph: IRGraph) -> None:
    res = check_calls(graph, R, SEM)
    confirmed = {(e.src, e.dst) for e in res.edges if e.status == "confirmed"}
    page = fn("Shop.Web.Checkout::Page_Load(object,EventArgs)")
    total, apply = (
        fn("Shop.Core.PriceCalculator::Total(Order)"),
        fn("Shop.Core.DiscountPolicy::Apply(PriceCalculator,decimal)"),
    )
    save, conn = (
        fn("Shop.Data.OrderStore::Save(Order)"),
        fn("Shop.Data.OrderStore::ConnectionString()"),
    )
    store_total = fn("Shop.Data.OrderStore::Total(int)")
    round1 = fn("Shop.Core.PriceCalculator::Round(decimal)")
    assert confirmed == {
        (page, total),
        (page, save),
        (total, apply),
        (apply, round1),
        (save, conn),
        (store_total, conn),
        (fn("Shop.Services.OrderService::GetTotal(int)"), store_total),
        # overloads: Round(decimal) calls Round(decimal,int); each is its own node
        (round1, fn("Shop.Core.PriceCalculator::Round(decimal,int)")),
    }
    assert res.checked == 9 and res.counts == {"confirmed": 8, "contradicted": 1, "unverifiable": 0}
    assert res.confirmed_share == 0.8889
    assert res.missing == []  # the compiler finds no in-source call the graph lacks
    assert res.not_checked.get("CALLS") is None and res.not_checked["DEPENDS_ON"] > 0


def test_unbound_and_missing_are_reported(graph: IRGraph) -> None:
    sem = copy.deepcopy(SEM)
    for p in sem["projects"]:
        for i in p["invocations"]:
            if i["line"] == 12 and i["caller"] == "Shop.Core.PriceCalculator::Total(Order)":
                i.update(status="none", target=None, target_path=None)
    # a call the graph does not have
    core = next(p for p in sem["projects"] if p["name"] == "Shop.Core")
    core["invocations"].append(
        {
            "caller": "Shop.Core.PriceCalculator::Round(decimal,int)",
            "path": "Shop.Core/PriceCalculator.cs",
            "line": 23,
            "status": "src",
            "target": "Shop.Core.DiscountPolicy::Apply(PriceCalculator,decimal)",
            "target_path": "Shop.Core/DiscountPolicy.cs",
        }
    )
    res = check_calls(graph, R, sem)
    by = {(e.src, e.dst): e for e in res.edges}
    total = by[
        (
            fn("Shop.Core.PriceCalculator::Total(Order)"),
            fn("Shop.Core.DiscountPolicy::Apply(PriceCalculator,decimal)"),
        )
    ]
    assert total.status == "unverifiable" and "does not bind" in total.detail
    assert res.missing == [
        {
            "src": fn("Shop.Core.PriceCalculator::Round(decimal,int)"),
            "dst": fn("Shop.Core.DiscountPolicy::Apply(PriceCalculator,decimal)"),
            "path": "Shop.Core/PriceCalculator.cs",
            "line": 23,
        }
    ]


def test_canonical_diff_detects_changes(graph: IRGraph) -> None:
    a = canonical(graph)
    assert diff_canonical(a, canonical(graph), "same").differences == 0
    b = copy.deepcopy(a)
    edge = next(k for k in b["edges"] if k.startswith("CALLS|"))
    b["edges"][edge]["evidence"][2] += 1  # an evidence line moved
    b["nodes"]["Function:shop:Extra::x"] = dict(next(iter(b["nodes"].values())))
    del b["edges"][next(k for k in b["edges"] if k.startswith("DEPENDS_ON|"))]
    d = diff_canonical(a, b, "edited")
    assert d.counts["edges_changed"] == 1 and d.counts["nodes_only_in_second"] == 1
    assert d.counts["edges_only_in_first"] == 1 and d.differences == 3


def test_store_readback_diff(graph: IRGraph) -> None:
    ir = canonical(graph)
    nodes: list[dict[str, Any]] = [
        {"id": k, **{f: v[f] for f in ("kind", "name", "repo", "path", "line_start", "line_end")}}
        for k, v in ir["nodes"].items()
    ]
    edges = [
        {
            "type": e["kind"],
            "src": e["src"],
            "dst": e["dst"],
            "ev_path": e["evidence"][1] if e["evidence"] else None,
            "ev_line_start": e["evidence"][2] if e["evidence"] else None,
        }
        for e in ir["edges"].values()
        if e["src"] in ir["nodes"] and e["dst"] in ir["nodes"]
    ]
    assert diff_store(ir, nodes, edges).differences == 0
    d = diff_store(ir, nodes[1:], edges[1:])
    assert d.counts["nodes_missing_in_store"] == 1 and d.counts["edges_missing_in_store"] == 1


def test_two_builds_in_fresh_processes_are_identical() -> None:
    d = build_twice(DEMO)
    assert d.nodes[0] > 0 and d.differences == 0, d.examples
