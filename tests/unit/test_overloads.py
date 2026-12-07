"""One graph Function node per C# overload (D28): ids, edges, lookups by the old id or the
plain name, the compiler check, and negative controls. Uses the recorded sidecar output of
tests/fixtures/dotnet/legacy-solution (expected results in its EXPECTED.md, "Overloads")."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from lma.adapters.common import function_key, overload_key
from lma.adapters.dotnet.adapter import convert
from lma.graph.build import build_project
from lma.graph.store import edge_row, node_row
from lma.graph.verify.compiler import check_calls, method_group
from lma.graph.verify.spotcheck import _shown_name
from lma.ingest.manifest import discover_manifest, load_manifest
from lma.ir import Confidence, EdgeKind, IRGraph, NodeKind
from lma.mcp_server.tools import GraphTools
from lma.summarise.graphview import ProjectGraph

FIX = Path(__file__).parents[1] / "fixtures" / "dotnet"
SIDECAR = json.loads((FIX / "legacy-solution.sidecar.json").read_text())
SEM = json.loads((FIX / "legacy-solution.semantic.json").read_text())
DEMO = Path(__file__).parents[2] / "demo-targets"
R = "shop"
ROUND = f"Function:{R}:Shop.Core.PriceCalculator::Round"  # the id before D28
ROUND_1 = f"{ROUND}(decimal)"
ROUND_2 = f"{ROUND}(decimal,int)"
APPLY = f"Function:{R}:Shop.Core.DiscountPolicy::Apply(PriceCalculator,decimal)"


@pytest.fixture(scope="module")
def graph() -> IRGraph:
    g, _ = build_project(
        load_manifest(FIX / "legacy-solution.manifest.yaml"), dotnet_runner=lambda _root: SIDECAR
    )
    return g


# ---------------------------------------------------------------- ids and nodes


def test_overload_key() -> None:
    assert overload_key("r", "Ns.T", "M(int,string)") == "r:Ns.T::M(int,string)"
    assert function_key("r", "Ns.T::M") == "r:Ns.T::M"  # PHP and the method group


def test_one_node_per_overload_with_its_own_lines(graph: IRGraph) -> None:
    a, b = graph.nodes[ROUND_1], graph.nodes[ROUND_2]
    assert a.name == b.name == "Shop.Core.PriceCalculator::Round"
    assert (a.props["signature"], b.props["signature"]) == ("Round(decimal)", "Round(decimal,int)")
    assert a.props["overloads"] == b.props["overloads"] == 2
    assert (a.line_start, a.line_end, b.line_start, b.line_end) == (15, 18, 21, 24)
    assert ROUND not in graph.nodes
    single = graph.nodes[APPLY]
    assert single.props["signature"] == "Apply(PriceCalculator,decimal)"
    assert "overloads" not in single.props


def test_calls_point_at_the_bound_overload(graph: IRGraph) -> None:
    calls = {(e.src, e.dst) for e in graph.edges_of(EdgeKind.CALLS)}
    assert (APPLY, ROUND_1) in calls and (APPLY, ROUND_2) not in calls  # Round(x): 1 arg
    assert (ROUND_1, ROUND_2) in calls  # Round(amount, 2)
    contains = {(e.src, e.dst) for e in graph.edges_of(EdgeKind.CONTAINS)}
    assert {(f"Class:{R}:Shop.Core.PriceCalculator", x) for x in (ROUND_1, ROUND_2)} <= contains


def test_php_ids_are_unchanged() -> None:
    g, _ = build_project(discover_manifest(DEMO))
    funcs = g.by_kind(NodeKind.FUNCTION)
    assert funcs and not any("signature" in n.props or "(" in n.key for n in funcs)
    assert {"Function:shop-web:place_order", "Function:billing-api:create_invoice"} <= set(g.nodes)


def _sidecar(calls: list[dict[str, Any]]) -> dict[str, Any]:
    def m(name: str, sig: str, line: int, calls: list[dict[str, Any]] | None = None) -> Any:
        return {"name": name, "signature": sig, "line_start": line, "line_end": line + 1,
                "is_public": True, "is_static": False, "attributes": [], "parameters": [],
                "calls": calls or [], "external_calls": [], "http": [], "sql": [],
                "ef": []}  # fmt: skip

    t = {"name": "T", "namespace": "N", "kind": "class", "line_start": 1, "line_end": 30,
         "bases": [], "attributes": [], "methods": [
             m("A", "A()", 2, calls), m("B", "B(int)", 5), m("B", "B(string)", 8),
             m("C", "C(int)", 11), m("C", "C(string)", 14)]}  # fmt: skip
    return {"version": 2, "files": [{"path": "T.cs", "lines": 30, "parse_errors": 0,
                                     "types": [t], "ef_tables": []}]}  # fmt: skip


def test_bound_arity_and_ambiguous_calls() -> None:
    res = convert("r", _sidecar([
        {"target": "N.T::B(int)", "binding": "bound", "candidates": [], "line": 3},
        {"target": "N.T::B(string)", "binding": "arity", "candidates": [], "line": 3},
        {"target": None, "binding": "ambiguous", "candidates": ["N.T::C(int)", "N.T::C(string)"],
         "line": 4},
    ]))  # fmt: skip
    e = {(x.src, x.dst): x for x in res.graph.edges_of(EdgeKind.CALLS)}
    a = "Function:r:N.T::A()"
    bound, arity = e[(a, "Function:r:N.T::B(int)")], e[(a, "Function:r:N.T::B(string)")]
    assert bound.confidence == Confidence.STATIC and "binding" not in bound.props
    assert arity.confidence == Confidence.STATIC and arity.props["binding"] == "arity"
    for sig in ("C(int)", "C(string)"):  # never one candidate picked at random
        amb = e[(a, f"Function:r:N.T::{sig}")]
        assert amb.confidence == Confidence.DYNAMIC
        assert amb.props["binding"] == "ambiguous" and amb.props["candidates"] == 2
    assert res.stats["calls_ambiguous"] == 1


def test_firmest_binding_wins_on_a_merged_edge() -> None:
    res = convert("r", _sidecar([
        {"target": None, "binding": "ambiguous", "candidates": ["N.T::C(int)", "N.T::C(string)"],
         "line": 3},
        {"target": "N.T::C(int)", "binding": "bound", "candidates": [], "line": 4},
    ]))  # fmt: skip
    edge = res.graph.edges["CALLS|Function:r:N.T::A()|Function:r:N.T::C(int)"]
    assert edge.confidence == Confidence.STATIC and "binding" not in edge.props
    assert edge.props["count"] == 2


def test_method_group() -> None:
    assert method_group("Ns.T::M(int,string)") == "Ns.T::M"
    assert method_group("Ns.T::Get<T>(Func<T,bool>)") == "Ns.T::Get"
    assert method_group("Ns.T::IFoo<A.B>.Bar(int)") == "Ns.T::Bar"
    assert method_group("Ns.T::.ctor(int)") == "Ns.T::.ctor"
    assert method_group("Ns.T::M") == "Ns.T::M"


def test_display_names() -> None:
    assert _shown_name("Ns.T::M", "M(int)") == "Ns.T::M(int)"
    assert _shown_name("place_order", None) == "place_order"
    pg = ProjectGraph(
        "p",
        {ROUND_1: {"id": ROUND_1, "name": "Shop.Core.PriceCalculator::Round",
                   "signature": "Round(decimal)", "overloads": 2},
         APPLY: {"id": APPLY, "name": "Shop.Core.DiscountPolicy::Apply",
                 "signature": "Apply(PriceCalculator,decimal)"}},
        [],
    )  # fmt: skip
    assert pg.name(ROUND_1) == "Shop.Core.PriceCalculator::Round(decimal)"
    assert pg.name(APPLY) == "Shop.Core.DiscountPolicy::Apply"


def test_triage_ids_are_graph_ids(graph: IRGraph) -> None:
    from lma.adapters.dotnet.projects import load_projects, parse_solution
    from lma.paths.b1_dotnet10 import load_triage_rules
    from lma.planning.triage import Thresholds, triage_projects

    root = FIX / "legacy-solution"
    out = triage_projects(R, root, load_projects(root, parse_solution(root, "Shop.sln")), SEM,
                          load_triage_rules(), Thresholds(), missing_packages={},
                          portable=lambda _p: None)  # fmt: skip
    ids = {fid for t in out for fid in t.function_tags}
    assert {ROUND_1, ROUND_2} <= ids and ids <= set(graph.nodes)


# ---------------------------------------------------------------- the compiler check


def test_compiler_confirms_both_overload_edges(graph: IRGraph) -> None:
    by = {(e.src, e.dst): e for e in check_calls(graph, R, SEM).edges}
    assert by[(APPLY, ROUND_1)].status == "confirmed"
    assert by[(ROUND_1, ROUND_2)].status == "confirmed"


def test_negative_control_edge_on_a_sibling_overload(graph: IRGraph) -> None:
    g = copy.deepcopy(graph)
    e = g.edges.pop(f"CALLS|{APPLY}|{ROUND_1}")
    e.dst = ROUND_2  # the shape of the D27 refutations: right method, wrong overload
    g.add_edge(e)
    chk = {(x.src, x.dst): x for x in check_calls(g, R, SEM).edges}[(APPLY, ROUND_2)]
    assert chk.status == "contradicted"
    assert "Round(decimal)" in chk.detail and "another overload" in chk.detail


def collapse_overloads(g: IRGraph) -> IRGraph:
    """The graph before D28: one node per Type::Method, carrying the first overload's lines
    and id; every edge of the other overloads moved onto it."""
    out = copy.deepcopy(g)
    first: dict[str, str] = {}
    alias: dict[str, str] = {}
    for uid in sorted(out.nodes):
        n = out.nodes[uid]
        if n.kind == NodeKind.FUNCTION and n.props.get("overloads"):
            keep = first.setdefault(f"{n.repo}|{n.name}", uid)
            if keep != uid:
                alias[uid] = keep
    for uid in alias:
        del out.nodes[uid]
    edges = list(out.edges.values())
    out.edges = {}
    for e in edges:
        e.src, e.dst = alias.get(e.src, e.src), alias.get(e.dst, e.dst)
        out.add_edge(e)
    return out


def test_negative_control_collapsed_overloads(graph: IRGraph) -> None:
    g = collapse_overloads(graph)
    assert ROUND_2 not in g.nodes
    res = check_calls(g, R, SEM)
    by = {(e.src, e.dst): e for e in res.edges}
    self_edge = by[(ROUND_1, ROUND_1)]  # was Round(decimal) -> Round(decimal,int)
    assert self_edge.status == "contradicted" and "another overload" in self_edge.detail
    assert res.counts["contradicted"] == 2  # + the merged duplicate Text::Slug


# ---------------------------------------------------------------- MCP lookups


class FakeStore:
    """Answers the few Cypher queries the lookups use, from rows built like the loader's
    (the real queries run in tests/integration/test_overload_tools.py)."""

    def __init__(self, g: IRGraph) -> None:
        self.nodes = {n.uid: node_row("p", n) for n in g.nodes.values()}
        self.edges = [
            (e.src, e.kind.value, e.dst, edge_row("p", e)["props"]) for e in g.edges.values()
        ]

    async def query(self, cypher: str, **p: Any) -> list[dict[str, Any]]:
        if "{project_id: $p, id: $id}) RETURN" in cypher:
            n = self.nodes.get(p["id"])
            return [{"n": n}] if n else []
        if "repo: $repo, name: $name" in cypher:
            rows = [n for n in self.nodes.values() if n["kind"] == "Function"
                    and n.get("repo") == p["repo"] and n["name"] == p["name"]]  # fmt: skip
            return [{"n": n} for n in sorted(rows, key=lambda n: n["id"])]
        if "is_file_main" in cypher:
            return []
        if "ENDS WITH $ref" in cypher:
            ref = p["ref"]
            for n in self.nodes.values():
                if n["kind"] in ("Function", "Endpoint", "DbTable") and (
                    n["name"].lower() == ref.lower()
                    or n["id"].endswith(ref)
                    or (n.get("signature") and n["name"].endswith(ref))
                ):
                    return [{"n": n}]
            return []
        if "count(*) AS n" in cypher:  # get_symbol relationships
            out: dict[tuple[str, str, bool], int] = {}
            for s, rel, d, _ in self.edges:
                for nid, outgoing in ((s, True), (d, False)):
                    if nid in p["ids"]:
                        out[(nid, rel, outgoing)] = out.get((nid, rel, outgoing), 0) + 1
            return [{"id": k[0], "rel": k[1], "outgoing": k[2], "n": v} for k, v in out.items()]
        if "AS of" in cypher:  # get_callers / get_callees
            incoming = cypher.startswith("MATCH (m:Node)")
            rows = []
            for s, rel, d, props in self.edges:
                if rel != "CALLS":
                    continue
                if (d if incoming else s) in p["ids"]:
                    other = s if incoming else d
                    rows.append({"of": d if incoming else s, "m": self.nodes[other],
                                 "rel": rel, "e": props})  # fmt: skip
            return rows
        raise AssertionError(f"unexpected query: {cypher[:80]}")


@pytest.fixture
def tools(graph: IRGraph) -> GraphTools:
    return GraphTools(FakeStore(graph), "p")  # type: ignore[arg-type]


async def test_exact_overload_id_gives_one_node(tools: GraphTools) -> None:
    out = await tools.get_symbol(ROUND_2)
    assert out["results"]["symbol"]["id"] == ROUND_2
    assert out["results"]["symbol"]["signature"] == "Round(decimal,int)"
    assert out["evidence"][0]["cite"] == f"[{R}/Shop.Core/PriceCalculator.cs:L21-L24]"
    assert "notes" not in out


@pytest.mark.parametrize(
    "ref",
    [ROUND, "Shop.Core.PriceCalculator::Round", "PriceCalculator::Round"],
    ids=["old-id", "plain-name", "name-suffix"],
)
async def test_old_id_and_plain_name_list_every_overload(tools: GraphTools, ref: str) -> None:
    out = await tools.get_symbol(ref)
    res = out["results"]
    assert res["method_group"] == "Shop.Core.PriceCalculator::Round"
    assert [o["symbol"]["id"] for o in res["overloads"]] == [ROUND_1, ROUND_2]
    assert res["overloads"][0]["relationships"]["in:CALLS"] == 1  # from Apply
    assert "2 overloads" in out["notes"][0] and "Round(decimal,int)" in out["notes"][0]
    assert len(out["evidence"]) == 2  # each overload's own lines


async def test_callers_and_callees_of_a_method_group(tools: GraphTools) -> None:
    callers = await tools.get_callers(ROUND)
    got = {(c["symbol"]["id"], c["of"]) for c in callers["results"]}
    assert got == {(APPLY, ROUND_1), (ROUND_1, ROUND_2)}
    callees = await tools.get_callees(ROUND)
    assert {(c["symbol"]["id"], c["of"]) for c in callees["results"]} == {(ROUND_2, ROUND_1)}
    one = await tools.get_callers(ROUND_1)
    assert [c["symbol"]["id"] for c in one["results"]] == [APPLY]
    assert "of" not in one["results"][0]


async def test_unknown_ref(tools: GraphTools) -> None:
    out = await tools.get_symbol(f"Function:{R}:Shop.Core.PriceCalculator::Nope")
    assert out["results"] is None and "unknown symbol" in out["notes"][0]
