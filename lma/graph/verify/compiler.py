"""Check the graph's C# CALLS edges against a stronger compilation.

The graph's edges come from ONE compilation of every .cs file in the repo, with only the
core library referenced. The check re-resolves each call with the sidecar's semantic mode:
one compilation per project, with the .NET Framework 4.8 reference assemblies, restored
NuGet DLLs and project references. Same compiler (Roslyn), better inputs; the report says
so. Outcomes per edge:

  confirmed     the call site resolves to the same method, declared in the same file
  contradicted  it resolves to something else (another declaration with the same name, an
                external method), so the edge is wrong
  unverifiable  the call did not bind (missing reference), or the file is in no project

Also: in-source calls the compiler finds that the graph lacks (missing), and UNRESOLVED
edges the compiler can resolve (listed as candidates, never changed here).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, field
from typing import Any

from lma.ir import EdgeKind, IRGraph

STATUSES = ("confirmed", "contradicted", "unverifiable")


def method_group(method_id: str) -> str:
    """'Ns.Type::Method(int,string)' -> 'Ns.Type::Method' (C# overload ids, protocol 2).
    Generic and explicit-interface forms ('Get<T>(int)', 'IFoo.Bar(int)') -> plain name."""
    head, sep, sig = method_id.partition("::")
    if not sep:
        return method_id
    name = sig.split("(", 1)[0]
    if not name.startswith("."):  # .ctor / .cctor keep their dot
        name = name.rsplit(".", 1)[-1]
    return f"{head}::{name.split('<', 1)[0]}"


@dataclass
class EdgeCheck:
    src: str
    dst: str
    status: str
    path: str | None
    line: int | None
    detail: str = ""


@dataclass
class CompilerCheck:
    repo: str
    checked: int = 0
    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys(STATUSES, 0))
    edges: list[EdgeCheck] = field(default_factory=list)
    missing: list[dict[str, Any]] = field(default_factory=list)
    missing_no_node: int = 0
    unresolved_resolvable: list[dict[str, Any]] = field(default_factory=list)
    unresolved_total: int = 0
    not_checked: dict[str, int] = field(default_factory=dict)
    # edges the syntax scan could not bind and chose by argument count ("arity") or listed
    # as one of several candidates ("ambiguous"), with their verdicts (also in `counts`)
    by_binding: dict[str, dict[str, int]] = field(default_factory=dict)

    @property
    def confirmed_share(self) -> float | None:
        return round(self.counts["confirmed"] / self.checked, 4) if self.checked else None

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["confirmed_share"] = self.confirmed_share
        return d


def check_calls(g: IRGraph, repo: str, semantic: dict[str, Any]) -> CompilerCheck:
    pref = f"Function:{repo}:"
    invs = [i for p in semantic.get("projects", []) for i in p.get("invocations", [])]
    compiled = {t["path"] for p in semantic.get("projects", []) for t in p.get("types", [])}
    by_caller: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_line: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for i in invs:
        by_caller[i["caller"]].append(i)
        by_line[(i["path"], i["line"])].append(i)
    res = CompilerCheck(repo=repo)
    calls = [
        e for e in g.edges_of(EdgeKind.CALLS) if e.src.startswith(pref) and e.dst.startswith(pref)
    ]
    for e in sorted(calls, key=lambda e: e.key):
        caller, target = e.src[len(pref) :], e.dst[len(pref) :]
        dst_path = g.nodes[e.dst].path if e.dst in g.nodes else None
        ev = e.evidence
        same = [
            i for i in by_caller.get(caller, []) if i["status"] == "src" and i["target"] == target
        ]
        at = (
            [i for i in by_line.get((ev.path, ev.line_start), []) if i["caller"] == caller]
            if ev
            else []
        )
        if any(i["target_path"] == dst_path for i in same):
            status, detail = "confirmed", ""
        elif same:
            status = "contradicted"
            detail = (
                f"resolves to {target} declared in {same[0]['target_path']}; the graph's "
                f"node is in {dst_path} (one name defined more than once, merged into one "
                "node)"
            )
        elif other := [i for i in at if i["status"] in ("src", "ext")]:
            status = "contradicted"
            where = "external " if other[0]["status"] == "ext" else ""
            detail = f"resolves to {where}{other[0]['target']}"
            if other[0]["status"] == "src" and method_group(other[0]["target"]) == method_group(
                target
            ):
                detail += " (another overload of the same method)"
        elif ev is not None and ev.path not in compiled:
            status, detail = "unverifiable", "file is in no compiled project"
        else:
            status, detail = "unverifiable", "the call does not bind (missing reference?)"
        res.checked += 1
        res.counts[status] += 1
        binding = str(e.props.get("binding") or "bound")
        if binding != "bound":  # the syntax scan did not bind it: arity / ambiguous candidates
            by = res.by_binding.setdefault(binding, dict.fromkeys(STATUSES, 0))
            by[status] += 1
            detail = f"{detail}; graph binding: {binding}".lstrip("; ")
        res.edges.append(
            EdgeCheck(
                e.src, e.dst, status, ev.path if ev else None, ev.line_start if ev else None, detail
            )
        )
    have = {(e.src, e.dst) for e in calls}
    seen: set[tuple[str, str]] = set()
    for i in invs:
        if i["status"] != "src":
            continue
        s, d = pref + i["caller"], pref + i["target"]
        if s not in g.nodes or d not in g.nodes:
            res.missing_no_node += 1
            continue
        if (s, d) not in have and (s, d) not in seen:
            seen.add((s, d))
            res.missing.append({"src": s, "dst": d, "path": i["path"], "line": i["line"]})
    for e in g.edges_of(EdgeKind.UNRESOLVED):
        if not e.src.startswith(pref) or e.evidence is None:
            continue
        res.unresolved_total += 1
        hits = [
            i
            for i in by_line.get((e.evidence.path, e.evidence.line_start), [])
            if i["status"] == "src"
        ]
        if hits:
            res.unresolved_resolvable.append(
                {
                    "src": e.src,
                    "path": e.evidence.path,
                    "line": e.evidence.line_start,
                    "candidates": sorted({h["target"] for h in hits}),
                }
            )
    for e in g.edges.values():
        if e.kind in (EdgeKind.CALLS, EdgeKind.UNRESOLVED):
            continue
        src = g.nodes.get(e.src)
        if src is not None and src.repo == repo:
            res.not_checked[e.kind.value] = res.not_checked.get(e.kind.value, 0) + 1
    res.not_checked = dict(sorted(res.not_checked.items()))
    return res
