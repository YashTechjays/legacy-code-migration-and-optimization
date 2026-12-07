"""Repo-wide resolution of raw adapter facts: calls, includes, dispatch handlers, and SQL
whose table names come from constants.

Anything that cannot be resolved is kept: as a placeholder node (props.resolved=False)
reached by an UNRESOLVED edge, or as `external_calls` on the caller (builtins/unknown).
"""

from __future__ import annotations

import posixpath
import re
from collections import defaultdict
from dataclasses import dataclass, field

from lma.adapters.common import add_table_edge, file_key, function_key
from lma.adapters.php.adapter import (
    Const,
    FileDir,
    Lit,
    Part,
    PhpFileResult,
    RawCall,
    RawSql,
    emit_sql,
    is_fully_literal,
    render,
)
from lma.ir import Confidence, Edge, EdgeKind, Evidence, IRGraph, Node, NodeKind, uid
from lma.ir.models import PropValue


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
    pending: dict[str, list[Part]] = {}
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
            if c.value is None and c.parts:
                pending.setdefault(c.name, c.parts)
    # define('DIR_WS_CLASSES', DIR_WS_INCLUDES . 'classes/'): resolve chains of constants
    for _ in range(5):
        progress = False
        for name, parts in list(pending.items()):
            sub = substitute_constants(parts, syms.constants)
            if syms.constants.get(name) is None and is_fully_literal(sub):
                syms.constants[name] = render(sub)
                del pending[name]
                progress = True
        if not progress:
            break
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
    sql_with_constants: int = 0  # queries/helper calls that used constants
    sql_tables_via_constants: int = 0  # table edges found after substituting them


def resolve_repo(
    results: list[PhpFileResult], syms: RepoSymbols, g: IRGraph, db: str = "default"
) -> ResolveStats:
    stats = ResolveStats()
    external: dict[str, set[str]] = defaultdict(set)
    for r in results:
        for call in r.calls:
            _resolve_call(call, syms, g, stats, external)
        for inc in r.includes:
            _resolve_include(r, inc.parts, inc.raw, inc.evidence, syms, g, stats)
        for q in r.sql:
            _resolve_sql(q, syms, g, db, stats)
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


def substitute_constants(parts: list[Part], constants: dict[str, str | None]) -> list[Part]:
    out: list[Part] = []
    for p in parts:
        value = constants.get(p.name) if isinstance(p, Const) else None
        out.append(Lit(value) if value is not None else p)
    merged: list[Part] = []
    for p in out:
        if merged and isinstance(p, Lit) and isinstance(merged[-1], Lit):
            merged[-1] = Lit(merged[-1].text + p.text)
        else:
            merged.append(p)
    return merged


def _resolve_sql(q: RawSql, syms: RepoSymbols, g: IRGraph, db: str, stats: ResolveStats) -> None:
    stats.sql_with_constants += 1
    parts = substitute_constants(q.parts, syms.constants)
    if q.helper is None:
        stats.sql_tables_via_constants += emit_sql(g, db, q.caller, parts, q.evidence)
        return
    name = render(parts).strip().strip("`").lower()
    if is_fully_literal(parts) and name.replace("_", "").isalnum():
        add_table_edge(g, db, q.caller, name, q.access, q.evidence, Confidence.STATIC,
                       {"via": q.helper})  # fmt: skip
        stats.sql_tables_via_constants += 1
    elif q.caller in g.nodes:
        g.nodes[q.caller].props["dynamic_table_sql"] = True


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
        if t is None and call.kind == "new" and "\\" not in call.cls:
            # PHP 4 style constructor: a method named like its (non-namespaced) class runs
            # on `new` when there is no __construct (PHP < 8).
            short = _short(call.cls).lower()
            t = syms.methods.get((short, short))
        targets = [t] if t else []
        if not targets and call.kind == "this":
            targets, conf = _by_method_name(call.name, syms)
    elif call.kind == "typed" and call.cls:
        # $x = new C; $x->m(): C's own method, else (inherited / magic) the by-name rule
        t = syms.methods.get((_short(call.cls).lower(), call.name.lower()))
        targets = [t] if t else []
        if not targets:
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
    parts = substitute_constants(parts, syms.constants)
    target = _include_target(parts, file_dir, syms)
    conf = Confidence.STATIC
    props: dict[str, PropValue] = {}
    if target is None and len(parts) > 1 and isinstance(parts[0], Const):
        # DIR_FS_CATALOG . 'includes/x.php': the base dir is only known at runtime, the
        # rest of the path is literal -> match by suffix, flagged as an inference.
        target = _include_target(parts[1:], "", syms)
        conf, props = Confidence.DYNAMIC, {"base_dir_constant": parts[0].name}
    if target is not None:
        g.add_edge(
            Edge(
                kind=EdgeKind.INCLUDES,
                src=r.file_uid,
                dst=uid(NodeKind.FILE, file_key(syms.repo, target)),
                confidence=conf,
                evidence=evidence,
                props=props,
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
    props = {
        "reason": "include target not found" if literal else "dynamic include",
        "target_kind": "File",
        "raw": raw,
    }
    if not literal:
        props["path_pattern"] = include_pattern(parts, file_dir)
    g.add_edge(
        Edge(
            kind=EdgeKind.UNRESOLVED,
            src=r.file_uid,
            dst=placeholder.uid,
            confidence=Confidence.DYNAMIC,
            evidence=evidence,
            props=props,
        )
    )
    stats.includes_unresolved += 1


def include_pattern(parts: list[Part], file_dir: str) -> str:
    """A glob for the files a dynamic include may load: literal text kept, every runtime
    value a `*`. A leading unknown base (an unresolved constant) stays `*`; __DIR__ becomes
    the including file's directory. Only a hint for grouping candidates, never an edge."""
    out: list[str] = []
    for i, p in enumerate(parts):
        if isinstance(p, Lit):
            out.append(p.text)
        elif isinstance(p, FileDir) and i == 0:
            base = file_dir
            for _ in range(p.up):
                base = posixpath.dirname(base)
            out.append(base + "/" if base else "")
        elif not out or out[-1] != "*":
            out.append("*")
    return re.sub(r"/{2,}", "/", "".join(out)).lstrip("/") or "*"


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
