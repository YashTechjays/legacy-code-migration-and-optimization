"""LangGraph workflow for Mode A: one node per step of the unit queue, a human gate as an
interrupt, Postgres checkpoints.

    START -> pick -> (gate) -> migrate -> pick -> ... -> END

- `pick` takes the next unit in dependency order (leaves first).
- `gate` runs only for a unit triage marked for a person (Web Forms, server WCF, Remoting,
  COM, binary-only): `interrupt()` pauses the run until a person answers (approver name or
  False). Without an answer the unit stays `gated`, the run goes on.
- `migrate` runs lma/migrate/loop.py for the unit. State is JSON only (unit ids and
  statuses); the job table is the durable record, so a resumed thread re-runs at most
  the unit that was in progress.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, interrupt

from lma.migrate.loop import Migrator


class MigrateState(TypedDict, total=False):
    project: str
    queue: list[str]  # unit ids still to visit
    current: str | None
    statuses: dict[str, str]
    approvals: dict[str, str]  # unit id -> approver
    interactive: bool


def build_migrate_workflow(
    mig: Migrator, checkpointer: BaseCheckpointSaver[Any] | None = None
) -> CompiledStateGraph[MigrateState]:
    def pick(state: MigrateState) -> dict[str, Any]:
        queue = list(state.get("queue", []))
        return {"current": queue.pop(0) if queue else None, "queue": queue}

    def after_pick(state: MigrateState) -> str:
        cur = state.get("current")
        if cur is None:
            return END
        return "gate" if mig.by_id[cur].gate and state.get("interactive") else "migrate"

    def gate(state: MigrateState) -> dict[str, Any]:
        u = mig.by_id[str(state["current"])]
        if mig.cfg.approved.get(u.name) or mig.cfg.approved.get(u.id):
            return {}
        answer = interrupt(
            {
                "unit": u.name,
                "path": u.path,
                "kind": u.kind,
                "reasons": u.gate_reasons,
                "bucket": u.bucket,
            }
        )
        if answer:
            return {"approvals": {**state.get("approvals", {}), u.id: str(answer)}}
        return {}

    async def migrate(state: MigrateState) -> dict[str, Any]:
        cur = str(state["current"])
        for uid, who in state.get("approvals", {}).items():
            mig.cfg.approved.setdefault(uid, who)
        job = await mig.migrate_unit(mig.by_id[cur])
        return {"statuses": {**state.get("statuses", {}), cur: job.status}}

    g: StateGraph[MigrateState] = StateGraph(MigrateState)
    g.add_node("pick", pick)
    g.add_node("gate", gate)
    g.add_node("migrate", migrate)
    g.add_edge(START, "pick")
    g.add_conditional_edges("pick", after_pick, ["gate", "migrate", END])
    g.add_edge("gate", "migrate")
    g.add_edge("migrate", "pick")
    return g.compile(checkpointer=checkpointer)


async def run_migrate_workflow(
    mig: Migrator,
    app: CompiledStateGraph[MigrateState],
    *,
    thread_id: str,
    interactive: bool,
    decide: Callable[[dict[str, Any]], str | bool] | None = None,
) -> dict[str, Any]:
    """Run (or resume) the unit queue. Interrupts are answered by `decide`; without it a
    gated unit is left gated."""
    config: RunnableConfig = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": 10 + 3 * len(mig.units),
    }
    snap = await app.aget_state(config)
    if snap.next:  # an unfinished thread: resume it where it stopped
        result: dict[str, Any] = await app.ainvoke(None, config)
    else:
        queue = [u.id for u in mig.units if mig._wanted(u)]
        result = await app.ainvoke(
            {
                "project": mig.project,
                "queue": queue,
                "statuses": {},
                "approvals": {},
                "interactive": interactive,
            },
            config,
        )
    while result.get("__interrupt__"):
        payload = result["__interrupt__"][0].value
        answer = decide(payload) if decide is not None else False
        result = await app.ainvoke(Command(resume=answer), config)
    return result
