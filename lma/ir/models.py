"""IR data model: nodes, edges and evidence.

Identity: every node has a `key` that is unique within its kind inside one project
(e.g. Function key "shop-web:place_order"). `uid` = "<Kind>:<key>" is unique within the
project; the graph store prefixes it with the project id so projects never mix.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

PropValue = str | int | float | bool | list[str] | None


class Confidence(StrEnum):
    STATIC = "static"
    RUNTIME = "runtime-confirmed"
    DYNAMIC = "dynamic/low"


class NodeKind(StrEnum):
    PROJECT = "Project"
    REPO = "Repo"
    FILE = "File"
    MODULE = "Module"
    CLASS = "Class"
    FUNCTION = "Function"
    ENDPOINT = "Endpoint"
    DB_TABLE = "DbTable"
    DB_COLUMN = "DbColumn"
    STORED_PROC = "StoredProc"
    DB_VIEW = "DbView"
    REPORT = "Report"
    QUEUE = "Queue"
    CONFIG_KEY = "ConfigKey"
    SCREEN = "Screen"
    FEATURE = "Feature"
    PACKAGE = "Package"


class EdgeKind(StrEnum):
    CONTAINS = "CONTAINS"
    CALLS = "CALLS"
    INCLUDES = "INCLUDES"
    READS = "READS"
    WRITES = "WRITES"
    EXPOSES = "EXPOSES"
    CALLS_HTTP = "CALLS_HTTP"
    PUBLISHES = "PUBLISHES"
    SUBSCRIBES = "SUBSCRIBES"
    USES_CONFIG = "USES_CONFIG"
    RENDERS = "RENDERS"
    BELONGS_TO = "BELONGS_TO"
    UNRESOLVED = "UNRESOLVED"
    DEPENDS_ON = "DEPENDS_ON"
    INFERRED_FK = "INFERRED_FK"
    MIGRATED_TO = "MIGRATED_TO"


def uid(kind: NodeKind, key: str) -> str:
    return f"{kind.value}:{key}"


class Evidence(BaseModel, frozen=True):
    repo: str
    path: str
    line_start: int
    line_end: int
    commit_sha: str | None = None

    def cite(self) -> str:
        """Citation token used in agent answers: [repo/path:Lstart-Lend]."""
        return f"[{self.repo}/{self.path}:L{self.line_start}-L{self.line_end}]"


class Node(BaseModel):
    kind: NodeKind
    key: str
    name: str
    repo: str | None = None
    path: str | None = None
    line_start: int | None = None
    line_end: int | None = None
    content_hash: str | None = None
    commit_sha: str | None = None
    confidence: Confidence = Confidence.STATIC
    props: dict[str, PropValue] = Field(default_factory=dict)

    @property
    def uid(self) -> str:
        return uid(self.kind, self.key)

    def evidence(self) -> Evidence | None:
        if self.repo is None or self.path is None or self.line_start is None:
            return None
        return Evidence(
            repo=self.repo,
            path=self.path,
            line_start=self.line_start,
            line_end=self.line_end or self.line_start,
            commit_sha=self.commit_sha,
        )


class Edge(BaseModel):
    kind: EdgeKind
    src: str  # node uid
    dst: str  # node uid
    confidence: Confidence = Confidence.STATIC
    evidence: Evidence | None = None
    props: dict[str, PropValue] = Field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.kind.value}|{self.src}|{self.dst}"


class IRGraph(BaseModel):
    """Mutable collection of nodes and edges. Merges duplicates deterministically."""

    nodes: dict[str, Node] = Field(default_factory=dict)
    edges: dict[str, Edge] = Field(default_factory=dict)

    def add_node(self, node: Node) -> Node:
        existing = self.nodes.get(node.uid)
        if existing is None:
            self.nodes[node.uid] = node
            return node
        # First writer keeps location; later writers may only add missing props. A placeholder
        # with no location (e.g. a stored proc seen first in a PHP `CALL`) takes the location
        # of the definition that arrives later.
        if existing.path is None and node.path is not None:
            for attr in ("repo", "path", "line_start", "line_end", "content_hash", "commit_sha"):
                if getattr(existing, attr) is None:
                    setattr(existing, attr, getattr(node, attr))
        for k, v in node.props.items():
            existing.props.setdefault(k, v)
        return existing

    def add_edge(self, edge: Edge) -> Edge:
        existing = self.edges.get(edge.key)
        if existing is None:
            edge.props.setdefault("count", 1)
            self.edges[edge.key] = edge
            return edge
        count = existing.props.get("count", 1)
        existing.props["count"] = (count if isinstance(count, int) else 1) + 1
        # Keep the strongest confidence seen for the same relationship.
        if edge.confidence == Confidence.STATIC:
            existing.confidence = Confidence.STATIC
        return existing

    def merge(self, other: IRGraph) -> None:
        for n in other.nodes.values():
            self.add_node(n)
        for e in other.edges.values():
            self.add_edge(e)

    def by_kind(self, kind: NodeKind) -> list[Node]:
        return [n for n in self.nodes.values() if n.kind == kind]

    def edges_of(self, kind: EdgeKind) -> list[Edge]:
        return [e for e in self.edges.values() if e.kind == kind]
