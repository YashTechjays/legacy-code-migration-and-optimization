"""The job table: one row per (project, repo, unit), the unit of recovery.

Postgres in real runs (`lma_migration_units`, created on first use), in memory for tests.
A crash costs at most one unit: on restart, a unit left `in-progress` is reset (its
worktree is recreated from the migration branch) and run again; finished units are
skipped. Writes are idempotent upserts.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

import psycopg
from psycopg.rows import dict_row

STATUSES = (
    "pending",
    "in-progress",
    "gated",  # waits for a person (Web Forms, server WCF, Remoting, COM, binary-only)
    "blocked",  # a dependency is not migrated
    "failed",  # retry cap reached or no progress; goes to a person
    "compiles",  # rung 1 passed; no test covers it (never called verified)
    "needs-review",  # builds and tests pass, but a guard fired (tests changed, methods lost)
    "verified",  # rungs 1 and 2 ran and passed, guards clean
)
FINISHED = ("compiles", "needs-review", "verified")


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class Job:
    project: str
    repo: str
    unit: str
    name: str
    status: str = "pending"
    attempts: int = 0
    branch: str | None = None
    commit: str | None = None
    evidence: str | None = None  # path of the evidence report
    detail: str = ""
    approved_by: str | None = None
    cost_usd: float = 0.0
    updated: str = field(default_factory=now)
    data: dict[str, Any] = field(default_factory=dict)


class JobStore(Protocol):
    async def get(self, project: str, repo: str, unit: str) -> Job | None: ...
    async def put(self, job: Job) -> None: ...
    async def list(self, project: str, repo: str | None = None) -> list[Job]: ...


class MemoryJobStore:
    def __init__(self) -> None:
        self.rows: dict[tuple[str, str, str], Job] = {}

    async def get(self, project: str, repo: str, unit: str) -> Job | None:
        j = self.rows.get((project, repo, unit))
        return Job(**asdict(j)) if j else None

    async def put(self, job: Job) -> None:
        if job.status not in STATUSES:
            raise ValueError(f"unknown status {job.status!r}")
        job.updated = now()
        self.rows[(job.project, job.repo, job.unit)] = Job(**asdict(job))

    async def list(self, project: str, repo: str | None = None) -> list[Job]:
        return [
            Job(**asdict(j))
            for (p, r, _), j in sorted(self.rows.items())
            if p == project and (repo is None or r == repo)
        ]

    async def delete_project(self, project: str) -> None:
        for k in [k for k in self.rows if k[0] == project]:
            del self.rows[k]


_DDL = """
CREATE TABLE IF NOT EXISTS lma_migration_units (
    project text NOT NULL, repo text NOT NULL, unit text NOT NULL, name text NOT NULL,
    status text NOT NULL, attempts int NOT NULL DEFAULT 0, branch text, commit text,
    evidence text, detail text NOT NULL DEFAULT '', approved_by text,
    cost_usd double precision NOT NULL DEFAULT 0, updated text NOT NULL,
    data jsonb NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (project, repo, unit)
)
"""
_COLS = (
    "project",
    "repo",
    "unit",
    "name",
    "status",
    "attempts",
    "branch",
    "commit",
    "evidence",
    "detail",
    "approved_by",
    "cost_usd",
    "updated",
    "data",
)


class PostgresJobStore:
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

    async def get(self, project: str, repo: str, unit: str) -> Job | None:
        async with await self._conn() as conn:
            cur = await conn.execute(
                "SELECT * FROM lma_migration_units WHERE project=%s AND repo=%s AND unit=%s",
                (project, repo, unit),
            )
            row = await cur.fetchone()
        return _job(row) if row else None

    async def put(self, job: Job) -> None:
        if job.status not in STATUSES:
            raise ValueError(f"unknown status {job.status!r}")
        job.updated = now()
        vals = [getattr(job, c) for c in _COLS]
        vals[-1] = json.dumps(job.data, default=str)
        async with await self._conn() as conn:
            await conn.execute(
                "INSERT INTO lma_migration_units (project, repo, unit, name, status, attempts,"
                " branch, commit, evidence, detail, approved_by, cost_usd, updated, data)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb)"
                " ON CONFLICT (project, repo, unit) DO UPDATE SET name=EXCLUDED.name,"
                " status=EXCLUDED.status, attempts=EXCLUDED.attempts, branch=EXCLUDED.branch,"
                " commit=EXCLUDED.commit, evidence=EXCLUDED.evidence, detail=EXCLUDED.detail,"
                " approved_by=EXCLUDED.approved_by, cost_usd=EXCLUDED.cost_usd,"
                " updated=EXCLUDED.updated, data=EXCLUDED.data",
                vals,
            )
            await conn.commit()

    async def list(self, project: str, repo: str | None = None) -> list[Job]:
        async with await self._conn() as conn:
            if repo is None:
                cur = await conn.execute(
                    "SELECT * FROM lma_migration_units WHERE project=%s ORDER BY repo, unit",
                    (project,),
                )
            else:
                cur = await conn.execute(
                    "SELECT * FROM lma_migration_units WHERE project=%s AND repo=%s ORDER BY unit",
                    (project, repo),
                )
            rows = await cur.fetchall()
        return [_job(r) for r in rows]

    async def delete_project(self, project: str) -> None:
        async with await self._conn() as conn:
            await conn.execute("DELETE FROM lma_migration_units WHERE project=%s", (project,))
            await conn.commit()


def _job(row: dict[str, Any]) -> Job:
    return Job(**{c: row[c] for c in _COLS})
