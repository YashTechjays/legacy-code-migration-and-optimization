"""Feature mapper, deterministic part: cluster the graph into features. No model here.

1. Entry points: every Endpoint (HTTP page/route, cron job, CLI) with the functions that
   EXPOSE it, and every Report with the code it DEPENDS_ON.
2. Entries with the same handler functions are one group (a page and its rewrite route; a
   report and the page or cron job that runs it).
3. Closure per group: CALLS and DEPENDS_ON (functions, stored procedures, views), the
   file-level code of included files when it does something, the tables read / written,
   HTTP calls out (the walk stops there; the callee is another feature), UNRESOLVED edges
   (kept as unknowns, never followed), config keys.
4. Shared code: a function reached by at least max(3, 25% of the groups) is shared
   infrastructure (e.g. the DB helper); it belongs to a per-repo "shared code" feature,
   not to each feature.
5. Merge, same repo only: groups whose handlers sit in the same class (a controller), or
   whose signatures (handlers + functions reached by at most 3 groups + written tables)
   share at least 2 items with Jaccard >= 0.5.
6. Links: feature -> feature over HTTP, and features sharing tables.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass, field

from lma.summarise.graphview import ProjectGraph

CODE_KINDS = ("Function", "StoredProc", "DbView")
MAX_CLOSURE = 400
MAX_DEPTH = 12
SHARED_FRACTION = 0.25
SHARED_MIN = 3
MERGE_JACCARD = 0.5
MERGE_MIN_COMMON = 2
RARE_MAX = 3  # a function reached by at most this many groups is distinctive for merging


@dataclass(frozen=True)
class EntryPoint:
    id: str
    kind: str  # Endpoint | Report
    name: str
    repo: str
    cite: str | None
    handlers: tuple[str, ...]
    schedule: str | None = None


@dataclass
class Cluster:
    id: str
    repo: str
    entries: list[EntryPoint]
    handlers: set[str]
    functions: set[str] = field(default_factory=set)  # closure incl. handlers
    reads: dict[str, str | None] = field(default_factory=dict)  # table -> cite
    writes: dict[str, str | None] = field(default_factory=dict)
    http_out: list[tuple[str, str | None]] = field(default_factory=list)  # (endpoint, cite)
    unresolved: list[tuple[str, str, str | None]] = field(default_factory=list)  # src,raw,cite
    config: dict[str, str | None] = field(default_factory=dict)
    shared: set[str] = field(default_factory=set)
    rule: list[str] = field(default_factory=list)  # how it was formed
    kind: str = "feature"  # feature | shared
    calls_features: list[str] = field(default_factory=list)
    called_by_features: list[str] = field(default_factory=list)
    shares_tables_with: dict[str, list[str]] = field(default_factory=dict)
    truncated: bool = False

    @property
    def members(self) -> set[str]:
        return self.functions - self.shared

    @property
    def primary(self) -> EntryPoint | None:
        return self.entries[0] if self.entries else None


@dataclass
class FeatureMap:
    project: str
    clusters: list[Cluster]
    unreached: list[str]  # named functions no entry point reaches (dead, or dynamic only)
    entry_count: int
    group_count: int


def slugify(text: str) -> str:
    text = re.sub(r"^(?:ANY|GET|POST|PUT|DELETE|PATCH|CRON|CLI)\s+", "", text.strip())
    text = re.sub(r"\.(?:php|aspx|asmx|svc|ashx|cshtml)$", "", text)
    text = re.sub(r"\{[^}]*\}", "", text)
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "root"


def entry_points(g: ProjectGraph) -> list[EntryPoint]:
    out: list[EntryPoint] = []
    for ep in g.by_kind("Endpoint"):
        if ep.get("resolved") is False:
            continue
        exposes = g.incoming(ep["id"], "EXPOSES")
        handlers = tuple(sorted({e.src for e in exposes}))
        c = g.node_cite(ep["id"]) or next((e.cite for e in exposes if e.cite), None)
        out.append(
            EntryPoint(
                ep["id"],
                "Endpoint",
                str(ep.get("name")),
                str(ep.get("repo")),
                c,
                handlers,
                ep.get("schedule"),
            )
        )
    for rep in g.by_kind("Report"):
        deps = [
            e.dst
            for e in g.outgoing(rep["id"], "DEPENDS_ON")
            if g.nodes[e.dst].get("kind") in CODE_KINDS
        ]
        out.append(
            EntryPoint(
                rep["id"],
                "Report",
                str(rep.get("name")),
                str(rep.get("repo")),
                g.node_cite(rep["id"]),
                tuple(sorted(set(deps))),
            )
        )
    return out


def _does_something(g: ProjectGraph, fid: str) -> bool:
    return bool(g.outgoing(fid, "CALLS", "READS", "WRITES", "USES_CONFIG", "CALLS_HTTP"))


def _included_mains(g: ProjectGraph, fid: str) -> list[str]:
    """File-level code of the files this file-level code includes (it runs on include)."""
    out = []
    for c in g.incoming(fid, "CONTAINS"):
        if g.nodes[c.src].get("kind") != "File":
            continue
        for inc in g.outgoing(c.src, "INCLUDES"):
            for m in g.outgoing(inc.dst, "CONTAINS"):
                node = g.nodes[m.dst]
                if node.get("is_file_main") and _does_something(g, m.dst):
                    out.append(m.dst)
    return out


def closure(g: ProjectGraph, c: Cluster) -> None:
    frontier = sorted(c.handlers)
    seen = set(frontier)
    for _ in range(MAX_DEPTH):
        nxt: list[str] = []
        for fid in frontier:
            for e in g.outgoing(fid):
                dst = g.nodes[e.dst]
                if e.type in ("READS", "WRITES") or (
                    e.type == "DEPENDS_ON" and dst.get("kind") == "DbTable"
                ):
                    target = c.writes if e.type == "WRITES" else c.reads
                    target.setdefault(str(dst.get("name")), e.cite)
                elif e.type == "CALLS_HTTP":
                    c.http_out.append((e.dst, e.cite))
                elif e.type == "UNRESOLVED":
                    c.unresolved.append((fid, str(e.props.get("raw") or g.name(e.dst)), e.cite))
                elif e.type == "USES_CONFIG":
                    c.config.setdefault(str(dst.get("name")), e.cite)
                elif (
                    e.type in ("CALLS", "DEPENDS_ON")
                    and dst.get("kind") in CODE_KINDS
                    and e.dst not in seen
                    and g.is_real(e.dst)
                ):
                    seen.add(e.dst)
                    nxt.append(e.dst)
            if g.nodes[fid].get("is_file_main"):
                for m in _included_mains(g, fid):
                    if m not in seen:
                        seen.add(m)
                        nxt.append(m)
            if len(seen) >= MAX_CLOSURE:
                c.truncated = True
                break
        if not nxt or c.truncated:
            break
        frontier = sorted(nxt)
    c.functions = seen


class _UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def _entry_order(e: EntryPoint) -> tuple[int, str]:
    return (0 if e.kind == "Endpoint" else 1, e.name)


def own_tables(
    g: ProjectGraph, functions: set[str]
) -> tuple[dict[str, str | None], dict[str, str | None]]:
    """(reads, writes) by these functions themselves (not by the shared code they call)."""
    reads: dict[str, str | None] = {}
    writes: dict[str, str | None] = {}
    for fid in sorted(functions):
        for e in g.outgoing(fid, "READS", "WRITES", "DEPENDS_ON"):
            if g.nodes[e.dst].get("kind") != "DbTable":
                continue
            target = writes if e.type == "WRITES" else reads
            target.setdefault(g.name(e.dst), e.cite)
    return reads, writes


def _parent_class(g: ProjectGraph, fid: str) -> str | None:
    for e in g.incoming(fid, "CONTAINS"):
        if g.nodes[e.src].get("kind") == "Class":
            return e.src
    return None


def map_features(g: ProjectGraph) -> FeatureMap:
    entries = entry_points(g)
    groups: dict[tuple[str, ...], list[EntryPoint]] = defaultdict(list)
    for ep in entries:
        groups[ep.handlers or (ep.id,)].append(ep)
    raw: list[Cluster] = []
    for key, eps in sorted(groups.items()):
        eps.sort(key=_entry_order)
        handlers = {h for h in key if h in g.nodes}
        c = Cluster(id="", repo=eps[0].repo, entries=eps, handlers=handlers)
        c.rule.append(
            "entry points with the same handler code" if len(eps) > 1 else "one entry point"
        )
        closure(g, c)
        raw.append(c)
    # shared infrastructure
    reach: dict[str, int] = defaultdict(int)
    for c in raw:
        for f in c.functions - c.handlers:
            reach[f] += 1
    all_handlers = set().union(*(c.handlers for c in raw)) if raw else set()
    threshold = max(SHARED_MIN, math.ceil(SHARED_FRACTION * len(raw)))
    shared = {f for f, n in reach.items() if n >= threshold and f not in all_handlers}
    for c in raw:
        c.shared = c.functions & shared
    # merge: signatures use only code few groups reach, so common helpers cannot chain
    # unrelated pages together
    uf = _UnionFind(len(raw))
    sigs = []
    for c in raw:
        rare = c.handlers | {f for f in c.members if reach[f] <= RARE_MAX}
        writes = {f"W:{t}" for t in own_tables(g, rare)[1]}
        sigs.append(rare | writes)
    classes = [{_parent_class(g, h) for h in c.handlers} - {None} for c in raw]
    reasons: dict[int, set[str]] = defaultdict(set)
    for i in range(len(raw)):
        for j in range(i + 1, len(raw)):
            if raw[i].repo != raw[j].repo:
                continue
            if classes[i] & classes[j]:
                uf.union(i, j)
                reasons[i].add("handlers in the same class")
                reasons[j].add("handlers in the same class")
                continue
            inter = len(sigs[i] & sigs[j])
            union = len(sigs[i] | sigs[j])
            if inter >= MERGE_MIN_COMMON and inter / union >= MERGE_JACCARD:
                uf.union(i, j)
                why = f"shared code/written tables (Jaccard >= {MERGE_JACCARD})"
                reasons[i].add(why)
                reasons[j].add(why)
    merged: dict[int, Cluster] = {}
    for i, c in enumerate(raw):
        root = uf.find(i)
        m = merged.get(root)
        if m is None:
            merged[root] = c
            m = c
        else:
            m.entries += c.entries
            m.handlers |= c.handlers
            m.functions |= c.functions
            m.shared |= c.shared
            for t, ct in c.reads.items():
                m.reads.setdefault(t, ct)
            for t, ct in c.writes.items():
                m.writes.setdefault(t, ct)
            m.http_out += c.http_out
            m.unresolved += c.unresolved
            for k, ck in c.config.items():
                m.config.setdefault(k, ck)
            m.truncated = m.truncated or c.truncated
        m.rule = sorted(set(m.rule) | reasons[i])
    clusters = list(merged.values())
    for c in clusters:
        c.entries.sort(key=_entry_order)
        c.http_out = sorted(set(c.http_out), key=lambda x: (x[0], x[1] or ""))
        c.unresolved = sorted(set(c.unresolved), key=lambda x: (x[0], x[1], x[2] or ""))
    _assign_ids(clusters)
    clusters.sort(key=lambda c: c.id)
    clusters += _shared_clusters(g, shared)
    _link(clusters)
    reached = set().union(*(c.functions for c in clusters)) if clusters else set()
    unreached = sorted(
        n["id"]
        for n in g.by_kind("Function")
        if g.is_real(n["id"]) and not n.get("is_file_main") and n["id"] not in reached
    )
    return FeatureMap(g.project, clusters, unreached, len(entries), len(raw))


def _assign_ids(clusters: list[Cluster]) -> None:
    used: set[str] = set()
    for c in sorted(clusters, key=lambda c: (c.repo, c.primary.name if c.primary else "")):
        base = f"Feature:{c.repo}:{slugify(c.primary.name if c.primary else 'feature')}"
        fid, n = base, 2
        while fid in used:
            fid, n = f"{base}-{n}", n + 1
        used.add(fid)
        c.id = fid


def _shared_clusters(g: ProjectGraph, shared: set[str]) -> list[Cluster]:
    by_repo: dict[str, set[str]] = defaultdict(set)
    for f in shared:
        by_repo[str(g.nodes[f].get("repo"))].add(f)
    out = []
    for repo, funcs in sorted(by_repo.items()):
        c = Cluster(
            id=f"Feature:{repo}:shared-code",
            repo=repo,
            entries=[],
            handlers=set(),
            functions=set(funcs),
            kind="shared",
            rule=[f"reached by >= max({SHARED_MIN}, {SHARED_FRACTION:.0%} of groups)"],
        )
        for fid in sorted(funcs):
            for e in g.outgoing(fid, "READS", "WRITES"):
                target = c.writes if e.type == "WRITES" else c.reads
                target.setdefault(g.name(e.dst), e.cite)
        out.append(c)
    return out


def _link(clusters: list[Cluster]) -> None:
    by_entry = {ep.id: c.id for c in clusters for ep in c.entries}
    by_id = {c.id: c for c in clusters}
    for c in clusters:
        for ep_id, _ in c.http_out:
            other = by_entry.get(ep_id)
            if other and other != c.id and other not in c.calls_features:
                c.calls_features.append(other)
                by_id[other].called_by_features.append(c.id)
    for c in clusters:
        tables = set(c.reads) | set(c.writes)
        for o in clusters:
            if o.id == c.id or o.kind == "shared" or c.kind == "shared":
                continue
            common = sorted(tables & (set(o.reads) | set(o.writes)))
            if common:
                c.shares_tables_with[o.id] = common
