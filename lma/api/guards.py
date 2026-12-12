"""Harness guards for the demo page: what each one is, how to trigger it, and how to tell
from the trace that it fired.

Each guard is triggered for real on the demo project: either one workflow run with one
setting changed (a tiny cost cap, a tiny tool timeout, ...) or one tool call without a model.
Nothing is simulated. The verdict is computed in code from the run's trace events, the same
events `runs/<id>.jsonl` holds, so "fired" on the page means the event is in the trace.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from mcp.server.fastmcp.exceptions import ToolError

from lma.gateway.redact import redact
from lma.graph.store import GraphStore
from lma.mcp_server.server import build_server

PROJECT = "demo"
ORDERS = "What touches the orders table across all repos?"


@dataclass(frozen=True)
class Guard:
    id: str
    component: str  # which of the 8 harness components it belongs to
    title: str
    what: str  # what the guard does
    trigger: str  # how the page provokes it
    expect: str  # what to watch for in the trace
    kind: str  # "run" = one workflow run with a model | "tool" = one tool call, no model
    question: str = ""
    tool: str = ""
    args: dict[str, Any] = field(default_factory=dict)
    max_cost_usd: float | None = None
    reject_first: bool = False
    require_approval: bool = False
    tool_timeout_s: float | None = None

    def public(self) -> dict[str, Any]:
        return asdict(self)


GUARDS: tuple[Guard, ...] = (
    Guard(
        id="bad-input", component="03 Tools", kind="tool",
        title="Tool input validation",
        what="Every tool argument is checked against its schema before the tool runs.",
        trigger="Calls get_neighbourhood with depth 9 (the limit is 3). No model.",
        expect="An error result that names the field; the graph is never queried.",
        tool="get_neighbourhood",
        args={"node_id": "Function:shop-web:place_order", "depth": 9},
    ),
    Guard(
        id="redaction", component="07 Safety", kind="tool",
        title="Secret redaction",
        what="Secrets are replaced in every tool result before any model sees them.",
        trigger="Searches the code for checkout_api_key, a planted secret. No model.",
        expect="The result shows [REDACTED:...] where the value was.",
        tool="search_code", args={"query": "checkout_api_key"},
    ),
    Guard(
        id="cost-cap", component="08 Cost", kind="run",
        title="Cost cap per question",
        what="A question may spend a fixed amount. The worker is stopped when it is spent, "
             "and no retry starts.",
        trigger="Runs a normal question with a cap of $0.03 (the default is $2).",
        expect="worker_stopped (budget_exceeded) and no second attempt. Whatever the worker had "
               "written by then still goes through the citation check.",
        question=ORDERS, max_cost_usd=0.03,
    ),
    Guard(
        id="loop", component="07 Safety", kind="run",
        title="Loop detection",
        what="A third identical tool call is not run; the model is told to use the earlier "
             "result.",
        trigger="Asks the agent to make the same find_db_usage call three times.",
        expect="Two calls run, the third comes back as 'loop: identical call blocked'.",
        question="Call find_db_usage for the table orders three times in a row with exactly "
                 "the same arguments, then say which code writes to orders.",
    ),
    Guard(
        id="timeout", component="03 Tools", kind="run",
        title="Tool timeout",
        what="A tool call that takes too long is stopped and returned to the model as an "
             "error. The run goes on.",
        trigger="Runs a question with a tool timeout of 0.001 s (the default is 60 s).",
        expect="Every graph tool call fails, and the run still ends with a verdict "
               "instead of crashing.",
        question="Which code writes to the invoices table?", tool_timeout_s=0.001,
    ),
    Guard(
        id="citation-retry", component="06 Feedback", kind="run",
        title="Citation check and one retry",
        what="Code compares every citation with the evidence the tools returned. A rejected "
             "answer goes back once with the problems, then stops.",
        trigger="Runs a question with the first answer rejected on purpose (a drill).",
        expect="citation check rejected (attempt 1), answerer attempt 2, then a real check.",
        question=ORDERS, reject_first=True,
    ),
    Guard(
        id="approval", component="07 Safety", kind="run",
        title="Approval pause",
        what="The workflow stops after the plan and waits for a person. The state is saved, "
             "so the wait can be long.",
        trigger="Runs a question with approval required. This page approves it for you.",
        expect="approval_requested with the plan, then approval, before any model call.",
        question="Trace checkout: what happens end to end?", require_approval=True,
    ),
)  # fmt: skip
BY_ID = {g.id: g for g in GUARDS}


def is_hit(guard: Guard, rec: dict[str, Any]) -> bool:
    """Is this trace event the guard's evidence? The page highlights these rows."""
    ev = rec.get("event")
    err = str(rec.get("error") or "")
    if guard.id == "cost-cap":
        return (ev == "worker_stopped" and rec.get("reason") == "budget_exceeded") or (
            ev == "route" and "cost cap" in str(rec.get("reason", ""))
        )
    if guard.id == "loop":
        return ev == "tool_call" and err.startswith("loop")
    if guard.id == "timeout":
        return ev == "tool_call" and bool(err) and rec.get("tool") != "load_skill"
    if guard.id == "citation-retry":
        return ev == "citation_check"
    if guard.id == "approval":
        return ev in ("approval_requested", "approval")
    if guard.id == "redaction":
        return ev == "tool_call" and int(rec.get("redactions") or 0) > 0
    if guard.id == "bad-input":
        return ev == "tool_call" and bool(err)
    return False


