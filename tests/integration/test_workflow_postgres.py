"""Workflow on real Neo4j (deterministic nodes) with the Postgres checkpointer."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest

from lma.agents.trace import RunTrace
from lma.agents.workflow import WorkflowDeps, build_workflow, run_question
from lma.agents.workflow.checkpoint import open_checkpointer
from lma.config import get_settings
from lma.graph.store import GraphStore
from lma.mcp_server.tools import GraphTools
from tests.unit.test_workflow import GOOD, FakeWorker

pytestmark = pytest.mark.integration


async def test_workflow_checkpoints_to_postgres(tmp_path: Path) -> None:
    s = get_settings()
    store = GraphStore.from_settings(s)
    try:
        worker = FakeWorker([GOOD])
        deps = WorkflowDeps(GraphTools(store, "demo"), RunTrace(tmp_path, None),
                            lambda node: worker if node == "answerer" else None)  # type: ignore[arg-type,return-value]  # fmt: skip
        async with open_checkpointer(s, "postgres") as saver:
            app = build_workflow(deps, saver)
            tid = f"it-{uuid.uuid4().hex[:8]}"
            out = await run_question(app, "What touches the orders table, across all repos?",
                                     project="demo", thread_id=tid)  # fmt: skip
            assert out["path"] == ["planner", "cartographer", "contract", "answerer"]
            briefing = "\n".join(ln for b in out["briefing"] for ln in b["lines"])
            assert "billing-api" in briefing and "UNRESOLVED" in briefing
            snap = await app.aget_state({"configurable": {"thread_id": tid}})
            assert snap.values["accepted"] is True
    finally:
        await store.close()
