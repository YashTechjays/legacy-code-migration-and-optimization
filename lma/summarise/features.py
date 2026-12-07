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
5. Merge, same repo only (lma/summarise/merge_rules.py): handlers in the same class (a
   controller); or distinctive signatures (handlers + rarely reached code that is not library
   code + the tables it writes) with Jaccard >= 0.5; or the same file-name prefix plus code
   only those pages use.
6. Plug-in families (lma/summarise/plugins.py): files a dynamic include may load, grouped by
   directory, with the code only they reach. Linked to the features that hold the loader as
   "may load" (a candidate, never a resolved call).
7. Links: feature -> feature over HTTP, and features sharing tables.
8. Every function still unreached gets a reason (lma/summarise/unreached.py).

`MapperOptions` switches steps off: `V1` is the D27 mapper, used as the baseline and as the
negative control.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

from lma.summarise import merge_rules, plugins
from lma.summarise.graphview import ProjectGraph
from lma.summarise.unreached import Why, classify

CODE_KINDS = ("Function", "StoredProc", "DbView")
MAX_CLOSURE = 400
MAX_DEPTH = 12
SHARED_FRACTION = 0.25
SHARED_MIN = 3
RARE_MAX = merge_rules.RARE_MAX


@dataclass(frozen=True)
class MapperOptions:
    library_cutoff: bool = True  # library code is never merge evidence
    prefix_merge: bool = True  # same file-name prefix + code only those pages use
    plugins: bool = True  # plug-in families from dynamic includes

    @property
    def label(self) -> str:
        if self == V1:
            return "v1"
        if self == MapperOptions():
            return "v2"
        off = [k for k, v in self.__dict__.items() if not v]
        return "v2-without-" + "-".join(off)


V1 = MapperOptions(library_cutoff=False, prefix_merge=False, plugins=False)
VARIANTS = {
    "v2": MapperOptions(),
    "v1": V1,
    "no-cutoff": MapperOptions(library_cutoff=False),
    "no-prefix": MapperOptions(prefix_merge=False),
    "no-plugins": MapperOptions(plugins=False),
}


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
    kind: str = "feature"  # feature | shared | plugin
    calls_features: list[str] = field(default_factory=list)
    called_by_features: list[str] = field(default_factory=list)
    shares_tables_with: dict[str, list[str]] = field(default_factory=dict)
    truncated: bool = False
    plugin_dir: str | None = None  # plugin: "<repo>/<dir>"
    loaders: list[tuple[str, str]] = field(default_factory=list)  # plugin: (raw include, cite)
    loads_plugins: list[str] = field(default_factory=list)  # feature -> plugin (candidate)
    loaded_by_features: list[str] = field(default_factory=list)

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
    unreached: list[str]  # named functions in no feature, family or shared code
    entry_count: int
    group_count: int
    unreached_why: dict[str, Why] = field(default_factory=dict)
    mapper: str = "v2"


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


def closure(g: ProjectGraph, c: Cluster, max_size: int = MAX_CLOSURE) -> None:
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
            if len(seen) >= max_size:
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


def _groups(g: ProjectGraph, entries: list[EntryPoint]) -> list[Cluster]:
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
    return raw


def _absorb(m: Cluster, c: Cluster) -> None:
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


