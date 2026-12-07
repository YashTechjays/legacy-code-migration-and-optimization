"""An in-memory, read-only view of one project's graph, built from `GraphStore.export_project`.

Summaries and the feature mapper both read facts from here; nothing in this module talks to
a model. Pure, so it is unit-tested with hand-written node and edge rows.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

Row = dict[str, Any]
SKIP_KINDS = {"DbColumn", "Feature"}  # columns are noise here; features are our own output


def cite(repo: Any, path: Any, start: Any, end: Any = None) -> str | None:
    """The citation token used across LMA: [repo/path:Lstart-Lend]."""
    if not repo or not path or start is None:
        return None
    return f"[{repo}/{path}:L{int(start)}-L{int(end or start)}]"


@dataclass(frozen=True)
class EdgeRef:
    type: str
    src: str
    dst: str
    props: Row

    @property
    def cite(self) -> str | None:
        p = self.props
        return cite(
            p.get("ev_repo"), p.get("ev_path"), p.get("ev_line_start"), p.get("ev_line_end")
        )


@dataclass
class ProjectGraph:
    project: str
    nodes: dict[str, Row] = field(default_factory=dict)
    out: dict[str, list[EdgeRef]] = field(default_factory=lambda: defaultdict(list))
    inc: dict[str, list[EdgeRef]] = field(default_factory=lambda: defaultdict(list))

    @classmethod
    def from_export(cls, project: str, nodes: list[Row], edges: list[Row]) -> ProjectGraph:
        g = cls(project)
        for n in nodes:
            if n.get("kind") in SKIP_KINDS:
                continue
            g.nodes[str(n["id"])] = n
        for e in edges:
            src, dst = str(e["src"]), str(e["dst"])
            if src not in g.nodes or dst not in g.nodes:
                continue
            props = {k: v for k, v in e.items() if k not in ("type", "src", "dst")}
            ref = EdgeRef(str(e["type"]), src, dst, props)
            g.out[src].append(ref)
            g.inc[dst].append(ref)
        return g

    def by_kind(self, *kinds: str) -> list[Row]:
        return sorted(
            (n for n in self.nodes.values() if n.get("kind") in kinds), key=lambda n: str(n["id"])
        )

    def outgoing(self, node_id: str, *types: str) -> list[EdgeRef]:
        return [e for e in self.out.get(node_id, []) if not types or e.type in types]

    def incoming(self, node_id: str, *types: str) -> list[EdgeRef]:
        return [e for e in self.inc.get(node_id, []) if not types or e.type in types]

    def node_cite(self, node_id: str) -> str | None:
        n = self.nodes.get(node_id) or {}
        return cite(n.get("repo"), n.get("path"), n.get("line_start"), n.get("line_end"))

    def name(self, node_id: str) -> str:
        """The node's name; a C# overload shows its parameter types ('T::M(int)') so two
        overloads of one method read differently."""
        n = self.nodes.get(node_id) or {}
        name = str(n.get("name") or node_id)
        sig = n.get("signature")
        if n.get("overloads") and sig and "::" in name:
            return f"{name.rsplit('::', 1)[0]}::{sig}"
        return name

    def repo_roots(self) -> dict[str, str]:
        return {str(n["name"]): str(n["root"]) for n in self.by_kind("Repo") if n.get("root")}

    def file_hashes(self) -> dict[tuple[str, str], str]:
        return {
            (str(n["repo"]), str(n["path"])): str(n["content_hash"])
            for n in self.by_kind("File")
            if n.get("repo") and n.get("path") and n.get("content_hash")
        }

    def is_real(self, node_id: str) -> bool:
        n = self.nodes.get(node_id) or {}
        return n.get("resolved") is not False and bool(n.get("path"))
