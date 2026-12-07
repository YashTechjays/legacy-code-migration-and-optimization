"""Summary cache (Postgres) and the per-node index of current summaries.

- `lma_summary_cache`: one row per cache key. key = sha256(project | prompt version | model |
  input digest); the input digest covers the node's content_hash, its location, the graph
  facts and the child summaries the model is shown. Unchanged code and graph = same key =
  no model call. The project is part of the key: summaries never cross projects.
- `lma_summaries`: (project, node_id) -> the cache key of its current summary, so the MCP
  tool can answer `get_summary` without knowing the model or prompt version.

Embeddings: not stored. pgvector is available, but there is no embedding model here (no
key, no local model), so nothing is embedded rather than something made up.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Protocol

import psycopg
from psycopg.rows import dict_row


def cache_key(project: str, prompt_version: str, model: str, digest: str) -> str:
    return hashlib.sha256(f"{project}|{prompt_version}|{model}|{digest}".encode()).hexdigest()


def digest(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


@dataclass
class Entry:
    key: str
    project: str
    node_id: str
    level: str
    model: str
    prompt_version: str
    content_hash: str | None
    data: dict[str, Any] = field(default_factory=dict)
    cost_usd: float | None = None


class SummaryStore(Protocol):
    async def get(self, key: str) -> Entry | None: ...
    async def put(self, entry: Entry) -> None: ...
    async def set_current(self, project: str, node_id: str, key: str, level: str) -> None: ...
    async def current(self, project: str, node_id: str) -> Entry | None: ...
    async def list_current(self, project: str, level: str | None = None) -> list[Entry]: ...


class MemorySummaryStore:
    def __init__(self) -> None:
        self.rows: dict[str, Entry] = {}
        self.index: dict[tuple[str, str], str] = {}

    async def get(self, key: str) -> Entry | None:
        return self.rows.get(key)

    async def put(self, entry: Entry) -> None:
        self.rows[entry.key] = entry

    async def set_current(self, project: str, node_id: str, key: str, level: str) -> None:
        self.index[(project, node_id)] = key

    async def current(self, project: str, node_id: str) -> Entry | None:
        key = self.index.get((project, node_id))
        return self.rows.get(key) if key else None

    async def list_current(self, project: str, level: str | None = None) -> list[Entry]:
        out = [self.rows[k] for (p, _), k in sorted(self.index.items()) if p == project]
        return [e for e in out if level is None or e.level == level]


_DDL = """
CREATE TABLE IF NOT EXISTS lma_summary_cache (
    cache_key text PRIMARY KEY, project text NOT NULL, node_id text NOT NULL,
    level text NOT NULL, model text NOT NULL, prompt_version text NOT NULL,
    content_hash text, data jsonb NOT NULL, cost_usd double precision,
    created timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS lma_summaries (
    project text NOT NULL, node_id text NOT NULL, level text NOT NULL,
    cache_key text NOT NULL, updated timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (project, node_id)
);
"""
_SELECT = (
    "SELECT c.cache_key, c.project, c.node_id, c.level, c.model, c.prompt_version, "
    "c.content_hash, c.data, c.cost_usd FROM lma_summary_cache c"
)


def _entry(row: dict[str, Any]) -> Entry:
    data = row["data"]
    return Entry(
        key=row["cache_key"],
        project=row["project"],
        node_id=row["node_id"],
        level=row["level"],
        model=row["model"],
        prompt_version=row["prompt_version"],
        content_hash=row["content_hash"],
        data=data if isinstance(data, dict) else json.loads(data),
        cost_usd=row["cost_usd"],
    )


class PostgresSummaryStore:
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

    async def get(self, key: str) -> Entry | None:
        async with await self._conn() as conn:
            cur = await conn.execute(_SELECT + " WHERE c.cache_key = %s", (key,))
            row = await cur.fetchone()
        return _entry(row) if row else None

    async def put(self, entry: Entry) -> None:
        async with await self._conn() as conn:
            await conn.execute(
                "INSERT INTO lma_summary_cache (cache_key, project, node_id, level, model,"
                " prompt_version, content_hash, data, cost_usd)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s)"
                " ON CONFLICT (cache_key) DO UPDATE SET data = EXCLUDED.data,"
                " cost_usd = EXCLUDED.cost_usd",
                (
                    entry.key,
                    entry.project,
                    entry.node_id,
                    entry.level,
                    entry.model,
                    entry.prompt_version,
                    entry.content_hash,
                    json.dumps(entry.data, default=str),
                    entry.cost_usd,
                ),
            )
            await conn.commit()

    async def set_current(self, project: str, node_id: str, key: str, level: str) -> None:
        async with await self._conn() as conn:
            await conn.execute(
                "INSERT INTO lma_summaries (project, node_id, level, cache_key, updated)"
                " VALUES (%s,%s,%s,%s, now()) ON CONFLICT (project, node_id) DO UPDATE"
                " SET cache_key = EXCLUDED.cache_key, level = EXCLUDED.level, updated = now()",
                (project, node_id, level, key),
            )
            await conn.commit()

    async def current(self, project: str, node_id: str) -> Entry | None:
        async with await self._conn() as conn:
            cur = await conn.execute(
                _SELECT + " JOIN lma_summaries s ON s.cache_key = c.cache_key"
                " WHERE s.project = %s AND s.node_id = %s",
                (project, node_id),
            )
            row = await cur.fetchone()
        return _entry(row) if row else None

    async def list_current(self, project: str, level: str | None = None) -> list[Entry]:
        async with await self._conn() as conn:
            cur = await conn.execute(
                _SELECT + " JOIN lma_summaries s ON s.cache_key = c.cache_key"
                " WHERE s.project = %s AND (%s::text IS NULL OR s.level = %s)"
                " ORDER BY s.node_id",
                (project, level, level),
            )
            rows = await cur.fetchall()
        return [_entry(r) for r in rows]

    async def delete_project(self, project: str) -> None:
        """Test cleanup only."""
        async with await self._conn() as conn:
            await conn.execute("DELETE FROM lma_summaries WHERE project = %s", (project,))
            await conn.execute("DELETE FROM lma_summary_cache WHERE project = %s", (project,))
            await conn.commit()
