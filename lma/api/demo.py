"""Demo UI backend (`lma ui`): one page that asks the workflow questions live.

It runs the same session as `lma ask` / `lma eval` (same workers, MCP tools, citation check,
Postgres checkpoints, runs/<ts>.jsonl trace) and streams the trace events to the browser as
NDJSON. Golden-set cases are scored with the same code-based checks, for the agent and for
the no-agent baseline (the deterministic graph briefing).

Read-only, like the rest of LMA: source lines for a citation come from GraphTools.read_source
(path-checked against the repo root) and are redacted before they leave the server.
Bind it to localhost only: there is no authentication.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import AsyncIterator
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from lma.agents.prompts import ANSWERER_VERSION
from lma.agents.trace import RunTrace
from lma.agents.workers import WorkerUnavailable
from lma.agents.workflow.session import QuestionOutcome, SessionOptions, run_session
from lma.api import guards
from lma.api.graph_view import graph_payload
from lma.config import Settings, postgres_dsn
from lma.evals.golden import Case, checks, load_cases, pretty
from lma.gateway.claude_code import claude_login_status
from lma.gateway.redact import redact, redact_obj
from lma.graph.store import GraphStore
from lma.mcp_server.tools import GraphTools

REPO_ROOT = Path(__file__).resolve().parents[2]
PAGE = REPO_ROOT / "lma" / "ui" / "demo" / "index.html"
GOLDEN = REPO_ROOT / "lma" / "evals" / "dev" / "golden.yaml"
EVAL_EVIDENCE = REPO_ROOT / "docs" / "evidence" / "evals"
RUNS_DIR = REPO_ROOT / "runs"

PROJECTS: dict[str, dict[str, str]] = {
    "demo": {"label": "Demo shop", "detail": "3 synthetic PHP repos, one MySQL database"},
    "oscommerce": {"label": "osCommerce 2.3.4", "detail": "real PHP storefront + admin"},
    "eshop-legacy": {"label": "eShop (.NET)", "detail": "MVC, Web Forms, WCF N-tier"},
}
MAX_QUESTION = 500
SOURCE_CONTEXT = 6  # lines shown around a cited span


class GraphRequest(BaseModel):
    project: str
    text: str = Field(default="", max_length=100_000)  # an answer: its citations are highlighted
    node_ids: list[str] = Field(default_factory=list, max_length=200)  # visited by tool calls
    tables: list[str] = Field(default_factory=list, max_length=200)


class RunRequest(BaseModel):
    project: str
    question: str = Field(min_length=3, max_length=MAX_QUESTION)
    case_id: str | None = None
    worker: str | None = None  # claude_sdk | generic (None = configured default)
    model: str | None = Field(default=None, max_length=80)


class GuardRequest(BaseModel):
    id: str = Field(max_length=40)


def _rel(path: Path) -> str:
    return str(path.relative_to(REPO_ROOT)) if path.is_relative_to(REPO_ROOT) else str(path)


def _expected(case: Case) -> dict[str, Any]:
    return {"facts": [pretty(rx) for rx in case.must_include], "cites": list(case.must_cite),
            "forbidden": len(case.must_not_include), "unknown": case.expect_unknown}  # fmt: skip


def _committed_runs() -> list[dict[str, Any]]:
    """Golden-set runs committed as evidence (oldest first)."""
    runs = []
    for f in sorted(EVAL_EVIDENCE.glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        runs.append({"name": f.stem, **data})
    return runs


def _check_dicts(case: Case, text: str, accepted: bool | None) -> list[dict[str, Any]]:
    return [asdict(c) | {"failure": None if c.passed else c.failure}
            for c in checks(case, text, accepted)]  # fmt: skip


# Event fields that can carry repository or model text; the rest are ids, numbers, paths.
TEXT_FIELDS = ("answer", "briefing", "problems", "summary", "reason", "message", "args",
               "question", "invalid", "uncited", "output", "error", "plan", "detail")  # fmt: skip


def shown(rec: dict[str, Any]) -> dict[str, Any]:
    """Redact the text fields of an event before it leaves the server."""
    return {k: redact_obj(v)[0] if k in TEXT_FIELDS else v for k, v in rec.items()}


def result_payload(o: QuestionOutcome, case: Case | None, trace_path: Path) -> dict[str, Any]:
    """The final `result` event: answer, totals, and (for a golden case) both scorecards."""
    st = o.state
    answer = st.get("answer") or ""
    briefing = [ln for b in st.get("briefing", []) for ln in b["lines"]]
    out: dict[str, Any] = {
        "event": "result", "question": o.question, "accepted": bool(st.get("accepted")),
        "attempts": st.get("attempts"), "path": st.get("path", []), "answer": answer,
        "citations": st.get("citations", {}), "seconds": o.seconds, "totals": o.totals,
        "briefing": briefing, "trace": _rel(trace_path),
    }  # fmt: skip
    if case is not None:
        agent = _check_dicts(case, answer, bool(st.get("accepted")))
        base = _check_dicts(case, "\n".join(briefing), None)
        out |= {"case_id": case.id, "agent_checks": agent, "baseline_checks": base,
                "agent_pass": all(c["passed"] for c in agent),
                "baseline_pass": all(c["passed"] for c in base)}  # fmt: skip
    # Scoring above ran on the raw text; what is shown on screen is redacted.
    return shown(out)


def create_app(settings: Settings) -> FastAPI:
    app = FastAPI(title="LMA demo", docs_url=None, redoc_url=None)
    cases = {c.id: c for c in load_cases(GOLDEN)}
    busy = {"run": False}
    tasks: set[asyncio.Task[None]] = set()
    login_cache: dict[str, Any] = {}

    @app.get("/")
    async def page() -> FileResponse:
        return FileResponse(PAGE, media_type="text/html")

    @app.get("/api/status")
    async def status() -> dict[str, Any]:
        out: dict[str, Any] = {
            "provider": settings.lma_llm_provider, "model": settings.lma_default_model,
            "generic_model": settings.lma_generic_model or None, "prompt": ANSWERER_VERSION,
            "busy": busy["run"],
        }  # fmt: skip
        store = GraphStore.from_settings(settings)
        try:
            rows = await store.query(
                "MATCH (n:Node) WHERE n.project_id IN $ps RETURN n.project_id AS p, count(*) AS n",
                ps=list(PROJECTS),
            )
            out["neo4j"] = {"ok": True, "nodes": {r["p"]: r["n"] for r in rows}}
        except Exception as e:
            out["neo4j"] = {"ok": False, "error": type(e).__name__}
        finally:
            await store.close()
        try:
            import psycopg

            async with await psycopg.AsyncConnection.connect(
                postgres_dsn(settings), connect_timeout=3
            ) as conn:
                await conn.execute("SELECT 1")
            out["postgres"] = {"ok": True}
        except Exception as e:
            out["postgres"] = {"ok": False, "error": type(e).__name__}
        if settings.lma_llm_provider == "claude_code":
            if "status" not in login_cache:  # `claude auth status` is slow; once per server
                login_cache["status"] = await asyncio.to_thread(claude_login_status)
            st = login_cache["status"]
            out["login"] = {"ok": st.logged_in, "detail": st.detail}
        return out

    @app.get("/api/busy")
    async def is_busy() -> dict[str, bool]:
        return {"busy": busy["run"]}

    @app.get("/api/projects")
    async def projects() -> dict[str, Any]:
        return {"projects": [{"id": k, **v} for k, v in PROJECTS.items()]}

    @app.get("/api/cases")
    async def list_cases() -> dict[str, Any]:
        runs = _committed_runs()
        last = {r["id"]: r for r in runs[-1]["cases"]} if runs else {}
        items = []
        for c in cases.values():
            rec = last.get(c.id)
            recorded = None
            if rec:
                answer, _ = redact_obj(rec.get("answer") or "")
                recorded = {k: rec.get(k) for k in ("agent_pass", "baseline_pass", "attempts",
                                                     "seconds", "tokens", "tool_calls",
                                                     "cost_usd_api_equivalent", "citations",
                                                     "agent_failures")}  # fmt: skip
                accepted = "citation check rejected the answer" not in rec.get("agent_failures", [])
                recorded |= {
                    "answer": answer,
                    "run": runs[-1]["name"],
                    "checks": _check_dicts(c, rec.get("answer") or "", accepted),
                }
            items.append({"id": c.id, "project": c.project, "question": c.question,
                          "tags": list(c.tags), "expected": _expected(c),
                          "recorded": recorded})  # fmt: skip
        return {"cases": items}

    @app.get("/api/scoreboard")
    async def scoreboard() -> dict[str, Any]:
        return {"runs": [{k: r.get(k) for k in ("name", "seconds", "agent", "baseline", "by_tag")}
                         | {"cases": [{k: c.get(k) for k in ("id", "agent_pass", "baseline_pass",
                                                             "attempts", "seconds", "tokens")}
                                      for c in r["cases"]]}
                         for r in _committed_runs()]}  # fmt: skip

    @app.get("/api/source")
    async def source(project: str, repo: str, path: str, start: int = 1,
                     end: int | None = None) -> dict[str, Any]:  # fmt: skip
        if project not in PROJECTS:
            raise HTTPException(404, "unknown project")
        end = max(start, end or start)
        store = GraphStore.from_settings(settings)
        try:
            tools = GraphTools(store, project)
            r = await tools.read_source(repo, path, max(1, start - SOURCE_CONTEXT),
                                        end + SOURCE_CONTEXT)  # fmt: skip
        finally:
            await store.close()
        res = r.get("results")
        if not res:
            raise HTTPException(404, "; ".join(r.get("notes", [])) or "not found")
        red = redact(res["source"])
        return {"repo": repo, "path": path, "from": res["start"], "to": res["end"],
                "highlight": [start, end], "total_lines": res["total_lines"],
                "source": red.text, "redactions": red.count}  # fmt: skip

    @app.post("/api/graph")
    async def graph(req: GraphRequest) -> dict[str, Any]:
        if req.project not in PROJECTS:
            raise HTTPException(404, "unknown project")
        store = GraphStore.from_settings(settings)
        try:
            return await graph_payload(store, req.project, req.text, req.node_ids, req.tables)
        finally:
            await store.close()

    @app.post("/api/run", response_model=None)
    async def run(req: RunRequest) -> StreamingResponse | JSONResponse:
        if req.project not in PROJECTS:
            raise HTTPException(400, "unknown project")
        if req.worker not in (None, "", "claude_sdk", "generic"):
            raise HTTPException(400, "worker must be claude_sdk or generic")
        case = cases.get(req.case_id) if req.case_id else None
        if req.case_id and (case is None or case.project != req.project):
            raise HTTPException(400, "unknown case for this project")
        if case is not None and req.question.strip() != case.question:
            case = None  # an edited question is not the golden case any more: no scorecard
        if busy["run"]:
            return JSONResponse({"error": "a run is already in progress"}, status_code=409)
        busy["run"] = True  # set before any await: one live run at a time

        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

        def push(rec: dict[str, Any] | None) -> None:  # called from the worker thread
            loop.call_soon_threadsafe(queue.put_nowait, shown(rec) if rec is not None else None)

        trace = RunTrace(RUNS_DIR, push)
        opts = SessionOptions(worker=req.worker or None, model=req.model or None,
                              cwd=RUNS_DIR)  # fmt: skip
        question = req.question.strip()

        def work() -> QuestionOutcome:
            # Own event loop in a thread, exactly like the CLI's asyncio.run(run_session(...)).
            return asyncio.run(run_session(settings, req.project, [question], trace, opts))[0]

        async def runner() -> None:
            try:
                outcome = await asyncio.to_thread(work)
                push(result_payload(outcome, case, trace.path))
            except WorkerUnavailable as e:
                push({"event": "skipped", "reason": redact(str(e)).text})
            except Exception as e:
                push({"event": "error", "kind": type(e).__name__,
                      "message": redact(str(e)).text[:400]})  # fmt: skip
            finally:
                busy["run"] = False
                push(None)

        task = asyncio.create_task(runner())  # runs to the end even if the browser leaves
        tasks.add(task)
        task.add_done_callback(tasks.discard)

        async def stream() -> AsyncIterator[str]:
            yield json.dumps({"event": "accepted", "trace": _rel(trace.path),
                              "case_id": case.id if case else None}) + "\n"  # fmt: skip
            while (rec := await queue.get()) is not None:
                yield json.dumps(rec, default=str) + "\n"

        return StreamingResponse(stream(), media_type="application/x-ndjson")

    @app.get("/api/guards")
    async def list_guards() -> dict[str, Any]:
        return {"project": guards.PROJECT, "guards": [g.public() for g in guards.GUARDS]}

    @app.post("/api/guards/run", response_model=None)
    async def run_guard(req: GuardRequest) -> StreamingResponse | JSONResponse:
        """Trigger one harness guard for real and stream its trace, then a verdict that is
        computed from those trace events."""
        guard = guards.BY_ID.get(req.id)
        if guard is None:
            raise HTTPException(404, "unknown guard")
        if busy["run"]:
            return JSONResponse({"error": "a run is already in progress"}, status_code=409)
        busy["run"] = True

        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        seen: list[dict[str, Any]] = []
        secrets = cases["demo-secret"].must_not_include if "demo-secret" in cases else ()

        def push(rec: dict[str, Any] | None) -> None:  # called from the worker thread
            if rec is not None:
                rec = shown(rec)
                if guards.is_hit(guard, rec):
                    rec = {**rec, "guard_hit": True}
                seen.append(rec)
            loop.call_soon_threadsafe(queue.put_nowait, rec)

        trace = RunTrace(RUNS_DIR, push)
        t0 = time.monotonic()

        def done(finished: bool, **extra: Any) -> None:
            fired, detail = guards.verdict(guard, seen, finished, secrets)
            push({"event": "guard_result", "id": guard.id, "fired": fired, "detail": detail,
                  "seconds": round(time.monotonic() - t0, 1), "trace": _rel(trace.path),
                  **extra})  # fmt: skip

        def work() -> QuestionOutcome:
            opts = SessionOptions(
                cwd=RUNS_DIR,
                max_cost_usd=guard.max_cost_usd,
                reject_first=guard.reject_first,
                require_approval=guard.require_approval,
                approve=(lambda _plan: True) if guard.require_approval else None,
            )
            # The MCP server is a child process and reads its timeout from the environment.
            # One run at a time (`busy`), so setting it for this run only is safe.
            old = os.environ.get("LMA_TOOL_TIMEOUT_S")
            if guard.tool_timeout_s is not None:
                os.environ["LMA_TOOL_TIMEOUT_S"] = str(guard.tool_timeout_s)
            try:
                return asyncio.run(
                    run_session(settings, guards.PROJECT, [guard.question], trace, opts)
                )[0]
            finally:
                if guard.tool_timeout_s is not None:
                    if old is None:
                        os.environ.pop("LMA_TOOL_TIMEOUT_S", None)
                    else:
                        os.environ["LMA_TOOL_TIMEOUT_S"] = old

        async def tool_call() -> None:
            store = GraphStore.from_settings(settings)
            try:
                rec = await guards.run_tool_guard(guard, store)
            finally:
                await store.close()
            trace.emit(rec.pop("event"), **rec)
            done(True)

        async def runner() -> None:
            try:
                if guard.kind == "tool":
                    await tool_call()
                else:
                    o = await asyncio.to_thread(work)
                    answer, _ = redact_obj(o.state.get("answer") or "")
                    done(True, answer=answer, accepted=bool(o.state.get("accepted")),
                         attempts=o.state.get("attempts"),
                         cost_usd=o.totals.get("cost_usd"),
                         tool_calls=o.totals.get("tool_calls"))  # fmt: skip
            except WorkerUnavailable as e:
                push({"event": "skipped", "reason": redact(str(e)).text})
            except Exception as e:
                push({"event": "error", "kind": type(e).__name__,
                      "message": redact(str(e)).text[:400]})  # fmt: skip
            finally:
                busy["run"] = False
                push(None)

        task = asyncio.create_task(runner())
        tasks.add(task)
        task.add_done_callback(tasks.discard)

        async def stream() -> AsyncIterator[str]:
            yield json.dumps({"event": "accepted", "trace": _rel(trace.path),
                              "guard": guard.id}) + "\n"  # fmt: skip
            while (rec := await queue.get()) is not None:
                yield json.dumps(rec, default=str) + "\n"

        return StreamingResponse(stream(), media_type="application/x-ndjson")

    return app
