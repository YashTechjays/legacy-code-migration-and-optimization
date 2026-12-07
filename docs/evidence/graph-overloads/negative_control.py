"""Negative controls for per-overload Function nodes (D28). Deterministic, no model.

usage: uv run python docs/evidence/graph-overloads/negative_control.py <manifest> <out.json>
(LMA_ROSLYN_IMAGE = a protocol-2 image; the semantic output is cached per commit + image)

1. baseline   the graph as built: compiler check (lma verify-graph's step 1).
2. collapsed  overloads merged back into one node per Type::Method (the first overload's
              id and lines, every edge moved onto it): the graph before D28.
3. sibling    a seeded sample of confirmed, compiler-bound edges into a method with
              overloads, each pointed at a sibling overload (the shape of the D27
              refutations: right method, wrong overload).
4. old check  the collapsed graph checked the pre-D28 way (ids without parameter lists on
              both sides): how many wrong-overload edges that check let through.
"""

from __future__ import annotations

import copy
import json
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from lma.adapters.dotnet.semantic import analyse_repo, dotnet_repos
from lma.graph.build import build_project
from lma.graph.verify.compiler import check_calls, method_group
from lma.ingest.manifest import load_manifest
from lma.ir import IRGraph, NodeKind

SAMPLE = 200
SEED = 7


def rebuild_edges(g: IRGraph, alias: dict[str, str]) -> None:
    edges = list(g.edges.values())
    g.edges = {}
    for e in edges:
        e.src, e.dst = alias.get(e.src, e.src), alias.get(e.dst, e.dst)
        g.add_edge(e)


def collapse(g: IRGraph) -> IRGraph:
    out = copy.deepcopy(g)
    first: dict[str, str] = {}
    alias: dict[str, str] = {}
    for uid in sorted(
        out.nodes, key=lambda u: (out.nodes[u].path or "", out.nodes[u].line_start or 0, u)
    ):
        n = out.nodes[uid]
        if n.kind == NodeKind.FUNCTION and n.props.get("overloads"):
            keep = first.setdefault(f"{n.repo}|{n.name}", uid)
            if keep != uid:
                alias[uid] = keep
    for uid in alias:
        del out.nodes[uid]
    rebuild_edges(out, alias)
    return out


def old_ids(g: IRGraph, sem: dict[str, Any]) -> tuple[IRGraph, dict[str, Any]]:
    """Pre-D28 ids on both sides: 'Function:<repo>:Ns.Type::Method'."""
    out = copy.deepcopy(g)
    alias = {}
    for uid, n in list(out.nodes.items()):
        if n.kind == NodeKind.FUNCTION and n.props.get("signature"):
            new = f"Function:{n.repo}:{n.name}"
            alias[uid] = new
            del out.nodes[uid]
            n.key = new.removeprefix("Function:")
            out.add_node(n)
    rebuild_edges(out, alias)
    s = copy.deepcopy(sem)
    for p in s.get("projects", []):
        for i in p.get("invocations", []):
            i["caller"] = method_group(i["caller"])
            if i["status"] == "src" and i["target"]:
                i["target"] = method_group(i["target"])
    return out, s


def summary(g: IRGraph, repo: str, sem: dict[str, Any]) -> dict[str, Any]:
    res = check_calls(g, repo, sem)
    return {
        "checked": res.checked,
        "counts": res.counts,
        "confirmed_share": res.confirmed_share,
        "contradicted_other_overload": sum(
            1 for e in res.edges if e.status == "contradicted" and "another overload" in e.detail
        ),
        "by_binding": res.by_binding,
    }


def main(manifest: Path, out_path: Path) -> None:
    m = load_manifest(manifest)
    g, _ = build_project(m)
    result: dict[str, Any] = {"project": m.project, "repos": {}}
    for spec in dotnet_repos(m):
        sem = analyse_repo(m, spec).semantic
        r: dict[str, Any] = {"baseline": summary(g, spec.name, sem)}
        r["collapsed"] = summary(collapse(g), spec.name, sem)
        # sibling: confirmed, compiler-bound edges into an overloaded method
        base = check_calls(g, spec.name, sem)
        groups: dict[tuple[str | None, str], list[str]] = {}
        for n in g.by_kind(NodeKind.FUNCTION):
            if n.repo == spec.name and n.props.get("overloads"):
                groups.setdefault((n.repo, n.name), []).append(n.uid)
        pool = sorted(
            (e.src, e.dst)
            for e in base.edges
            if e.status == "confirmed"
            and e.dst in g.nodes
            and g.nodes[e.dst].props.get("overloads")
            and not g.edges[f"CALLS|{e.src}|{e.dst}"].props.get("binding")
        )
        picked = random.Random(SEED).sample(pool, min(SAMPLE, len(pool)))  # noqa: S311
        broken = copy.deepcopy(g)
        moved = []
        for src, dst in picked:
            n = g.nodes[dst]
            sibling = next(u for u in sorted(groups[(n.repo, n.name)]) if u != dst)
            if f"CALLS|{src}|{sibling}" in broken.edges:
                continue  # the caller also calls the sibling: moving would merge two facts
            e = broken.edges.pop(f"CALLS|{src}|{dst}")
            e.dst = sibling
            broken.add_edge(e)
            moved.append((src, sibling))
        chk = {(e.src, e.dst): e for e in check_calls(broken, spec.name, sem).edges}
        verdicts = Counter(chk[x].status for x in moved)
        r["sibling"] = {
            "pool": len(pool),
            "moved": len(moved),
            "verdicts": dict(verdicts),
            "named_other_overload": sum("another overload" in chk[x].detail for x in moved),
        }
        og, osem = old_ids(collapse(g), sem)
        old = summary(og, spec.name, osem)
        r["old_check_on_collapsed"] = old
        result["repos"][spec.name] = r
    out_path.write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
