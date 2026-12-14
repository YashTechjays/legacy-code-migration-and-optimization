"""LangGraph workflow: routing, retry edge, approval interrupt, checkpoints (no model)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver

from lma.agents.trace import RunTrace
from lma.agents.workers.base import ToolCallback, WorkerResult, WorkerTask
from lma.agents.workflow import WorkflowDeps, build_workflow, run_question, totals

EV = {"repo": "shop-web", "path": "checkout.php", "line_start": 12, "line_end": 12,
      "cite": "[shop-web/checkout.php:L12-L12]"}  # fmt: skip
GOOD = "- place_order writes orders [shop-web/checkout.php:L12-L12]"
BAD = "place_order writes the orders table and billing-api reads it later on."


class FakeTools:
    async def repo_roots(self) -> dict[str, Path]:
        return {"shop-web": Path("/x"), "billing-api": Path("/y")}

    async def search_code(self, query: str, kind: str | None = None, limit: int = 20
                          ) -> dict[str, Any]:  # fmt: skip
        symbols = []
        if "orders" in query:
            symbols.append({"id": "DbTable:default:orders", "kind": "DbTable", "name": "orders"})
        if "place_order" in query:
            symbols.append({"id": "Function:shop-web:place_order", "kind": "Function",
                            "name": "place_order", "repo": "shop-web"})  # fmt: skip
        return {"results": {"symbols": symbols, "source_matches": []}, "evidence": []}

    async def list_endpoints(self, repo: str | None = None) -> dict[str, Any]:
        ep = {**EV, "name": "ANY /checkout.php", "endpoint_kind": "http", "handlers": ["main"]}
        return {"results": [ep] if repo == "shop-web" else [], "evidence": [EV]}

    async def find_cross_repo_links(self, repo: str | None = None) -> dict[str, Any]:
        return {"results": {"http_links": [], "unresolved": [],
                            "shared_tables": [{"table": "orders", "repos": {"shop-web": "W"},
                                               "cites": [EV["cite"]]}]},
                "evidence": [EV]}  # fmt: skip

    async def get_symbol(self, node_id: str) -> dict[str, Any]:
        sym = {**EV, "kind": "Function", "name": node_id.split(":")[-1]}
        return {"results": {"symbol": sym}, "evidence": [EV]}


class FakeWorker:
    backend, model = "fake", "scripted"

    def __init__(self, answers: list[str]) -> None:
        self.answers, self.prompts = list(answers), []  # type: list[str]

    async def run(self, task: WorkerTask, on_tool: ToolCallback | None = None) -> WorkerResult:
        self.prompts.append(task.prompt)
        call = {"tool": "find_db_usage", "args": {"table": "orders"}, "result_chars": 10,
                "latency_ms": 1.0, "evidence": 1, "redactions": 0, "error": None}  # fmt: skip
        if on_tool:
            on_tool(call)
        return WorkerResult(text=self.answers.pop(0), backend=self.backend, model=self.model,
                            tool_calls=[call], evidence=[EV], input_tokens=5, output_tokens=7,
                            turns=2)  # fmt: skip


def _app(tmp_path: Path, worker: FakeWorker) -> tuple[Any, RunTrace]:
    trace = RunTrace(tmp_path, printer=None)
    deps = WorkflowDeps(tools=FakeTools(), trace=trace,  # type: ignore[arg-type]
                        worker_for=lambda node: worker if node == "answerer" else None)  # fmt: skip
    return build_workflow(deps, InMemorySaver()), trace


def _events(trace: RunTrace) -> list[dict[str, Any]]:
    return [json.loads(line) for line in trace.path.read_text().splitlines()]


async def test_cross_repo_question_visits_all_four_nodes(tmp_path: Path) -> None:
    app, trace = _app(tmp_path, FakeWorker([GOOD]))
    out = await run_question(app, "What touches the orders table?", project="demo",
                             thread_id="t1")  # fmt: skip
    assert out["path"] == ["planner", "cartographer", "contract", "answerer"]
    assert out["accepted"] and out["answer"] == GOOD and out["plan"]["needs_contract"]
    ev = _events(trace)
    assert [e["node"] for e in ev if e["event"] == "node_start"] == out["path"]
    assert any(e["event"] == "tool_call" and e["node"] == "answerer" for e in ev)
    t = totals(out)
    assert t["total_tokens"] == 12 and t["tool_calls"] == 1 and t["models"] == ["fake:scripted"]
    snap = await app.aget_state({"configurable": {"thread_id": "t1"}})
    assert snap.values["accepted"] is True  # checkpointed


async def test_single_repo_question_skips_contract(tmp_path: Path) -> None:
    app, _ = _app(tmp_path, FakeWorker([GOOD]))
    out = await run_question(app, "What does place_order call?", project="demo", thread_id="t2")
    assert out["path"] == ["planner", "cartographer", "answerer"]
    assert out["plan"]["repos"] == ["shop-web"]


async def test_uncited_answer_loops_back_once(tmp_path: Path) -> None:
    worker = FakeWorker([BAD, GOOD])
    app, trace = _app(tmp_path, worker)
    out = await run_question(app, "What does place_order call?", project="demo", thread_id="t3")
    assert out["path"][-2:] == ["answerer", "answerer"] and out["accepted"] and out["attempts"] == 2
    assert "rejected by the citation check" in worker.prompts[1]
    routes = [e for e in _events(trace) if e["event"] == "route" and e["frm"] == "answerer"]
    assert routes[0]["to"] == "answerer" and routes[1]["to"] == "END"


async def test_still_uncited_after_retry_stops(tmp_path: Path) -> None:
    app, _ = _app(tmp_path, FakeWorker([BAD, BAD]))
    out = await run_question(app, "What does place_order call?", project="demo", thread_id="t4")
    assert out["attempts"] == 2 and out["accepted"] is False


async def test_after_the_retry_uncited_lines_are_dropped_and_the_rest_accepted(
    tmp_path: Path,
) -> None:
    extra = "The checkout page always sends a confirmation e-mail to the customer afterwards."
    mixed = f"{GOOD}\n{extra}"
    app, trace = _app(tmp_path, FakeWorker([mixed, mixed]))
    out = await run_question(app, "What does place_order call?", project="demo", thread_id="t4b")
    assert out["attempts"] == 2 and out["accepted"] is True
    assert extra not in out["answer"] and out["citations"]["dropped_uncited"] == [extra]
    dropped = [e for e in _events(trace) if e["event"] == "uncited_dropped"]
    assert len(dropped) == 1 and dropped[0]["lines"] == 1  # only on the last attempt


async def test_a_caveat_without_a_citation_is_kept_with_a_label(tmp_path: Path) -> None:
    claim = "The checkout page always sends a confirmation e-mail to the customer afterwards."
    caveat = "- This is possible but not proven, because the handler call was never traced."
    mixed = f"{GOOD}\n{claim}\n{caveat}"
    app, trace = _app(tmp_path, FakeWorker([mixed, mixed]))
    out = await run_question(app, "What does place_order call?", project="demo", thread_id="t4d")
    assert out["accepted"] is True and claim not in out["answer"]
    assert "- Not verified (no citation): This is possible but not proven" in out["answer"]
    assert out["citations"]["dropped_uncited"] == [claim]
    assert out["citations"]["kept_unverified"] == [caveat]
    ev = [e for e in _events(trace) if e["event"] == "uncited_dropped"]
    assert ev[0]["lines"] == 1 and ev[0]["kept_as_unverified"] == 1


NOTHING = (
    "Unknown: no refund code was found in the graph (searched: refund, credit note, chargeback)."
)


async def test_nothing_found_after_a_search_needs_no_citation(tmp_path: Path) -> None:
    app, _ = _app(tmp_path, FakeWorker([NOTHING]))
    out = await run_question(app, "Where are refunds processed?", project="demo", thread_id="t4e")
    assert out["accepted"] is True and out["attempts"] == 1
    assert out["citations"]["nothing_found"] is True and out["citations"]["total"] == 0


async def test_nothing_found_without_any_search_is_rejected(tmp_path: Path) -> None:
    class NoSearch(FakeWorker):
        async def run(self, task: WorkerTask, on_tool: ToolCallback | None = None) -> WorkerResult:
            r = await super().run(task, None)
            r.tool_calls, r.evidence = [], []
            return r

    app, _ = _app(tmp_path, NoSearch([NOTHING, NOTHING]))
    out = await run_question(app, "Where are refunds processed?", project="demo", thread_id="t4f")
    assert out["accepted"] is False and "no citations" in out["problems"]


async def test_an_invalid_citation_is_never_repaired_by_dropping_lines(tmp_path: Path) -> None:
    fake = f"{GOOD}\n- place_order also writes refunds [shop-web/refunds.php:L1-L9]"
    app, trace = _app(tmp_path, FakeWorker([fake, fake]))
    out = await run_question(app, "What does place_order call?", project="demo", thread_id="t4c")
    assert out["accepted"] is False
    assert not [e for e in _events(trace) if e["event"] == "uncited_dropped"]


async def test_reject_first_drill(tmp_path: Path) -> None:
    app, _ = _app(tmp_path, FakeWorker([GOOD, GOOD]))
    out = await run_question(app, "What does place_order call?", project="demo",
                             thread_id="t5", reject_first=True)  # fmt: skip
    assert out["attempts"] == 2 and out["accepted"]


async def test_approval_gate_interrupts_and_resumes(tmp_path: Path) -> None:
    seen: list[dict[str, Any]] = []

    def deny(payload: dict[str, Any]) -> bool:
        seen.append(payload)
        return False

    app, _ = _app(tmp_path, FakeWorker([GOOD]))
    out = await run_question(app, "What touches orders?", project="demo", thread_id="t6",
                             require_approval=True, approve=deny)  # fmt: skip
    assert seen and "plan" in seen[0] and out["path"] == ["planner"] and "answer" not in out
    app2, _ = _app(tmp_path, FakeWorker([GOOD]))
    out2 = await run_question(app2, "What touches orders?", project="demo", thread_id="t7",
                              require_approval=True, approve=lambda p: True)  # fmt: skip
    assert out2["accepted"] and out2["path"][-1] == "answerer"


async def test_approval_resume_does_not_repeat_trace_events(tmp_path: Path) -> None:
    """LangGraph re-runs the interrupted planner on resume; the trace must show it once."""
    app, trace = _app(tmp_path, FakeWorker([GOOD]))
    out = await run_question(app, "What touches orders?", project="demo", thread_id="t8",
                             require_approval=True, approve=lambda p: True)  # fmt: skip
    events = _events(trace)
    starts = [e["node"] for e in events if e["event"] == "node_start"]
    assert starts.count("planner") == 1 and starts[-1] == "answerer" and out["accepted"]
    assert sum(e["event"] == "approval_requested" for e in events) == 1
    assert sum(e["event"] == "approval" for e in events) == 1


def test_briefing_is_focused_and_capped_on_big_repos() -> None:
    from lma.agents.workflow.graph import focus_terms, focused

    plan = {"tables": ["orders"], "symbols": ["Function:shop:checkout.php#main"]}
    terms = focus_terms("What touches the orders table, across all repos?", plan)
    assert {"orders", "checkout.php"} <= terms and "touches" not in terms
    lines = [f"shared table t{i} used by a:R" for i in range(30)] + ["shared table orders ..."]
    out = focused(lines, terms, 5, "shared tables", "find_db_usage")
    assert out[0] == "shared table orders ..."  # relevant first
    assert len(out) == 6 and out[-1] == "... 26 more shared tables not listed (call find_db_usage)"
    assert focused(lines[:3], terms, 5, "x", "y") == lines[:3]  # small repos: unchanged
