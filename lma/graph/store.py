"""Neo4j persistence for IR graphs. One project = one isolated subgraph (project_id on all)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Sequence
from typing import Any, LiteralString

from neo4j import AsyncDriver, AsyncGraphDatabase

from lma.config import Settings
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
        """Full reload of one project (incremental per-file updates come in Week 2)."""
        await self.ensure_schema()
        await self.delete_project(project_id)
        by_kind: dict[NodeKind, list[dict[str, Any]]] = defaultdict(list)
        for n in g.nodes.values():
            by_kind[n.kind].append(node_row(project_id, n))
        for kind, rows in by_kind.items():
            cypher = _q(f"UNWIND $rows AS r CREATE (n:Node:{kind.value}) SET n = r")
            for chunk in _chunks(rows):
                await self.driver.execute_query(cypher, {"rows": chunk})
        by_rel: dict[EdgeKind, list[dict[str, Any]]] = defaultdict(list)
        for e in g.edges.values():
            by_rel[e.kind].append(edge_row(project_id, e))
        for rel, rows in by_rel.items():
            cypher = _q(
                "UNWIND $rows AS r MATCH (a:Node {uid: r.src}) MATCH (b:Node {uid: r.dst}) "
                f"CREATE (a)-[e:{rel.value}]->(b) SET e = r.props"
            )
            for chunk in _chunks(rows):
                await self.driver.execute_query(cypher, {"rows": chunk})
        counts = await self.query(
            "MATCH (n:Node {project_id: $p}) OPTIONAL MATCH (n)-[e]->() "
            "RETURN count(DISTINCT n) AS nodes, count(e) AS edges",
            p=project_id,
        )
        log.info("graph_loaded", project=project_id, **counts[0])
        return {"nodes": int(counts[0]["nodes"]), "edges": int(counts[0]["edges"])}
