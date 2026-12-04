"""Repo-wide resolution of raw adapter facts: calls, includes, dispatch handlers.

Anything that cannot be resolved is kept: as a placeholder node (props.resolved=False)
reached by an UNRESOLVED edge, or as `external_calls` on the caller (builtins/unknown).
"""

from __future__ import annotations

import posixpath
from collections import defaultdict
from dataclasses import dataclass, field

from lma.adapters.php.adapter import (
    Const,
    FileDir,
    Lit,
    Part,
    PhpFileResult,
    RawCall,
    file_key,
    function_key,
)
from lma.ir import Confidence, Edge, EdgeKind, Evidence, IRGraph, Node, NodeKind, uid


@dataclass
class RepoSymbols:
    repo: str
    functions: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    methods: dict[tuple[str, str], str] = field(default_factory=dict)
    methods_by_name: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    constants: dict[str, str | None] = field(default_factory=dict)
    files: set[str] = field(default_factory=set)


def build_symbols(repo: str, results: list[PhpFileResult], all_files: set[str]) -> RepoSymbols:
    syms = RepoSymbols(repo=repo, files=all_files)
    for r in results:
        for n in r.graph.nodes.values():
            if n.kind != NodeKind.FUNCTION or n.props.get("is_file_main"):
                continue
            qname = n.name
            if "::" in qname:
                cls, meth = qname.split("::", 1)
                syms.methods[(_short(cls).lower(), meth.lower())] = n.uid
                syms.methods_by_name[meth.lower()].append(n.uid)
            else:
                syms.functions[qname.lower()].append(n.uid)
                if "\\" in qname:
                    syms.functions[_short(qname).lower()].append(n.uid)
        for c in r.constants:
            syms.constants.setdefault(c.name, c.value)
    return syms


def _short(name: str) -> str:
    return name.rsplit("\\", 1)[-1]


@dataclass
class ResolveStats:
    calls_resolved: int = 0
    calls_external: int = 0
    calls_unresolved: int = 0
    includes_resolved: int = 0
    includes_unresolved: int = 0


def resolve_repo(results: list[PhpFileResult], syms: RepoSymbols, g: IRGraph) -> ResolveStats:
    stats = ResolveStats()
    external: dict[str, set[str]] = defaultdict(set)
    for r in results:
        for call in r.calls:
            _resolve_call(call, syms, g, stats, external)
        for inc in r.includes:
            _resolve_include(r, inc.parts, inc.raw, inc.evidence, syms, g, stats)
        for d in r.dispatch:
            handlers = [
                t
                for name in d.callees
                for t in syms.functions.get(_short(name.lstrip("\\")).lower(), [])
            ]
            for h in handlers or [r.main_uid]:
                g.add_edge(
                    Edge(kind=EdgeKind.EXPOSES, src=h, dst=d.endpoint_uid, evidence=d.evidence)
                )
    for caller, names in external.items():
        node = g.nodes.get(caller)
        if node is not None:
            node.props["external_calls"] = sorted(names)
    return stats


