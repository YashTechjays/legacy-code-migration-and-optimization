"""Knowledge-graph view for the demo page: nodes, edges, and what an answer cited.

Read-only Cypher. Small projects (the demo) come back whole; large ones (osCommerce has
7,000+ nodes) come back as the part an answer touched: the cited nodes and edges plus their
direct neighbours.

"Hit" = cited by the answer. An edge is hit when its evidence line overlaps a citation (the
answer's `[shop-web/checkout.php:L12]` is the WRITES edge place_order -> orders). A node is
hit when it is the tightest node in the cited file that contains the cited lines, or an end
of a hit edge.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from lma.agents.citations import CITE
from lma.graph.store import GraphStore

# Shown as boxes. Files, columns, classes, repos and the project are structure, not flow.
KINDS = ["Endpoint", "Function", "Report", "StoredProc", "DbView", "DbTable", "ConfigKey"]
# Shown as arrows (CONTAINS and file-level INCLUDES are left out).
EDGES = ["CALLS", "CALLS_HTTP", "READS", "WRITES", "UNRESOLVED", "EXPOSES", "DEPENDS_ON",
         "USES_CONFIG"]  # fmt: skip
MAX_FULL = 250  # draw the whole project up to this many nodes
MAX_FOCUS = 160  # otherwise, at most this many nodes around the answer
PRECISE_LINES = 3  # a citation this short points at specific edges


Rows = list[dict[str, Any]]


@dataclass(frozen=True)
class Cite:
    repo: str
    path: str
    a: int
    b: int


def parse_cites(text: str) -> list[Cite]:
    out = []
    for m in CITE.finditer(text or ""):
        a = int(m.group(3))
        out.append(Cite(m.group(1), m.group(2), a, int(m.group(4) or a)))
    return out


def _overlaps(a1: Any, b1: Any, a2: int, b2: int) -> bool:
    if a1 is None:
        return False
    return int(a1) <= b2 and a2 <= int(b1 if b1 is not None else a1)


def mark_hits(nodes: Rows, edges: Rows, cites: list[Cite]) -> None:
    """Set `hit` on the nodes and edges the citations point at (in place).

    Only a precise citation (a few lines) marks edges: `checkout.php:L12` is the WRITES edge
    on line 12, but `checkout.php:L1-L29` cites the whole function, not every edge in it.
    Every citation marks the tightest node(s) in that file whose span contains it.
    """
    by_file: dict[tuple[str, str], Rows] = {}
    for n in nodes:
        n["hit"] = False
        if n.get("repo") and n.get("path"):
            by_file.setdefault((n["repo"], n["path"]), []).append(n)
    precise = [c for c in cites if c.b - c.a < PRECISE_LINES]
    for e in edges:
        e["hit"] = any(e.get("ev_repo") == c.repo and e.get("ev_path") == c.path
                       and _overlaps(e.get("ev_a"), e.get("ev_b"), c.a, c.b)
                       for c in precise)  # fmt: skip
    ids = {n["id"]: n for n in nodes}
    for c in cites:
        inside = [n for n in by_file.get((c.repo, c.path), [])
                  if n.get("a") is not None and int(n["a"]) <= c.a
                  and c.b <= int(n.get("b") or n["a"])]  # fmt: skip
        if inside:  # the tightest span wins: place_order, not the whole checkout.php#main
            span = min(_span(n) for n in inside)
            for n in inside:
                if _span(n) == span:
                    n["hit"] = True
    for e in edges:
        if e["hit"]:
            for end in (e["src"], e["dst"]):
                if end in ids:
                    ids[end]["hit"] = True


def _span(n: dict[str, Any]) -> int:
    return int(n.get("b") or n["a"]) - int(n["a"])


def _visited(n: dict[str, Any], node_ids: list[str], tables: list[str]) -> bool:
    """A node a tool call asked for by id (get_neighbourhood) or by table name."""
    return n["id"] in node_ids or (n["kind"] == "DbTable" and n["name"] in tables)


_NODE_COLS = (
    "n.id AS id, n.kind AS kind, n.name AS name, n.repo AS repo, n.path AS path, "
    "n.line_start AS a, n.line_end AS b, n.is_file_main AS main, n.confidence AS conf, "
    "n.method AS method, n.title AS title"
)
_EDGE_COLS = (
    "a.id AS src, type(e) AS type, b.id AS dst, e.ev_repo AS ev_repo, e.ev_path AS ev_path, "
    "e.ev_line_start AS ev_a, e.ev_line_end AS ev_b, e.reason AS reason, e.url AS url, "
    "e.method AS method, e.confidence AS conf"
)


async def _count(store: GraphStore, project: str) -> dict[str, int]:
    rows = await store.query(
        "MATCH (n:Node {project_id: $p}) WHERE n.kind IN $k RETURN n.kind AS kind, count(*) AS c",
        p=project, k=KINDS,
    )  # fmt: skip
    return {r["kind"]: r["c"] for r in rows}


async def _full(store: GraphStore, project: str) -> tuple[Rows, Rows]:
    nodes = await store.query(
        "MATCH (n:Node {project_id: $p}) WHERE n.kind IN $k RETURN " + _NODE_COLS,
        p=project, k=KINDS,
    )  # fmt: skip
    edges = await store.query(
        "MATCH (a:Node {project_id: $p})-[e]->(b:Node) WHERE type(e) IN $t "
        "AND a.kind IN $k AND b.kind IN $k RETURN " + _EDGE_COLS,
        p=project, t=EDGES, k=KINDS,
    )  # fmt: skip
    return nodes, edges


async def _focus(store: GraphStore, project: str, cites: list[Cite], node_ids: list[str],
                 tables: list[str]) -> tuple[Rows, Rows]:  # fmt: skip
    """Cited nodes and edges, the nodes the tools visited, and their direct neighbours."""
    repos = sorted({c.repo for c in cites})
    paths = sorted({c.path for c in cites})
    seeds = await store.query(
        "MATCH (n:Node {project_id: $p}) WHERE n.kind IN $k AND ((n.repo IN $r AND n.path IN $f) "
        "OR n.id IN $ids OR (n.kind = 'DbTable' AND n.name IN $tables)) RETURN " + _NODE_COLS,
        p=project, k=KINDS, r=repos, f=paths, ids=node_ids, tables=tables,
    )  # fmt: skip
    cited_edges = await store.query(
        "MATCH (a:Node {project_id: $p})-[e]->(b:Node) WHERE type(e) IN $t AND a.kind IN $k "
        "AND b.kind IN $k AND e.ev_repo IN $r AND e.ev_path IN $f RETURN " + _EDGE_COLS,
        p=project, t=EDGES, k=KINDS, r=repos, f=paths,
    )  # fmt: skip
    # keep only the seeds that matter: cited lines, visited nodes, both ends of cited edges
    probe, probe_edges = [dict(n) for n in seeds], [dict(e) for e in cited_edges]
    mark_hits(probe, probe_edges, cites)
    keep = {n["id"] for n in probe if n["hit"] or _visited(n, node_ids, tables)}
    keep |= {end for e in probe_edges if e["hit"] for end in (e["src"], e["dst"])}
    keep_list = sorted(keep)[:MAX_FOCUS]
    around = await store.query(
        "MATCH (a:Node {project_id: $p})-[e]-(b:Node) WHERE a.id IN $ids AND type(e) IN $t "
        "AND b.kind IN $k RETURN DISTINCT b.id AS id LIMIT $lim",
        p=project, ids=keep_list, t=EDGES, k=KINDS, lim=max(0, MAX_FOCUS - len(keep_list)),
    )  # fmt: skip
    ids = keep_list + [r["id"] for r in around if r["id"] not in keep]
    nodes = await store.query(
        "MATCH (n:Node {project_id: $p}) WHERE n.id IN $ids RETURN " + _NODE_COLS,
        p=project, ids=ids,
    )  # fmt: skip
    edges = await store.query(
        "MATCH (a:Node {project_id: $p})-[e]->(b:Node) WHERE a.id IN $ids AND b.id IN $ids "
        "AND type(e) IN $t RETURN " + _EDGE_COLS,
        p=project, ids=ids, t=EDGES,
    )  # fmt: skip
    return nodes, edges


async def graph_payload(store: GraphStore, project: str, text: str = "",
                        node_ids: list[str] | None = None,
                        tables: list[str] | None = None) -> dict[str, Any]:  # fmt: skip
    counts = await _count(store, project)
    total = sum(counts.values())
    cites = parse_cites(text)
    node_ids, tables = node_ids or [], tables or []
    if total <= MAX_FULL:
        nodes, edges = await _full(store, project)
        mode = "full"
    elif cites or node_ids or tables:
        nodes, edges = await _focus(store, project, cites, node_ids, tables)
        mode = "focus"
    else:
        return {"mode": "too_big", "counts": counts, "total": total, "nodes": [], "edges": []}
    nodes, edges = [dict(n) for n in nodes], [dict(e) for e in edges]
    mark_hits(nodes, edges, cites)
    for n in nodes:
        n["visited"] = _visited(n, node_ids, tables)
    return {"mode": mode, "counts": counts, "total": total, "nodes": nodes, "edges": edges,
            "cites": len(cites)}  # fmt: skip
