"""What gets embedded, and the incremental embed run.

One document per node:
- `summary`: a node with a current summary (function / file / module / repo / feature, from
  `lma summarise` / `lma features`): the summary and its claims, plus the facts card below
  when the node is a function or file. Model-written text.
- `feature`: a Feature node on the graph without a summary row: its name, description and
  rules (model-written) plus its entries and tables (deterministic).
- `facts`: every other function and file: a deterministic card built from the graph only
  (name split into words, path, callees, callers, tables read / written, external calls,
  functions defined). No model wrote it.

Text is secret-redacted and capped before embedding. A row is re-embedded only when its
text hash changes; rows for nodes that no longer have a document are deleted.
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from lma.gateway.redact import redact
from lma.summarise.cache import Entry
from lma.summarise.embed import Embedder
from lma.summarise.graphview import ProjectGraph
from lma.summarise.vectors import VectorRow, VectorStore

MAX_CHARS = 1500  # bge-small reads 512 tokens; longer text is cut by the model anyway
MAX_LIST = 12
_CITE = re.compile(r"^\[([^/\]]+)/(.+):L(\d+)-L(\d+)\]$")
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


@dataclass
class Doc:
    node_id: str
    level: str
    source: str
    text: str
    repo: str | None = None
    path: str | None = None
    line_start: int | None = None
    line_end: int | None = None

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()


@dataclass
class EmbedStats:
    documents: int = 0
    embedded: int = 0
    unchanged: int = 0
    deleted: int = 0
    by_source: dict[str, int] = field(default_factory=dict)
    redactions: int = 0


def words(name: str) -> str:
    """tep_validate_password -> 'tep validate password'; getUserById -> 'get user by id'."""
    return " ".join(w.lower() for w in re.split(r"[^A-Za-z0-9]+", _CAMEL.sub(" ", name)) if w)


def _short_list(items: Iterable[str]) -> str:
    seen = sorted(set(items))
    more = f" (+{len(seen) - MAX_LIST} more)" if len(seen) > MAX_LIST else ""
    return ", ".join(seen[:MAX_LIST]) + more


def _loc(n: dict[str, Any]) -> dict[str, Any]:
    first = 1 if n.get("kind") == "File" else None  # a file's evidence is its first line
    return {
        "repo": n.get("repo"),
        "path": n.get("path"),
        "line_start": n.get("line_start") or first,
        "line_end": n.get("line_end") or n.get("line_start") or first,
    }


def _from_cite(cite: str | None) -> dict[str, Any]:
    m = _CITE.match(cite or "")
    if not m:
        return {}
    return {"repo": m[1], "path": m[2], "line_start": int(m[3]), "line_end": int(m[4])}


class _Facts:
    def __init__(self, g: ProjectGraph) -> None:
        self.g = g
        self.by_file: dict[tuple[str, str], list[str]] = defaultdict(list)
        self.main: dict[tuple[str, str], str] = {}
        for f in g.by_kind("Function"):
            if not f.get("repo") or not f.get("path"):
                continue
            where = (str(f["repo"]), str(f["path"]))
            if f.get("is_file_main"):
                self.main[where] = str(f["id"])
            else:
                self.by_file[where].append(str(f["id"]))

    def _tables(self, fid: str, kind: str) -> list[str]:
        return [self.g.name(e.dst) for e in self.g.outgoing(fid, kind)]

    def function(self, fid: str) -> str:
        g, n = self.g, self.g.nodes[fid]
        name = str(n.get("name") or fid)
        lines = [f"function {name} ({words(name)}) in {n.get('repo')}/{n.get('path')}"]
        callees = [g.name(e.dst) for e in g.outgoing(fid, "CALLS")]
        callers = [g.name(e.src) for e in g.incoming(fid, "CALLS")]
        for label, items in (
            ("calls", callees), ("called by", callers),
            ("reads tables", self._tables(fid, "READS")),
            ("writes tables", self._tables(fid, "WRITES")),
            ("external calls", [str(x) for x in n.get("external_calls") or []]),
        ):  # fmt: skip
            if items:
                lines.append(f"{label}: {_short_list(items)}")
        if any(e.type == "UNRESOLVED" for e in g.outgoing(fid)):
            lines.append("has unresolved dynamic calls or includes")
        return "\n".join(lines)

    def file(self, file_id: str) -> str:
        g, n = self.g, self.g.nodes[file_id]
        repo, path = str(n.get("repo")), str(n.get("path"))
        lines = [f"file {repo}/{path} ({words(path)})"]
        fns = self.by_file.get((repo, path), [])
        if fns:
            lines.append(f"defines: {_short_list(g.name(f) for f in fns)}")
        main = self.main.get((repo, path))
        scope = [*fns, *([main] if main else [])]
        for label, kind in (("reads tables", "READS"), ("writes tables", "WRITES")):
            tables = [t for f in scope for t in self._tables(f, kind)]
            if tables:
                lines.append(f"{label}: {_short_list(tables)}")
        inc = [g.name(e.dst) for e in g.outgoing(file_id, "INCLUDES")]
        if inc:
            lines.append(f"includes: {_short_list(inc)}")
        eps = [g.name(e.dst) for f in scope for e in g.outgoing(f, "EXPOSES")]
        if eps:
            lines.append(f"entry points: {_short_list(eps)}")
        return "\n".join(lines)


def _summary_text(e: Entry) -> str:
    d = e.data
    out = [f"{e.level} {d.get('name') or e.node_id}: {d.get('summary') or ''}".strip()]
    for c in d.get("claims") or d.get("rules") or []:
        text = c.get("text") or c.get("rule") if isinstance(c, dict) else None
        if text:
            out.append(f"- {text}")
    if d.get("description"):
        out.append(str(d["description"]))
    return "\n".join(out)


def _feature_text(f: dict[str, Any]) -> str:
    import json

    out = [f"feature {f.get('name') or f['id']}: {f.get('description') or ''}".strip()]
    for label, key in (
        ("entries", "entries"), ("reads tables", "tables_read"),
        ("writes tables", "tables_written"),
    ):  # fmt: skip
        if f.get(key):
            out.append(f"{label}: {_short_list(str(x) for x in f[key])}")
    for r in json.loads(f.get("rules_json") or "[]"):
        if isinstance(r, dict) and r.get("rule"):
            out.append(f"- {r['rule']}")
    return "\n".join(out)


def build_docs(
    g: ProjectGraph, summaries: list[Entry], features: list[dict[str, Any]] | None = None
) -> tuple[list[Doc], int]:
    """Documents for one project and the number of secrets redacted from them."""
    facts = _Facts(g)
    docs: dict[str, Doc] = {}
    for e in summaries:
        claims = [c for c in e.data.get("claims") or [] if isinstance(c, dict)]
        loc = (
            _from_cite(e.data.get("cite"))
            or (_loc(g.nodes[e.node_id]) if e.node_id in g.nodes else {})
            or next((x for c in claims if (x := _from_cite(c.get("cite")))), {})
        )  # module / repo summaries have no own span: their first cited claim
        text = _summary_text(e)
        if e.node_id in g.nodes and g.nodes[e.node_id].get("kind") == "Function":
            text += "\n" + facts.function(e.node_id)
        elif e.node_id in g.nodes and g.nodes[e.node_id].get("kind") == "File":
            text += "\n" + facts.file(e.node_id)
        docs[e.node_id] = Doc(e.node_id, e.level, "summary", text, **loc)
    for f in features or []:
        fid = str(f["id"])
        if fid not in docs:
            loc = {k: f.get(k) for k in ("repo", "path", "line_start", "line_end")}
            docs[fid] = Doc(fid, "feature", "feature", _feature_text(f), **loc)
    for n in g.by_kind("Function", "File"):
        nid = str(n["id"])
        if nid in docs or not g.is_real(nid) or n.get("is_file_main"):
            continue
        if n["kind"] == "Function":
            docs[nid] = Doc(nid, "function", "facts", facts.function(nid), **_loc(n))
        else:
            docs[nid] = Doc(nid, "file", "facts", facts.file(nid), **_loc(n))
    redactions = 0
    for d in docs.values():
        r = redact(d.text)
        redactions += r.count
        d.text = r.text[:MAX_CHARS]
    return sorted(docs.values(), key=lambda d: d.node_id), redactions


async def embed_project(
    project: str,
    docs: list[Doc],
    store: VectorStore,
    embedder: Embedder,
    *,
    batch: int = 256,
) -> EmbedStats:
    """Embed only new or changed documents; delete rows whose node has no document now."""
    model = embedder.info.model_id
    have = await store.hashes(project, model)
    todo = [d for d in docs if have.get(d.node_id) != d.content_hash]
    stats = EmbedStats(documents=len(docs), unchanged=len(docs) - len(todo))
    for d in docs:
        stats.by_source[f"{d.level}/{d.source}"] = (
            stats.by_source.get(f"{d.level}/{d.source}", 0) + 1
        )
    for i in range(0, len(todo), batch):
        part = todo[i : i + batch]
        vectors = embedder.passages([d.text for d in part])
        await store.upsert(
            [
                VectorRow(project, d.node_id, model, d.level, d.source, d.content_hash, d.repo,
                          d.path, d.line_start, d.line_end, d.text, v)
                for d, v in zip(part, vectors, strict=True)
            ]
        )  # fmt: skip
        stats.embedded += len(part)
    gone = sorted(set(have) - {d.node_id for d in docs})
    await store.delete(project, model, gone)
    stats.deleted = len(gone)
    return stats
