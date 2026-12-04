"""The whole static pipeline (no Neo4j, no LLM) must reproduce tests/fixtures/acme/expected.yaml."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

import pytest
import yaml

from lma.graph.build import BuildReport, build_project
from lma.ingest.manifest import load_manifest
from lma.ir import Confidence, EdgeKind, IRGraph, NodeKind, uid

FIXTURE = Path(__file__).parents[1] / "fixtures" / "acme"


@pytest.fixture(scope="module")
def built() -> tuple[IRGraph, BuildReport]:
    return build_project(load_manifest(FIXTURE / "manifest.yaml"))


@pytest.fixture(scope="module")
def expected() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((FIXTURE / "expected.yaml").read_text())
    return data


def fn(symbol: str) -> str:
    return uid(NodeKind.FUNCTION, symbol)


def ep(repo: str, route: str) -> str:
    return uid(NodeKind.ENDPOINT, f"{repo}:{route}")


def test_no_parse_errors(built: tuple[IRGraph, BuildReport]) -> None:
    _, report = built
    for repo, stats in report.repos.items():
        if not repo.startswith("_"):
            assert stats["parse_errors"] == 0, repo


def test_endpoints(built: tuple[IRGraph, BuildReport], expected: dict[str, Any]) -> None:
    g, _ = built
    real = {
        (n.repo, n.name)
        for n in g.by_kind(NodeKind.ENDPOINT)
        if n.props.get("resolved") is not False
    }
    want = {(e["repo"], e["route"]) for e in expected["endpoints"]}
    assert real == want
    for e in expected["endpoints"]:
        exposes = {
            x.src for x in g.edges_of(EdgeKind.EXPOSES) if x.dst == ep(e["repo"], e["route"])
        }
        assert exposes == {fn(e["exposed_by"])}, e["route"]
        if "schedule" in e:
            assert g.nodes[ep(e["repo"], e["route"])].props["schedule"] == e["schedule"]


def test_calls(built: tuple[IRGraph, BuildReport], expected: dict[str, Any]) -> None:
    g, _ = built
    out: dict[str, set[str]] = defaultdict(set)
    for e in g.edges_of(EdgeKind.CALLS):
        out[e.src].add(e.dst)
    for caller, callees in expected["calls"].items():
        assert out[fn(caller)] == {fn(c) for c in callees}, caller


def test_includes(built: tuple[IRGraph, BuildReport], expected: dict[str, Any]) -> None:
    g, _ = built
    out: dict[str, set[str]] = defaultdict(set)
    for e in g.edges_of(EdgeKind.INCLUDES):
        out[e.src].add(e.dst)
    for repo, files in expected["includes"].items():
        for src, targets in files.items():
            got = out[uid(NodeKind.FILE, f"{repo}:{src}")]
            assert got == {uid(NodeKind.FILE, f"{repo}:{t}") for t in targets}, src


def test_unresolved_include(built: tuple[IRGraph, BuildReport], expected: dict[str, Any]) -> None:
    g, _ = built
    unresolved = [
        e for e in g.edges_of(EdgeKind.UNRESOLVED) if e.props.get("target_kind") == "File"
    ]
    want = expected["unresolved_includes"]
    assert len(unresolved) == len(want)
    assert unresolved[0].src == uid(NodeKind.FILE, f"{want[0]['repo']}:{want[0]['file']}")
    assert unresolved[0].props["raw"] == want[0]["raw"]
    assert unresolved[0].confidence == Confidence.DYNAMIC


def test_table_access(built: tuple[IRGraph, BuildReport], expected: dict[str, Any]) -> None:
    g, _ = built
    access: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for kind, letter in ((EdgeKind.READS, "R"), (EdgeKind.WRITES, "W")):
        for e in g.edges_of(kind):
            access[e.src][g.nodes[e.dst].name].add(letter)
    assert set(access) == {fn(f) for f in expected["table_access"]}
    for func, tables in expected["table_access"].items():
        assert {t: {a} for t, a in tables.items()} == dict(access[fn(func)]), func


def test_shared_tables(built: tuple[IRGraph, BuildReport], expected: dict[str, Any]) -> None:
    g, _ = built
    per_table: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for kind, letter in ((EdgeKind.READS, "R"), (EdgeKind.WRITES, "W")):
        for e in g.edges_of(kind):
            repo = g.nodes[e.src].repo
            assert repo is not None
            per_table[g.nodes[e.dst].name][repo].add(letter)
    shared = {t: repos for t, repos in per_table.items() if len(repos) > 1}
    want = {
        t: {r: set(a) for r, a in repos.items()} for t, repos in expected["shared_tables"].items()
    }
    assert {t: dict(r) for t, r in shared.items()} == want


def test_http_links(built: tuple[IRGraph, BuildReport], expected: dict[str, Any]) -> None:
    g, _ = built
    links = g.edges_of(EdgeKind.CALLS_HTTP)
    got = {(e.src, e.dst, e.props["method"], e.confidence.value) for e in links}
    want = {
        (fn(x["from"]), ep(x["to_repo"], x["to_route"]), x["method"], x["confidence"])
        for x in expected["http_links"]
    }
    assert got == want
    assert all(e.props["cross_repo"] is True for e in links)


def test_unresolved_http(built: tuple[IRGraph, BuildReport], expected: dict[str, Any]) -> None:
    g, _ = built
    unresolved = [
        e for e in g.edges_of(EdgeKind.UNRESOLVED) if e.props.get("target_kind") == "Endpoint"
    ]
    assert len(unresolved) == len(expected["unresolved_http"])
    for e, want in zip(unresolved, expected["unresolved_http"], strict=True):
        assert e.src == fn(want["from"])
        assert want["raw_contains"] in str(e.props["raw"])


def test_constants(built: tuple[IRGraph, BuildReport], expected: dict[str, Any]) -> None:
    g, _ = built
    for repo, consts in expected["config_constants"].items():
        for name, value in consts.items():
            node = g.nodes[uid(NodeKind.CONFIG_KEY, f"{repo}:const:{name}")]
            assert node.props["value"] == value


def test_evidence_on_every_semantic_edge(built: tuple[IRGraph, BuildReport]) -> None:
    g, _ = built
    semantic = {
        EdgeKind.CALLS,
        EdgeKind.READS,
        EdgeKind.WRITES,
        EdgeKind.CALLS_HTTP,
        EdgeKind.INCLUDES,
        EdgeKind.UNRESOLVED,
    }
    missing = [e.key for e in g.edges.values() if e.kind in semantic and e.evidence is None]
    assert missing == []