def verdict(guard: Guard, events: list[dict[str, Any]], finished: bool,
            secrets: tuple[str, ...] = ()) -> tuple[bool, str]:  # fmt: skip
    """(fired, one line saying what the trace shows). Pure: tested without a model."""
    hits = [e for e in events if is_hit(guard, e)]
    if guard.id == "cost-cap":
        stop = next((e for e in hits if e["event"] == "worker_stopped"), None)
        retried = any(e.get("event") == "node_start" and (e.get("attempt") or 1) > 1
                      for e in events)  # fmt: skip
        if stop is None:
            return False, "the worker was not stopped by the cap in this run"
        return not retried, (
            f"stopped after {stop.get('turns')} model turns at ${float(stop['cost_usd']):.3f} "
            f"against a ${float(stop['budget_usd']):.2f} cap"
            + ("; a retry still started" if retried else "; no retry started")
        )
    if guard.id == "loop":
        ran = sum(1 for e in events if e.get("event") == "tool_call" and not e.get("error")
                  and e.get("tool") == "find_db_usage")  # fmt: skip
        if not hits:
            return (
                False,
                f"the model made {ran} find_db_usage call(s) and never a third identical one",
            )
        tries = max([int(e.get("attempt") or 1) for e in events
                     if e.get("event") == "node_start"] or [1])  # fmt: skip
        over = (
            f" over {tries} answer attempts (the count restarts per attempt)" if tries > 1 else ""
        )
        return True, f"{ran} find_db_usage call(s) ran{over}, {len(hits)} blocked as a repeat"
    if guard.id == "timeout":
        if not hits:
            return False, "no tool call hit the timeout in this run"
        return finished, (
            f"{len(hits)} tool call(s) stopped by the timeout; the run "
            + ("finished with a verdict" if finished else "did not finish")
        )
    if guard.id == "citation-retry":
        first = next((e for e in hits if e.get("attempt") == 1), None)
        later = [e for e in hits if (e.get("attempt") or 1) > 1]
        if first is None or first.get("passed"):
            return False, "the first answer was not rejected"
        if not later:
            return False, "attempt 1 was rejected and no second attempt was checked"
        last = later[-1]
        return True, (
            f"attempt 1 rejected, attempt {last.get('attempt')} "
            f"{'passed' if last.get('passed') else 'rejected too, then stopped'} "
            f"({last.get('valid')}/{last.get('total')} citations match tool evidence)"
        )
    if guard.id == "approval":
        asked = any(e["event"] == "approval_requested" for e in hits)
        ok = next((e for e in hits if e["event"] == "approval"), None)
        if not asked or ok is None:
            return False, "the run did not pause for approval"
        first_model = next((i for i, e in enumerate(events) if e.get("event") == "tool_call"
                            or (e.get("event") == "node_start" and e.get("node") == "answerer")),
                           len(events))  # fmt: skip
        before = events.index(ok) < first_model
        return before, (
            "paused with the plan, approved by this page"
            + (", before any model call" if before else ", but after a model call")
        )
    if guard.id == "redaction":
        text = json.dumps(events)
        leaked = [s for s in secrets if s and s in text]
        n = sum(int(e.get("redactions") or 0) for e in hits)
        if leaked:
            return False, "a planted secret reached the page"
        return n > 0, f"{n} value(s) redacted; neither planted secret is in the result"
    if guard.id == "bad-input":
        if not hits:
            return False, "the call was accepted"
        return (
            True,
            f"rejected before the tool ran: {' '.join(str(hits[0]['error']).split())[:170]}",
        )
    return False, "unknown guard"


async def run_tool_guard(guard: Guard, store: GraphStore) -> dict[str, Any]:
    """One tool call through the same MCP server the agent uses; returns a tool_call event
    in the trace's shape, plus what the model would have received."""
    t0 = time.perf_counter()
    error: str | None = None
    shown = ""
    try:
        out = await build_server(PROJECT, [guard.tool], store=store).call_tool(
            guard.tool, dict(guard.args)
        )
        result = out[1] if isinstance(out, tuple) else out
        shown = json.dumps(result, indent=1, default=str)
    except ToolError as e:  # what an MCP client gets as an error result
        error = redact(str(e)).text
        shown = error
    return {
        "event": "tool_call", "node": "(no model)", "worker": "direct", "tool": guard.tool,
        "args": guard.args, "result_chars": len(shown),
        "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
        "evidence": shown.count('"cite"'), "redactions": shown.count("[REDACTED"),
        "error": error, "output": shown[:1800],
    }  # fmt: skip
