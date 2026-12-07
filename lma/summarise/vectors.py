"""Vector store for embedded summaries: Postgres + pgvector, table `lma_embeddings`.

One row per (project, node_id, model). `content_hash` is the sha256 of the exact text that
was embedded, so a re-run embeds only rows whose text changed (incremental) and deletes rows
whose node no longer has a document. Rows never cross projects or models: every query
filters on both. The column is an untyped `vector` (any dimension); search is an exact
cosine scan over one project + model (fine for tens of thousands of rows; an HNSW index
needs a fixed dimension per model and is a later step).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

import psycopg
from psycopg.rows import dict_row

from lma.summarise.embed import cosine


@dataclass
class VectorRow:
    project: str
    node_id: str
    model: str
    level: str  # function | file | module | repo | feature
    source: str  # summary (model-written) | facts (deterministic card) | feature (graph node)
    content_hash: str
    repo: str | None
    path: str | None
    line_start: int | None
    line_end: int | None
    text: str
    embedding: list[float]


@dataclass
class Hit:
    row: VectorRow  # embedding is not read back from Postgres (empty list)
    score: float  # cosine similarity, 1 = same direction


class VectorStore(Protocol):
    async def hashes(self, project: str, model: str) -> dict[str, str]: ...
    async def upsert(self, rows: list[VectorRow]) -> None: ...
    async def delete(self, project: str, model: str, node_ids: list[str]) -> None: ...
    async def search(
        self, project: str, model: str, vector: list[float], limit: int,
        level: str | None = None, repo: str | None = None,
    ) -> list[Hit]: ...  # fmt: skip
    async def stats(self, project: str) -> dict[str, dict[str, int]]: ...


class MemoryVectorStore:
    def __init__(self) -> None:
        self.rows: dict[tuple[str, str, str], VectorRow] = {}

    async def hashes(self, project: str, model: str) -> dict[str, str]:
        return {
            n: r.content_hash for (p, n, m), r in self.rows.items() if p == project and m == model
        }

    async def upsert(self, rows: list[VectorRow]) -> None:
        for r in rows:
            self.rows[(r.project, r.node_id, r.model)] = r

    async def delete(self, project: str, model: str, node_ids: list[str]) -> None:
        for n in node_ids:
            self.rows.pop((project, n, model), None)

    async def search(
        self, project: str, model: str, vector: list[float], limit: int,
        level: str | None = None, repo: str | None = None,
    ) -> list[Hit]:  # fmt: skip
        hits = [
            Hit(r, cosine(vector, r.embedding))
            for (p, _, m), r in self.rows.items()
            if p == project and m == model and level in (None, r.level) and repo in (None, r.repo)
        ]
        return sorted(hits, key=lambda h: (-h.score, h.row.node_id))[:limit]

    async def stats(self, project: str) -> dict[str, dict[str, int]]:
        out: dict[str, dict[str, int]] = {}
        for (p, _, m), r in self.rows.items():
            if p == project:
                key = f"{r.level}/{r.source}"
                out.setdefault(m, {})[key] = out.get(m, {}).get(key, 0) + 1
        return out


_DDL = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS lma_embeddings (
    project text NOT NULL, node_id text NOT NULL, model text NOT NULL,
    level text NOT NULL, source text NOT NULL, content_hash text NOT NULL,
    repo text, path text, line_start integer, line_end integer,
    text text NOT NULL, embedding vector NOT NULL,
    updated timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (project, node_id, model)
);
CREATE INDEX IF NOT EXISTS lma_embeddings_project_model ON lma_embeddings (project, model);
"""
_COLS = (
    "project, node_id, model, level, source, content_hash, repo, path, line_start, line_end, text"
)


def _vec(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.7g}" for x in v) + "]"


class PostgresVectorStore:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self._ready = False

    async def _conn(self) -> psycopg.AsyncConnection[dict[str, Any]]:
        conn = await psycopg.AsyncConnection.connect(self.dsn, row_factory=dict_row)
        if not self._ready:
            await conn.execute(_DDL)
            await conn.commit()
            self._ready = True
        return conn

    async def hashes(self, project: str, model: str) -> dict[str, str]:
        async with await self._conn() as conn:
            cur = await conn.execute(
                "SELECT node_id, content_hash FROM lma_embeddings"
                " WHERE project = %s AND model = %s",
                (project, model),
            )
            return {r["node_id"]: r["content_hash"] for r in await cur.fetchall()}

    async def upsert(self, rows: list[VectorRow]) -> None:
        if not rows:
            return
        async with await self._conn() as conn:
            async with conn.cursor() as cur:
                await cur.executemany(
                    f"INSERT INTO lma_embeddings ({_COLS}, embedding, updated) VALUES "  # noqa: S608
                    "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::vector, now()) "
                    "ON CONFLICT (project, node_id, model) DO UPDATE SET level = EXCLUDED.level,"
                    " source = EXCLUDED.source, content_hash = EXCLUDED.content_hash,"
                    " repo = EXCLUDED.repo, path = EXCLUDED.path,"
                    " line_start = EXCLUDED.line_start, line_end = EXCLUDED.line_end,"
                    " text = EXCLUDED.text, embedding = EXCLUDED.embedding, updated = now()",
                    [
                        (r.project, r.node_id, r.model, r.level, r.source, r.content_hash,
                         r.repo, r.path, r.line_start, r.line_end, r.text, _vec(r.embedding))
                        for r in rows
                    ],
                )  # fmt: skip
            await conn.commit()

    async def delete(self, project: str, model: str, node_ids: list[str]) -> None:
        if not node_ids:
            return
        async with await self._conn() as conn:
            await conn.execute(
                "DELETE FROM lma_embeddings WHERE project = %s AND model = %s"
                " AND node_id = ANY(%s)",
                (project, model, node_ids),
            )
            await conn.commit()

    async def search(
        self, project: str, model: str, vector: list[float], limit: int,
        level: str | None = None, repo: str | None = None,
    ) -> list[Hit]:  # fmt: skip
        async with await self._conn() as conn:
            cur = await conn.execute(
                f"SELECT {_COLS}, 1 - (embedding <=> %s::vector) AS score"  # noqa: S608
                " FROM lma_embeddings WHERE project = %s AND model = %s"
                " AND (%s::text IS NULL OR level = %s) AND (%s::text IS NULL OR repo = %s)"
                " ORDER BY embedding <=> %s::vector, node_id LIMIT %s",
                (_vec(vector), project, model, level, level, repo, repo, _vec(vector), limit),
            )
            rows = await cur.fetchall()
        return [
            Hit(VectorRow(**{k: r[k] for k in _COLS.split(", ")}, embedding=[]), float(r["score"]))
            for r in rows
        ]

    async def stats(self, project: str) -> dict[str, dict[str, int]]:
        async with await self._conn() as conn:
            cur = await conn.execute(
                "SELECT model, level || '/' || source AS k, count(*) AS n FROM lma_embeddings"
                " WHERE project = %s GROUP BY 1, 2 ORDER BY 1, 2",
                (project,),
            )
            out: dict[str, dict[str, int]] = {}
            for r in await cur.fetchall():
                out.setdefault(r["model"], {})[r["k"]] = int(r["n"])
            return out

    async def delete_project(self, project: str) -> None:
        """Test cleanup only."""
        async with await self._conn() as conn:
            await conn.execute("DELETE FROM lma_embeddings WHERE project = %s", (project,))
            await conn.commit()
