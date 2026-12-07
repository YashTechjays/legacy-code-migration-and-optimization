"""The summary hierarchy: function -> file -> module -> repo, built from graph facts only.

- function level: Function nodes with a location (named functions and the file-level
  `#main` code), plus SQL objects (stored procedures, views).
- file level: File nodes that hold at least one function-level unit.
- module level: the .NET project (Module node) that CONTAINS the file, else the file's
  top-level directory (synthetic id `Dir:<repo>:<dir>`; no node is added to the graph).
- repo level: Repo nodes.

Each unit carries deterministic facts with their evidence; the model only interprets them.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from lma.summarise.graphview import ProjectGraph, cite

LEVELS = ("function", "file", "module", "repo")
CODE_KINDS = ("Function", "StoredProc", "DbView")
MAX_FACTS = 40
MAX_CALLERS = 8

Fact = tuple[str, str | None]  # (text, cite)


@dataclass
class Unit:
    id: str
    level: str
    name: str
    repo: str
    kind: str
    path: str | None = None
    line_start: int | None = None
    line_end: int | None = None
    content_hash: str | None = None
    facts: list[Fact] = field(default_factory=list)
    children: list[str] = field(default_factory=list)
    partial: bool = False  # a filtered run: some children were out of scope

    @property
    def cite(self) -> str | None:
        return cite(self.repo, self.path, self.line_start, self.line_end)


def _capped(facts: list[Fact]) -> list[Fact]:
    if len(facts) <= MAX_FACTS:
        return facts
    return [*facts[:MAX_FACTS], (f"... {len(facts) - MAX_FACTS} more facts not shown", None)]


def function_facts(g: ProjectGraph, node_id: str) -> list[Fact]:
    facts: list[Fact] = []
    for e in g.outgoing(node_id):
        dst = g.nodes[e.dst]
        name, kind = g.name(e.dst), dst.get("kind")
        if e.type == "CALLS":
            facts.append((f"calls {kind} {name} ({e.dst})", e.cite))
        elif e.type == "CALLS_HTTP":
            method = e.props.get("method") or "ANY"
            facts.append(
                (
                    f"calls HTTP {method} {e.props.get('url') or name} -> endpoint {name} in repo "
                    f"{dst.get('repo')}",
                    e.cite,
                )
            )
        elif e.type in ("READS", "WRITES"):
            verb = "writes" if e.type == "WRITES" else "reads"
            facts.append((f"{verb} table {name}", e.cite))
        elif e.type == "UNRESOLVED":
            facts.append(
                (
                    f"UNRESOLVED {e.props.get('reason') or 'call'} `{e.props.get('raw') or name}`: "
                    "the target is not known statically",
                    e.cite,
                )
            )
        elif e.type == "USES_CONFIG":
            facts.append((f"uses config/session key {name}", e.cite))
        elif e.type == "DEPENDS_ON":
            facts.append((f"depends on {kind} {name}", e.cite))
        elif e.type == "EXPOSES":
            ep = g.nodes[e.dst]
            sched = f" (schedule {ep['schedule']})" if ep.get("schedule") else ""
            facts.append((f"handles entry point {name}{sched}", e.cite or g.node_cite(e.dst)))
    callers = g.incoming(node_id, "CALLS")
    for e in callers[:MAX_CALLERS]:
        facts.append((f"called by {g.name(e.src)} ({e.src})", e.cite))
    if len(callers) > MAX_CALLERS:
        facts.append((f"... called from {len(callers) - MAX_CALLERS} more places", None))
    for e in g.incoming(node_id, "DEPENDS_ON"):
        src = g.nodes[e.src]
        if src.get("kind") == "Report":
            facts.append((f"entry code of report {src.get('name')}", e.cite))
    n = g.nodes[node_id]
    if n.get("external_calls"):
        ext = ", ".join(list(n["external_calls"])[:15])
        facts.append((f"calls builtins/unknown functions: {ext}", None))
    return _capped(facts)


def _in_scope(n: dict[str, object], repo: str | None, prefix: str | None) -> bool:
    if repo and n.get("repo") != repo:
        return False
    return not (prefix and not str(n.get("path") or "").startswith(prefix))


def _module_of(g: ProjectGraph, file_id: str, repo: str, path: str) -> tuple[str, str]:
    for e in g.incoming(file_id, "CONTAINS"):
        if g.nodes[e.src].get("kind") == "Module":
            return e.src, g.name(e.src)
    top = path.split("/", 1)[0] if "/" in path else "(root)"
    return f"Dir:{repo}:{top}", f"{repo}/{top}"


def build_units(
    g: ProjectGraph, repo: str | None = None, path_prefix: str | None = None
) -> dict[str, list[Unit]]:
    filtered = bool(repo or path_prefix)
    by_file: dict[tuple[str, str], list[str]] = defaultdict(list)
    all_by_file: dict[tuple[str, str], list[str]] = defaultdict(list)
    funcs: list[Unit] = []
    for n in g.by_kind(*CODE_KINDS):
        if not g.is_real(n["id"]) or n.get("line_start") is None or not n.get("repo"):
            continue
        key = (str(n["repo"]), str(n["path"]))
        all_by_file[key].append(n["id"])
        if not _in_scope(n, repo, path_prefix):
            continue
        by_file[key].append(n["id"])
        funcs.append(
            Unit(
                id=n["id"],
                level="function",
                name=str(n.get("name") or n["id"]),
                repo=key[0],
                kind=str(n["kind"]),
                path=key[1],
                line_start=int(n["line_start"]),
                line_end=int(n.get("line_end") or n["line_start"]),
                content_hash=n.get("content_hash"),
                facts=function_facts(g, n["id"]),
            )
        )
    file_nodes = {
        (str(f["repo"]), str(f["path"])): f
        for f in g.by_kind("File")
        if f.get("repo") and f.get("path")
    }
    files: list[Unit] = []
    modules: dict[str, Unit] = {}
    module_files_all: dict[str, set[tuple[str, str]]] = defaultdict(set)
    module_files_scope: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for key in all_by_file:
        fnode = file_nodes.get(key)
        mid, _ = _module_of(g, fnode["id"] if fnode else "", *key)
        module_files_all[mid].add(key)
    for key, children in sorted(by_file.items()):
        fnode = file_nodes.get(key)
        fid = str(fnode["id"]) if fnode else f"File:{key[0]}:{key[1]}"
        ends = [int(g.nodes[c].get("line_end") or g.nodes[c]["line_start"]) for c in children]
        facts: list[Fact] = []
        if fnode:
            for e in g.outgoing(fid, "INCLUDES"):
                facts.append((f"includes {g.nodes[e.dst].get('path')}", e.cite))
            inc = g.incoming(fid, "INCLUDES")
            for e in inc[:MAX_CALLERS]:
                facts.append((f"included by {g.nodes[e.src].get('path')}", e.cite))
        files.append(
            Unit(
                id=fid,
                level="file",
                name=f"{key[0]}/{key[1]}",
                repo=key[0],
                kind="File",
                path=key[1],
                line_start=1,
                line_end=max([int((fnode or {}).get("line_end") or 0), *ends]),
                content_hash=(fnode or {}).get("content_hash"),
                facts=_capped(facts),
                children=sorted(children),
            )
        )
        mid, mname = _module_of(g, fid, *key)
        mod = modules.get(mid)
        if mod is None:
            mnode = g.nodes.get(mid, {})
            mod = modules[mid] = Unit(
                id=mid,
                level="module",
                name=mname,
                repo=key[0],
                kind="Module",
                path=mnode.get("path"),
                line_start=mnode.get("line_start"),
                line_end=mnode.get("line_end"),
            )
        mod.children.append(fid)
        module_files_scope[mid].add(key)
    for mid, mod in modules.items():
        mod.partial = filtered and bool(module_files_all[mid] - module_files_scope[mid])
    repos: dict[str, Unit] = {}
    for mod in sorted(modules.values(), key=lambda m: m.id):
        r = repos.get(mod.repo)
        if r is None:
            r = repos[mod.repo] = Unit(
                id=f"Repo:{mod.repo}",
                level="repo",
                name=mod.repo,
                repo=mod.repo,
                kind="Repo",
                facts=repo_facts(g, mod.repo),
            )
        r.children.append(mod.id)
        r.partial = r.partial or mod.partial
    if filtered:
        for r in repos.values():
            all_mods = {
                m for m, keys in module_files_all.items() if any(k[0] == r.repo for k in keys)
            }
            r.partial = r.partial or bool(all_mods - set(r.children))
    return {
        "function": funcs,
        "file": files,
        "module": sorted(modules.values(), key=lambda m: m.id),
        "repo": sorted(repos.values(), key=lambda r: r.id),
    }


def repo_facts(g: ProjectGraph, repo: str) -> list[Fact]:
    facts: list[Fact] = []
    eps = [n for n in g.by_kind("Endpoint") if n.get("repo") == repo and g.is_real(n["id"])]
    for ep in eps[:15]:
        facts.append((f"entry point {ep.get('name')}", g.node_cite(ep["id"])))
    if len(eps) > 15:
        facts.append((f"... {len(eps) - 15} more entry points", None))
    tables: dict[tuple[str, str], str | None] = {}
    links: list[Fact] = []
    for n in g.nodes.values():
        if n.get("repo") != repo:
            continue
        for e in g.outgoing(str(n["id"]), "READS", "WRITES", "CALLS_HTTP"):
            if e.type == "CALLS_HTTP":
                other = g.nodes[e.dst].get("repo")
                if other != repo:
                    links.append((f"calls repo {other} over HTTP ({g.name(e.dst)})", e.cite))
            else:
                tables.setdefault((e.type.lower(), g.name(e.dst)), e.cite)
    for (verb, name), c in sorted(tables.items())[:20]:
        facts.append((f"{verb} table {name}", c))
    facts += links[:10]
    for n in g.by_kind("Endpoint"):
        if n.get("repo") != repo:
            continue
        for e in g.incoming(str(n["id"]), "CALLS_HTTP"):
            other = g.nodes[e.src].get("repo")
            if other != repo:
                facts.append((f"called over HTTP by repo {other} ({g.name(e.src)})", e.cite))
    return _capped(facts)
