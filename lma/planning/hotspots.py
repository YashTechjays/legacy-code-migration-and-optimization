"""Coupling hotspots: which classes are risky to move first.

Per class, from the graph: fan-in (distinct caller classes), fan-out (distinct callee
classes), the size of the dependency cycle it sits in (strongly connected component of the
class call graph; 1 = no cycle) and git churn (commits touching its file). Score = mean of
the metrics' percentile ranks, so it is relative to this codebase and every raw value is
shown next to it. When churn could not be measured (shallow clone) it is left out of the
score, and the report says so.
"""

from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from typing import Any

from lma.ingest.churn import FileChurn
from lma.ir import EdgeKind, IRGraph, NodeKind


@dataclass
class ClassMetrics:
    uid: str
    name: str
    repo: str | None
    path: str | None
    line: int | None
    module: str | None
    fan_in: int = 0
    fan_out: int = 0
    scc_size: int = 1
    churn_commits: int | None = None
    churn_lines: int | None = None
    score: float = 0.0
    review: bool = False


@dataclass
class HotspotResult:
    classes: list[ClassMetrics]
    cycles: list[list[str]]  # class names per cycle (size > 1), biggest first
    metrics: list[str]
    churn_measured: bool
    churn_note: str
    review_share: float
    extra: dict[str, Any] = field(default_factory=dict)

    def as_dict(self, top: int | None = None) -> dict[str, Any]:
        d = asdict(self)
        if top is not None:
            d["classes"] = d["classes"][:top]
        return d


def strongly_connected(nodes: Iterable[str], edges: dict[str, set[str]]) -> list[list[str]]:
    """Tarjan's algorithm, iterative (deep call chains must not hit Python's recursion limit)."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    out: list[list[str]] = []
    counter = 0
    for start in sorted(nodes):
        if start in index:
            continue
        work: list[tuple[str, list[str]]] = [(start, sorted(edges.get(start, ())))]
        index[start] = low[start] = counter
        counter += 1
        stack.append(start)
        on_stack.add(start)
        while work:
            v, todo = work[-1]
            if todo:
                w = todo.pop(0)
                if w not in index:
                    index[w] = low[w] = counter
                    counter += 1
                    stack.append(w)
                    on_stack.add(w)
                    work.append((w, sorted(edges.get(w, ()))))
                elif w in on_stack:
                    low[v] = min(low[v], index[w])
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[v])
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop()
                    on_stack.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                out.append(sorted(comp))
    return out


def percentile_ranks(values: list[float]) -> list[float]:
    """0..1, ties share the mid rank; a metric with one value everywhere ranks 0."""
    n = len(values)
    if n < 2 or max(values) == min(values):
        return [0.0] * n
    srt = sorted(values)
    out = []
    for v in values:
        less = bisect_left(srt, v)
        equal = bisect_right(srt, v) - less
        out.append((less + 0.5 * (equal - 1)) / (n - 1))
    return out


def hotspots(
    g: IRGraph,
    *,
    repo: str | None = None,
    churn: dict[str, FileChurn] | None = None,
    churn_measured: bool = False,
    churn_note: str = "",
    review_share: float = 0.10,
    only_paths: set[str] | None = None,
) -> HotspotResult:
    """`only_paths`: keep classes declared in these files (e.g. one solution's projects)."""
    classes = {
        n.uid: n
        for n in g.by_kind(NodeKind.CLASS)
        if (repo is None or n.repo == repo) and (only_paths is None or n.path in only_paths)
    }
    owner: dict[str, str] = {}  # function uid -> class uid
    file_module: dict[str, str] = {}
    for e in g.edges_of(EdgeKind.CONTAINS):
        if e.src in classes:
            owner[e.dst] = e.src
        elif e.src.startswith("Module:") and e.src in g.nodes:
            file_module[e.dst] = g.nodes[e.src].name
    out_edges: dict[str, set[str]] = {c: set() for c in classes}
    in_edges: dict[str, set[str]] = {c: set() for c in classes}
    for e in g.edges_of(EdgeKind.CALLS):
        a, b = owner.get(e.src), owner.get(e.dst)
        if a and b and a != b:
            out_edges[a].add(b)
            in_edges[b].add(a)
    comps = strongly_connected(classes, out_edges)
    scc = {c: len(comp) for comp in comps for c in comp}
    rows = []
    for c, n in classes.items():
        fc = (churn or {}).get(n.path or "") if churn_measured else None
        file_uid = f"File:{n.repo}:{n.path}"
        rows.append(
            ClassMetrics(
                uid=c,
                name=n.name,
                repo=n.repo,
                path=n.path,
                line=n.line_start,
                module=file_module.get(file_uid),
                fan_in=len(in_edges[c]),
                fan_out=len(out_edges[c]),
                scc_size=scc.get(c, 1),
                churn_commits=(fc.commits if fc else 0) if churn_measured else None,
                churn_lines=(fc.lines if fc else 0) if churn_measured else None,
            )
        )
    metrics = ["fan_in", "fan_out", "scc_size"] + (["churn_commits"] if churn_measured else [])
    ranks = [percentile_ranks([float(getattr(r, m) or 0) for r in rows]) for m in metrics]
    for i, r in enumerate(rows):
        r.score = round(sum(rk[i] for rk in ranks) / len(metrics), 3) if rows else 0.0
    rows.sort(key=lambda r: (-r.score, -r.fan_in, -r.scc_size, r.name))
    cut = math.ceil(review_share * len(rows))
    for r in rows[:cut]:
        r.review = r.score > 0
    names = {c: classes[c].name for c in classes}
    cycles = sorted(
        ([names[c] for c in comp] for comp in comps if len(comp) > 1), key=lambda cy: (-len(cy), cy)
    )
    return HotspotResult(rows, cycles, metrics, churn_measured, churn_note, review_share)