def _resolve_call(
    call: RawCall,
    syms: RepoSymbols,
    g: IRGraph,
    stats: ResolveStats,
    external: dict[str, set[str]],
) -> None:
    targets: list[str] = []
    conf = Confidence.STATIC
    if call.kind == "function":
        targets = syms.functions.get(call.name.lower(), []) or syms.functions.get(
            _short(call.name).lower(), []
        )
        if len(targets) > 1:
            conf = Confidence.DYNAMIC  # conditional/duplicate declarations
    elif call.kind in ("static", "this", "new") and call.cls:
        t = syms.methods.get((_short(call.cls).lower(), call.name.lower()))
        targets = [t] if t else []
        if not targets and call.kind == "this":
            targets, conf = _by_method_name(call.name, syms)
    elif call.kind == "method":
        targets, conf = _by_method_name(call.name, syms)
    elif call.kind == "dynamic":
        placeholder = Node(
            kind=NodeKind.FUNCTION,
            key=function_key(syms.repo, f"?{call.name}"),
            name=call.name,
            repo=syms.repo,
            confidence=Confidence.DYNAMIC,
            props={"resolved": False},
        )
        g.add_node(placeholder)
        g.add_edge(
            Edge(
                kind=EdgeKind.UNRESOLVED,
                src=call.caller,
                dst=placeholder.uid,
                confidence=Confidence.DYNAMIC,
                evidence=call.evidence,
                props={"reason": "dynamic call", "target_kind": "Function", "raw": call.name},
            )
        )
        stats.calls_unresolved += 1
        return
    if call.kind == "new" and not targets:
        return  # class without constructor, or library class
    if not targets:
        external[call.caller].add(f"{call.cls}::{call.name}" if call.cls else call.name)
        stats.calls_external += 1
        return
    for t in targets:
        g.add_edge(
            Edge(
                kind=EdgeKind.CALLS, src=call.caller, dst=t, confidence=conf, evidence=call.evidence
            )
        )
    stats.calls_resolved += 1


def _by_method_name(name: str, syms: RepoSymbols) -> tuple[list[str], Confidence]:
    hits = syms.methods_by_name.get(name.lower(), [])
    return (hits if len(hits) == 1 else []), Confidence.DYNAMIC


def _resolve_include(
    r: PhpFileResult,
    parts: list[Part],
    raw: str,
    evidence: Evidence,
    syms: RepoSymbols,
    g: IRGraph,
    stats: ResolveStats,
) -> None:
    file_dir = posixpath.dirname(r.path)
    target = _include_target(parts, file_dir, syms)
    if target is not None:
        g.add_edge(
            Edge(
                kind=EdgeKind.INCLUDES,
                src=r.file_uid,
                dst=uid(NodeKind.FILE, file_key(syms.repo, target)),
                evidence=evidence,
            )
        )
        stats.includes_resolved += 1
        return
    placeholder = Node(
        kind=NodeKind.FILE,
        key=file_key(syms.repo, f"?{raw}"),
        name=raw,
        repo=syms.repo,
        confidence=Confidence.DYNAMIC,
        props={"resolved": False},
    )
    g.add_node(placeholder)
    literal = all(isinstance(p, Lit | FileDir) for p in parts)
    g.add_edge(
        Edge(
            kind=EdgeKind.UNRESOLVED,
            src=r.file_uid,
            dst=placeholder.uid,
            confidence=Confidence.DYNAMIC,
            evidence=evidence,
            props={
                "reason": "include target not found" if literal else "dynamic include",
                "target_kind": "File",
                "raw": raw,
            },
        )
    )
    stats.includes_unresolved += 1


def _include_target(parts: list[Part], file_dir: str, syms: RepoSymbols) -> str | None:
    if not parts:
        return None
    base: str | None = None
    rest = parts
    if isinstance(parts[0], FileDir):
        base = file_dir
        for _ in range(parts[0].up):
            base = posixpath.dirname(base)
        rest = parts[1:]
    elif isinstance(parts[0], Const):
        value = syms.constants.get(parts[0].name)
        if value is None:
            return None
        rest = [Lit(value), *parts[1:]]
    if not all(isinstance(p, Lit) for p in rest):
        return None
    tail = "".join(p.text for p in rest if isinstance(p, Lit))
    candidates = (
        [posixpath.join(base, tail.lstrip("/"))]
        if base is not None
        else [posixpath.join(file_dir, tail), tail.lstrip("/")]
    )
    for c in candidates:
        norm = posixpath.normpath(c)
        if norm in syms.files:
            return norm
    # absolute deploy path, e.g. /var/www/app/lib/db.php: match by suffix
    stripped = tail.strip("/").split("/")
    for i in range(len(stripped)):
        suffix = "/".join(stripped[i:])
        if suffix in syms.files:
            return suffix
    return None
