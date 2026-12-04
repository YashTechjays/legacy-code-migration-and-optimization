"""Headline counts for one built project graph (what `lma ingest` prints)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass

from lma.ir import EdgeKind, IRGraph, NodeKind


@dataclass(frozen=True)
class IngestCounts:
    repos: int
    files: int
    functions: int
    endpoints: int
    tables: int
    cross_repo_http_links: int
    shared_tables: int
    unresolved_edges: int
    views: int = 0
    stored_procs: int = 0
    reports: int = 0

    @property
    def cross_repo_links(self) -> int:
        return self.cross_repo_http_links + self.shared_tables

    def as_dict(self) -> dict[str, int]:
        return {**asdict(self), "cross_repo_links": self.cross_repo_links}


def ingest_counts(g: IRGraph) -> IngestCounts:
    def real(kind: NodeKind) -> int:
        return sum(1 for n in g.by_kind(kind) if n.props.get("resolved") is not False)

    table_repos: dict[str, set[str]] = defaultdict(set)
    http = unresolved = 0
    for e in g.edges.values():
        if e.kind in (EdgeKind.READS, EdgeKind.WRITES):
            src = g.nodes.get(e.src)
            if src is not None and src.repo:
                table_repos[e.dst].add(src.repo)
        elif e.kind == EdgeKind.CALLS_HTTP and e.props.get("cross_repo"):
            http += 1
        elif e.kind == EdgeKind.UNRESOLVED:
            unresolved += 1
    return IngestCounts(
        repos=real(NodeKind.REPO),
        files=real(NodeKind.FILE),
        functions=real(NodeKind.FUNCTION),
        endpoints=real(NodeKind.ENDPOINT),
        tables=real(NodeKind.DB_TABLE),
        cross_repo_http_links=http,
        shared_tables=sum(1 for repos in table_repos.values() if len(repos) > 1),
        unresolved_edges=unresolved,
        views=real(NodeKind.DB_VIEW),
        stored_procs=real(NodeKind.STORED_PROC),
        reports=real(NodeKind.REPORT),
    )