def map_features(
    g: ProjectGraph,
    opts: MapperOptions | None = None,
    texts: Iterable[tuple[str, str, str]] | None = None,
) -> FeatureMap:
    """`texts` (repo, path, text) lets the unreached classifier find names written as strings;
    without it that reason is not checked."""
    opts = opts or MapperOptions()
    entries = entry_points(g)
    raw = _groups(g, entries)
    # shared infrastructure
    reach: dict[str, set[int]] = defaultdict(set)
    for i, c in enumerate(raw):
        for f in c.functions - c.handlers:
            reach[f].add(i)
    all_handlers = set().union(*(c.handlers for c in raw)) if raw else set()
    threshold = max(SHARED_MIN, math.ceil(SHARED_FRACTION * len(raw)))
    shared = {f for f, n in reach.items() if len(n) >= threshold and f not in all_handlers}
    for c in raw:
        c.shared = c.functions & shared
    groups = [
        merge_rules.Group(
            c.repo,
            frozenset(c.handlers),
            frozenset(c.functions),
            merge_rules.prefix_key(c.entries[0].kind, c.entries[0].name),
            frozenset({p for h in c.handlers if (p := _parent_class(g, h))}),
        )
        for c in raw
    ]
    fams = plugins.families(g) if opts.plugins or opts.library_cutoff else []
    library = None
    if opts.library_cutoff:  # bootstrap / shared includes, and files a loader picks at runtime
        library = merge_rules.library_files(g, groups, threshold)
        library |= {f"File:{f.repo}:{path}" for f in fams for path in f.files}
    uf = _UnionFind(len(raw))
    reasons: dict[int, set[str]] = defaultdict(set)
    for i, j, why in merge_rules.merge_pairs(g, groups, reach, shared, library, opts.prefix_merge):
        uf.union(i, j)
        reasons[i].add(why)
        reasons[j].add(why)
    merged: dict[int, Cluster] = {}
    for i, c in enumerate(raw):
        m = merged.setdefault(uf.find(i), c)
        if m is not c:
            _absorb(m, c)
        m.rule = sorted(set(m.rule) | reasons[i])
    clusters = list(merged.values())
    for c in clusters:
        c.entries.sort(key=_entry_order)
        c.http_out = sorted(set(c.http_out), key=lambda x: (x[0], x[1] or ""))
        c.unresolved = sorted(set(c.unresolved), key=lambda x: (x[0], x[1], x[2] or ""))
    _assign_ids(clusters)
    clusters.sort(key=lambda c: c.id)
    if opts.plugins:
        clusters += _plugin_clusters(g, clusters, shared, fams)
    clusters += _shared_clusters(g, shared)
    _link(clusters)
    reached = set().union(*(c.functions for c in clusters)) if clusters else set()
    unreached = sorted(
        n["id"]
        for n in g.by_kind("Function")
        if g.is_real(n["id"]) and not n.get("is_file_main") and n["id"] not in reached
    )
    reasons_unreached = classify(g, unreached, reached, texts) if opts != V1 else {}
    return FeatureMap(
        g.project, clusters, unreached, len(entries), len(raw), reasons_unreached, opts.label
    )


def _plugin_clusters(
    g: ProjectGraph, features: list[Cluster], shared: set[str], fams: list[plugins.Family]
) -> list[Cluster]:
    explained = set().union(*(c.functions for c in features)) if features else set()
    by_file: dict[str, list[Cluster]] = defaultdict(list)
    for c in features:
        for f in c.functions:
            n = g.nodes.get(f) or {}
            key = f"File:{n.get('repo')}:{n.get('path')}"
            if c not in by_file[key]:
                by_file[key].append(c)
    out = []
    for fam in fams:
        c = Cluster(
            id=f"Feature:{fam.repo}:plugins-{slugify(fam.dir)}",
            repo=fam.repo,
            entries=[],
            handlers=set(fam.seeds),
            kind="plugin",
            plugin_dir=f"{fam.repo}/{fam.dir}",
            loaders=[(ld.raw, ld.cite or "") for ld in fam.loaders],
            rule=[
                "plug-in family: files in one directory that a dynamic include may load "
                f"({len(fam.files)} file(s)); the loader's choice is configuration (unresolved)"
            ],
        )
        closure(g, c, plugins.MAX_FAMILY)
        c.functions -= explained  # code an entry point reaches is already in its feature
        c.handlers &= c.functions
        if not c.functions:
            continue
        c.shared = c.functions & shared
        for ld in fam.loaders:
            for feat in by_file.get(ld.file, []):
                if feat.id not in c.loaded_by_features:
                    c.loaded_by_features.append(feat.id)
                if c.id not in feat.loads_plugins:
                    feat.loads_plugins.append(c.id)
        out.append(c)
    return out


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
            if o.id == c.id or o.kind != "feature" or c.kind != "feature":
                continue
            common = sorted(tables & (set(o.reads) | set(o.writes)))
            if common:
                c.shares_tables_with[o.id] = common
