"""Checkpointers for the workflow: Postgres (default, durable) or in-memory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from lma.config import Settings, postgres_dsn


@asynccontextmanager
async def open_checkpointer(
    settings: Settings, kind: str | None = None
) -> AsyncIterator[BaseCheckpointSaver[Any]]:
    kind = kind or settings.lma_checkpointer
    if kind == "memory":
        yield InMemorySaver()
        return
    if kind != "postgres":
        raise ValueError(f"unknown checkpointer {kind!r} (postgres | memory)")
    async with AsyncPostgresSaver.from_conn_string(postgres_dsn(settings)) as saver:
        await saver.setup()  # idempotent: creates checkpoint tables on first use
        yield saver
