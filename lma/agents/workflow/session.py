"""Run a list of questions through the workflow (no UI; the CLI renders the trace)."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lma.agents.trace import RunTrace
from lma.agents.workers import Worker, WorkerUnavailable, make_worker
from lma.agents.workflow.checkpoint import open_checkpointer
from lma.agents.workflow.graph import NODES, WorkflowDeps, build_workflow, run_question, totals
from lma.config import Settings, node_workers
from lma.graph.store import GraphStore
from lma.mcp_server.tools import GraphTools
from lma.memory.qa import QAMemory


@dataclass
class SessionOptions:
    worker: str | None = None  # override every LLM node's backend (claude_sdk | generic)
    model: str | None = None  # override that backend's model
    checkpointer: str | None = None  # postgres | memory (default from settings)
    reject_first: bool = False
    require_approval: bool = False
    approve: Callable[[dict[str, Any]], bool] | None = None
    cwd: Path | None = None
    max_cost_usd: float | None = None  # USD cap per question (default from settings)
    skills: bool = True  # put the skill index in the answerer's task
    memory: bool = False  # recall / save accepted answers (off for evals and the demo)
    without_tools: tuple[str, ...] = ()  # tools taken from the workers (weakened-agent eval)
    thread_tag: str = ""  # part of every checkpoint thread id (e.g. "r2" for eval repeat 2)


@dataclass
class QuestionOutcome:
    question: str
    state: dict[str, Any]
    seconds: float
    totals: dict[str, Any] = field(default_factory=dict)


def thread_id(run_id: str, project: str, index: int, tag: str = "") -> str:
    """Checkpoint thread per question. It includes the project: one trace can span several
    sessions (`lma eval` runs one per project), and a shared id would resume another
    question's state (attempts, briefing, previous answer). `tag` keeps the repeats of
    `lma eval --repeats` apart in the same way."""
    return f"{run_id}{'-' + tag if tag else ''}-{project}-q{index}"


def _question_memory(settings: Settings, project: str) -> QAMemory:
    """Question memory, with recall by meaning when the local embedding model is on disk
    (`lma embed --download` fetches it once); otherwise recall by word overlap only."""
    from lma.summarise.embed import EmbedderUnavailable, local_embedder

    try:
        emb = local_embedder(settings.lma_embed_model, settings.lma_embed_cache)
    except EmbedderUnavailable:
        return QAMemory(settings.lma_workspace_root, project)
    return QAMemory(settings.lma_workspace_root, project, emb, emb.info.model_id)


def resolve_workers(settings: Settings, opts: SessionOptions) -> dict[str, Worker | None]:
    """Worker per node (None = deterministic). Raises WorkerUnavailable to skip a run."""
    conf = node_workers(settings)
    if opts.worker:
        conf = {n: (opts.worker if b != "none" else "none") for n, b in conf.items()}
    built: dict[tuple[str, str | None], Worker] = {}
    out: dict[str, Worker | None] = {}
    for node in NODES:
        backend = conf.get(node, "none")
        if backend == "none":
            out[node] = None
            continue
        key = (backend, opts.model)
        if key not in built:
            w = make_worker(backend, settings, model=opts.model, cwd=opts.cwd,
                            without_tools=opts.without_tools)  # fmt: skip
            prepare = getattr(w, "prepare", None)
            if callable(prepare):
                prepare()  # fail fast (auth, keys) before any node runs
            built[key] = w
        out[node] = built[key]
    if out.get("answerer") is None:
        raise WorkerUnavailable("the answerer node needs a worker (claude_sdk or generic)")
    return out


async def run_session(
    settings: Settings, project: str, questions: list[str], trace: RunTrace,
    opts: SessionOptions, on_outcome: Callable[[QuestionOutcome], None] | None = None,
) -> list[QuestionOutcome]:  # fmt: skip
    workers = resolve_workers(settings, opts)
    labels = {n: f"{w.backend}:{w.model}" if w else "deterministic" for n, w in workers.items()}
    store = GraphStore.from_settings(settings)
    outcomes: list[QuestionOutcome] = []
    try:
        await store.check()
        cap = opts.max_cost_usd or settings.lma_max_cost_usd_per_run
        deps = WorkflowDeps(GraphTools(store, project), trace, workers.get,
                            max_turns=settings.lma_max_agent_turns,
                            max_cost_usd=cap if cap > 0 else None, skills=opts.skills,
                            memory=_question_memory(settings, project)
                            if opts.memory else None)  # fmt: skip
        kind = opts.checkpointer or settings.lma_checkpointer
        async with open_checkpointer(settings, kind) as saver:
            app = build_workflow(deps, saver)
            trace.emit("run_start", project=project, nodes=labels, checkpointer=kind,
                       max_cost_usd_per_question=deps.max_cost_usd,
                       max_turns=deps.max_turns, skills=opts.skills, memory=opts.memory,
                       without_tools=list(opts.without_tools),
                       questions=len(questions), provider=settings.lma_llm_provider)  # fmt: skip
            for i, q in enumerate(questions, start=1):
                trace.emit("question", index=i, question=q)
                t0 = time.monotonic()
                tid = thread_id(trace.run_id, project, i, opts.thread_tag)
                state = await run_question(
                    app, q, project=project, thread_id=tid,
                    require_approval=opts.require_approval, reject_first=opts.reject_first,
                    approve=opts.approve,
                )  # fmt: skip
                o = QuestionOutcome(q, state, round(time.monotonic() - t0, 2), totals(state))
                trace.emit("answer", index=i, question=q, accepted=state.get("accepted"),
                           attempts=state.get("attempts"), path=state.get("path"),
                           answer=state.get("answer"), citations=state.get("citations"),
                           seconds=o.seconds, **o.totals)  # fmt: skip
                outcomes.append(o)
                if on_outcome is not None:
                    on_outcome(o)
    finally:
        await store.close()
    return outcomes
