"""Neo4j persistence for IR graphs. One project = one isolated subgraph (project_id on all)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Sequence
from typing import Any, LiteralString

from neo4j import AsyncDriver, AsyncGraphDatabase

from lma.config import Settings
from lma.graph.sync import HASH, plan_sync, stamped
from lma.ir import Edge, EdgeKind, IRGraph, Node, NodeKind
from lma.log import get_logger

log = get_logger(__name__)
BATCH = 2000

SCHEMA: list[LiteralString] = [
    "CREATE CONSTRAINT node_uid IF NOT EXISTS FOR (n:Node) REQUIRE n.uid IS UNIQUE",
    "CREATE INDEX node_project_id IF NOT EXISTS FOR (n:Node) ON (n.project_id, n.id)",
    "CREATE INDEX node_project_kind IF NOT EXISTS FOR (n:Node) ON (n.project_id, n.kind)",
    "CREATE INDEX node_project_name IF NOT EXISTS FOR (n:Node) ON (n.project_id, n.name)",
]


def _q(text: str) -> LiteralString:
    """Queries are assembled only from NodeKind/EdgeKind enum values (never user input)."""
    return text  # mypy treats LiteralString as str; safety comes from the enum-only inputs


def node_row(project_id: str, n: Node) -> dict[str, Any]:
    props: dict[str, Any] = {k: v for k, v in n.props.items() if v is not None}
    props.update(
        {
            "uid": f"{project_id}|{n.uid}",
            "id": n.uid,
            "project_id": project_id,
            "kind": n.kind.value,
            "key": n.key,
            "name": n.name,
            "confidence": n.confidence.value,
        }
    )
    for attr in ("repo", "path", "line_start", "line_end", "content_hash", "commit_sha"):
        value = getattr(n, attr)
        if value is not None:
            props[attr] = value
    return props


def edge_row(project_id: str, e: Edge) -> dict[str, Any]:
    props: dict[str, Any] = {k: v for k, v in e.props.items() if v is not None}
    props["project_id"] = project_id
    props["confidence"] = e.confidence.value
    if e.evidence is not None:
        props.update(
            {
                "ev_repo": e.evidence.repo,
                "ev_path": e.evidence.path,
                "ev_line_start": e.evidence.line_start,
                "ev_line_end": e.evidence.line_end,
            }
        )
    return {"src": f"{project_id}|{e.src}", "dst": f"{project_id}|{e.dst}", "props": props}


def _chunks(
    rows: Sequence[dict[str, Any]], size: int = BATCH
) -> Iterator[Sequence[dict[str, Any]]]:
    for i in range(0, len(rows), size):
        yield rows[i : i + size]


class GraphStore:
    def __init__(self, driver: AsyncDriver) -> None:
        self.driver = driver

    @classmethod
    def from_settings(cls, s: Settings) -> GraphStore:
        driver = AsyncGraphDatabase.driver(
            s.neo4j_uri, auth=(s.neo4j_user, s.neo4j_password.get_secret_value())
        )
        return cls(driver)

    async def close(self) -> None:
        await self.driver.close()

    async def check(self) -> None:
        """Fail fast (ServiceUnavailable) instead of the driver's ~30 s of retries."""
        await self.driver.verify_connectivity()

    async def query(self, cypher: LiteralString, **params: Any) -> list[dict[str, Any]]:
        result = await self.driver.execute_query(cypher, params, routing_="r")
        return [r.data() for r in result.records]

    async def ensure_schema(self) -> None:
        for stmt in SCHEMA:
            await self.driver.execute_query(stmt)

    async def delete_project(self, project_id: str) -> None:
        async with self.driver.session() as session:
            result = await session.run(
                "MATCH (n:Node {project_id: $p}) "
                "CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 5000 ROWS",
                p=project_id,
            )
            await result.consume()

    async def replace_project(self, project_id: str, g: IRGraph) -> dict[str, int]:
        """Full reload of one project: everything is deleted and written again, including
        what other commands added (Feature nodes, verdicts). `sync_project` is the
        incremental way."""
        await self.ensure_schema()
        await self.delete_project(project_id)
        by_kind: dict[NodeKind, list[dict[str, Any]]] = defaultdict(list)
        for n in g.nodes.values():
            by_kind[n.kind].append(stamped(node_row(project_id, n)))
        for kind, rows in by_kind.items():
            cypher = _q(f"UNWIND $rows AS r CREATE (n:Node:{kind.value}) SET n = r")
            for chunk in _chunks(rows):
                await self.driver.execute_query(cypher, {"rows": chunk})
        by_rel: dict[EdgeKind, list[dict[str, Any]]] = defaultdict(list)
        for e in g.edges.values():
            row = edge_row(project_id, e)
            by_rel[e.kind].append({**row, "props": stamped(row["props"])})
        for rel, rows in by_rel.items():
            cypher = _q(
                "UNWIND $rows AS r MATCH (a:Node {uid: r.src}) MATCH (b:Node {uid: r.dst}) "
                f"CREATE (a)-[e:{rel.value}]->(b) SET e = r.props"
            )
            for chunk in _chunks(rows):
                await self.driver.execute_query(cypher, {"rows": chunk})
        counts = await self._counts(project_id)
        log.info("graph_loaded", project=project_id, **counts)
        return counts

    async def _counts(self, project_id: str) -> dict[str, int]:
        counts = await self.query(
            "MATCH (n:Node {project_id: $p}) OPTIONAL MATCH (n)-[e]->() "
            "RETURN count(DISTINCT n) AS nodes, count(e) AS edges",
            p=project_id,
        )
        return {"nodes": int(counts[0]["nodes"]), "edges": int(counts[0]["edges"])}

    async def sync_project(self, project_id: str, g: IRGraph) -> dict[str, Any]:
        """Incremental update: write only the nodes and edges that changed since the last
        ingest (lma/graph/sync.py). Unchanged ones keep what other commands put on them.
        A project that is not in Neo4j yet, or was loaded before hashes were written, gets
        a full load. Returns node / edge counts plus `sync` (what was written)."""
        await self.ensure_schema()
        rows = await self.query(
            "MATCH (n:Node {project_id: $p}) RETURN n.uid AS uid, n.ingest_hash AS hash, "
            "n.kind AS kind, n.repo AS repo, n.path AS path",
            p=project_id,
        )
        if not any(r["hash"] for r in rows):
            counts = await self.replace_project(project_id, g)
            return {**counts, "sync": {"mode": "full", "reason": "first load with hashes"}}
        stored_nodes = {str(r["uid"]): dict(r) for r in rows}
        erows = await self.query(
            "MATCH (a:Node {project_id: $p})-[e]->(b:Node) "
            "RETURN a.uid AS src, type(e) AS type, b.uid AS dst, e.ingest_hash AS hash",
            p=project_id,
        )
        stored_edges = {(str(r["src"]), str(r["type"]), str(r["dst"])): r["hash"] for r in erows}
        plan = plan_sync(
            [node_row(project_id, n) for n in g.nodes.values()],
            [(e.kind.value, edge_row(project_id, e)) for e in g.edges.values()],
            stored_nodes,
            stored_edges,
        )
        run = self.driver.execute_query
        for rel, drows in plan.delete_edges.items():
            cypher = _q(
                f"UNWIND $rows AS r MATCH (a:Node {{uid: r.src}})-[e:{EdgeKind(rel).value}]->"
                f"(b:Node {{uid: r.dst}}) WHERE e.{HASH} IS NOT NULL DELETE e"
            )
            for chunk in _chunks(drows):
                await run(cypher, {"rows": list(chunk)})
        for chunk in _chunks([{"uid": u} for u in plan.delete_nodes]):
            await run("UNWIND $rows AS r MATCH (n:Node {uid: r.uid}) DETACH DELETE n",
                      {"rows": list(chunk)})  # fmt: skip
        for kind, nrows in plan.create_nodes.items():
            cypher = _q(f"UNWIND $rows AS r CREATE (n:Node:{NodeKind(kind).value}) SET n = r")
            for chunk in _chunks(nrows):
                await run(cypher, {"rows": list(chunk)})
        for chunk in _chunks(plan.update_nodes):
            await run("UNWIND $rows AS r MATCH (n:Node {uid: r.uid}) SET n = r",
                      {"rows": list(chunk)})  # fmt: skip
        for rel, wrows in plan.write_edges.items():
            cypher = _q(
                "UNWIND $rows AS r MATCH (a:Node {uid: r.src}) MATCH (b:Node {uid: r.dst}) "
                f"MERGE (a)-[e:{EdgeKind(rel).value}]->(b) SET e = r.props"
            )
            for chunk in _chunks(wrows):
                await run(cypher, {"rows": list(chunk)})
        counts = await self._counts(project_id)
        stats = {"mode": "incremental", **plan.stats}
        log.info("graph_synced", project=project_id, **counts,
                 **{k: v for k, v in stats.items() if k != "files_changed"})  # fmt: skip
        return {**counts, "sync": stats}

    async def set_node_props(self, project_id: str, rows: list[dict[str, Any]]) -> int:
        """rows: {id, props}. Adds/overwrites those properties; returns nodes matched."""
        n = 0
        for chunk in _chunks(rows):
            result = await self.driver.execute_query(  # a write: not query(), which reads
                "UNWIND $rows AS r MATCH (n:Node {uid: $p + '|' + r.id}) SET n += r.props "
                "RETURN count(n) AS c",
                {"p": project_id, "rows": list(chunk)},
            )
            n += int(result.records[0]["c"]) if result.records else 0
        return n

    async def set_edge_props(self, project_id: str, kind: EdgeKind,
                             rows: list[dict[str, Any]]) -> int:  # fmt: skip
        """rows: {src, dst, props} (node ids). Returns edges matched."""
        cypher = _q(
            "UNWIND $rows AS r MATCH (a:Node {uid: $p + '|' + r.src})"
            f"-[e:{kind.value}]->(b:Node {{uid: $p + '|' + r.dst}}) SET e += r.props "
            "RETURN count(e) AS c"
        )
        n = 0
        for chunk in _chunks(rows):
            result = await self.driver.execute_query(cypher, {"p": project_id, "rows": list(chunk)})
            n += int(result.records[0]["c"]) if result.records else 0
        return n

    async def merge_edges(self, project_id: str, kind: EdgeKind,
                          rows: list[dict[str, Any]]) -> int:  # fmt: skip
        """rows: {src, dst, props} (node ids). Creates the edge if missing, else adds the
        properties; never deletes. Returns edges written (both nodes must exist)."""
        cypher = _q(
            "UNWIND $rows AS r MATCH (a:Node {uid: $p + '|' + r.src}) "
            "MATCH (b:Node {uid: $p + '|' + r.dst}) "
            f"MERGE (a)-[e:{kind.value}]->(b) ON CREATE SET e = r.props ON MATCH SET e += r.props "
            "RETURN count(e) AS c"
        )
        n = 0
        for chunk in _chunks(rows):
            result = await self.driver.execute_query(cypher, {"p": project_id, "rows": list(chunk)})
            n += int(result.records[0]["c"]) if result.records else 0
        return n

    async def export_project(self, project_id: str) -> tuple[list[dict[str, Any]],
                                                             list[dict[str, Any]]]:  # fmt: skip
        """Every node (id + properties) and edge (type, src id, dst id + properties)."""
        nodes = await self.query(
            "MATCH (n:Node {project_id: $p}) RETURN n.id AS id, properties(n) AS props",
            p=project_id,
        )
        edges = await self.query(
            "MATCH (a:Node {project_id: $p})-[e]->(b:Node) "
            "RETURN a.id AS src, type(e) AS type, b.id AS dst, properties(e) AS props",
            p=project_id,
        )
        return ([{**r["props"], "id": r["id"]} for r in nodes],
                [{**r["props"], "type": r["type"], "src": r["src"], "dst": r["dst"]}
                 for r in edges])  # fmt: skip
