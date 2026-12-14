"""The LMA workflow: a LangGraph StateGraph (planner -> cartographer -> contract -> answerer).

    START -> planner --(approved)--> cartographer --(cross-repo?)--> contract -> answerer
                    \\--(rejected)--> END            \\--(single repo)-----------^
    answerer --(citation check failed, first attempt)--> answerer   (retry once)
    answerer --(accepted, second attempt, or the question's budget is spent)--> END

planner / cartographer / contract are deterministic graph queries by default (worker
"none"); any of them can be given a worker in config. The answerer always uses a worker
(ClaudeSDKWorker or GenericWorker), which talks to the same MCP tools. Every node start,
end and routing decision goes to the run trace; workers report their tool calls there too.
"""

from __future__ import annotations

import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.config import get_config
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, interrupt

from lma.agents.citations import check_citations, drop_uncited, iter_evidence, judge
from lma.agents.prompts import (
    ANSWERER_RETRY,
    ANSWERER_SYSTEM,
    ANSWERER_TASK,
    ANSWERER_VERSION,
    NODE_WORKER_TASK,
)
from lma.agents.trace import RunTrace
from lma.agents.workers.base import (
    LOOP_ERROR,
    MIN_BUDGET_USD,
    Worker,
    WorkerResult,
    WorkerTask,
)
from lma.agents.workflow.state import QAState
from lma.gateway.redact import redact
from lma.mcp_server.tools import GraphTools
from lma.memory.qa import QAMemory
from lma.skills.registry import index_text

NODES = ("planner", "cartographer", "contract", "answerer")
SYMBOL_KINDS = ("Function", "Endpoint", "DbTable", "Report", "DbView", "StoredProc")
MAX_ANSWER_ATTEMPTS = 2  # first answer + one retry
# Briefings carry the slice the question is about, not the whole repo: relevant lines first,
# then at most this many per section, then "... N more (call <tool>)". On a real repo
# (osCommerce: 109 entry points, 200+ unresolved includes) an uncapped briefing cost ~190k
# tokens for one question.
BRIEF_CAP = 12
BRIEF_CAP_UNRESOLVED = 8
_WORD = re.compile(r"[a-z0-9_]{4,}")
_STOP = {"what", "which", "where", "does", "that", "this", "with", "from", "across", "repos",
         "touches", "happens", "call", "calls", "table", "report", "would", "how", "slow",
         "optimize", "trace", "the", "and", "end"}  # fmt: skip


def focus_terms(question: str, plan: dict[str, Any]) -> set[str]:
    terms = {w for w in _WORD.findall(question.lower()) if w not in _STOP}
    terms |= {t.lower() for t in plan.get("tables", [])}
    for sym in plan.get("symbols", []):
        tail = sym.split(":", 2)[-1].lower()
        terms |= {tail, tail.rsplit("/", 1)[-1].split("#", 1)[0]}
    return {t for t in terms if t}


def focused(lines: list[str], terms: set[str], cap: int, what: str, tool: str) -> list[str]:
    """Relevant lines first (stable order), capped, with a pointer to the full list."""
    if len(lines) <= cap:
        return lines
    hit = [ln for ln in lines if any(t in ln.lower() for t in terms)]
    rest = [ln for ln in lines if ln not in hit]
    kept = (hit + rest)[:cap]
    return [*kept, f"... {len(lines) - cap} more {what} not listed (call {tool})"]


CROSS_REPO_HINTS = ("across", "repos", "cross", "end to end", "end-to-end", "trace", "http",
                    "flow", "touch")  # fmt: skip

# Set by LangGraph in the config of the node that re-runs after `Command(resume=...)` (and
# only that node). Used to keep the live trace from printing that node's start twice.
# tests/unit/test_workflow.py guards it against LangGraph changes.
_RESUMING_KEY = "__pregel_resuming"


def _is_replay() -> bool:
    try:
        return bool(get_config().get("configurable", {}).get(_RESUMING_KEY))
    except RuntimeError:  # called outside a LangGraph run
        return False


NodeFn = Callable[[QAState], Awaitable[dict[str, Any]]]


@dataclass
class WorkflowDeps:
    tools: GraphTools
    trace: RunTrace
    worker_for: Callable[[str], Worker | None]  # node -> worker, None = deterministic
    max_turns: int = 12
    # USD cap per question over all its worker runs (None = no cap). Each worker run gets
    # what is left; with nothing left the retry is not started.
    max_cost_usd: float | None = None
    # Skills: the index goes into the answerer's task; it loads one with the load_skill tool.
    skills: bool = True
    # Question memory of this project (None = off, e.g. for evals: a remembered answer
    # would leak from one run of a case into the next).
    memory: QAMemory | None = None
    _all_repos: list[str] = field(default_factory=list)

    async def all_repos(self) -> list[str]:
        if not self._all_repos:
            self._all_repos = sorted(await self.tools.repo_roots())
        return self._all_repos


def _cite(item: dict[str, Any]) -> str:
    if item.get("cite"):
        return str(item["cite"])
    if item.get("repo") and item.get("path") and item.get("line_start") is not None:
        end = item.get("line_end") or item["line_start"]
        return f"[{item['repo']}/{item['path']}:L{item['line_start']}-L{end}]"
    return ""


def _usage(node: str, r: WorkerResult) -> dict[str, Any]:
    return {
        "node": node, "backend": r.backend, "model": r.model, "turns": r.turns,
        "input_tokens": r.input_tokens, "output_tokens": r.output_tokens,
        "cache_read_tokens": r.cache_read_tokens, "cache_write_tokens": r.cache_write_tokens,
        "total_tokens": r.total_tokens, "cost_usd": r.cost_usd, "seconds": r.seconds,
        "tool_calls": len(r.tool_calls), "stop_reason": r.stop_reason,
        "loops_blocked": sum(1 for c in r.tool_calls if c.get("error") == LOOP_ERROR),
    }  # fmt: skip


def _subject(plan: dict[str, Any]) -> dict[str, list[str]]:
    """What a question is about, from the planner's graph lookup (used by question memory)."""
    return {"tables": sorted(plan.get("tables", [])), "symbols": sorted(plan.get("symbols", []))}


def budget_left(cap: float | None, state: QAState) -> float | None:
    """What a question may still spend (None = no cap)."""
    if cap is None:
        return None
    spent = sum(float(r.get("cost_usd", 0.0)) for r in state.get("worker_runs", []))
    return round(max(0.0, cap - spent), 4)


def build_workflow(
    deps: WorkflowDeps, checkpointer: BaseCheckpointSaver[Any] | None = None
) -> CompiledStateGraph[QAState]:
    trace = deps.trace

    def traced(name: str, fn: NodeFn) -> Any:  # Any: LangGraph's node protocol
        async def node(state: QAState) -> dict[str, Any]:
            attempt = state.get("attempts", 0) + 1 if name == "answerer" else None
            worker = deps.worker_for(name)
            label = f"{worker.backend}:{worker.model}" if worker else "deterministic"
            if not _is_replay():  # a node re-run after an approval already showed its start
                trace.emit("node_start", node=name, attempt=attempt, worker=label)
            t0 = time.perf_counter()
            out = await fn(state)
            trace.emit("node_end", node=name, ms=round((time.perf_counter() - t0) * 1000, 1),
                       summary=out.get("_summary", ""))  # fmt: skip
            out.pop("_summary", None)
            return {**out, "path": [name]}

        return node

    async def run_worker(
        node: str, worker: Worker, task: WorkerTask, state: QAState
    ) -> WorkerResult:
        backend = f"{worker.backend}:{worker.model}"
        task.budget_usd = budget_left(deps.max_cost_usd, state)
        r = await worker.run(
            task, lambda call: trace.emit("tool_call", node=node, worker=backend, **call)
        )
        if r.stop_reason != "end_turn":
            trace.emit("worker_stopped", node=node, reason=r.stop_reason, turns=r.turns,
                       cost_usd=r.cost_usd, budget_usd=task.budget_usd)  # fmt: skip
        return r

    async def node_worker_briefing(node: str, worker: Worker, state: QAState, focus: str
                                   ) -> dict[str, Any]:  # fmt: skip
        prompt = NODE_WORKER_TASK.format(node=node, focus=focus, question=state["question"])
        r = await run_worker(node, worker, WorkerTask(
            project=state["project"], system_prompt=ANSWERER_SYSTEM, prompt=prompt,
            max_turns=deps.max_turns, node=node), state)  # fmt: skip
        lines = [ln.lstrip("-* ").strip() for ln in r.text.splitlines() if ln.strip()]
        return {"briefing": [{"node": node, "lines": lines}], "evidence": r.evidence,
                "tool_calls": r.tool_calls, "worker_runs": [_usage(node, r)],
                "_summary": f"{len(lines)} briefing lines from {r.backend}"}  # fmt: skip

    # ---- planner: what is the question about, which nodes are needed -------------------
    async def planner(state: QAState) -> dict[str, Any]:
        question = redact(state["question"]).text
        hits = await deps.tools.search_code(question, limit=15)
        symbols = [s for s in hits["results"]["symbols"]
                   if s.get("kind") in SYMBOL_KINDS][:8]  # fmt: skip
        tables = sorted({s["name"] for s in symbols if s["kind"] == "DbTable"})
        repos_all = await deps.all_repos()
        scope = sorted({s["repo"] for s in symbols if s.get("repo")}) or list(repos_all)
        hinted = any(h in question.lower() for h in CROSS_REPO_HINTS)
        reasons = []
        if tables:
            reasons.append(f"tables {', '.join(tables)}")
        if hinted:
            reasons.append("question wording")
        if len(scope) > 1:
            reasons.append("symbols in several repos")
        needs_contract = len(repos_all) > 1 and bool(reasons)
        if tables or hinted:
            scope = list(repos_all)
        if needs_contract:
            reason = "cross-repo: " + "; ".join(reasons)
        else:
            reason = f"single repo: {', '.join(scope)}"
        plan = {
            "repos": scope, "tables": tables, "needs_contract": needs_contract,
            "symbols": [s["id"] for s in symbols],
            "route": ["cartographer", *(["contract"] if needs_contract else []), "answerer"],
            "reason": reason,
        }  # fmt: skip
        approved = True
        if state.get("require_approval"):
            if not _is_replay():
                trace.emit("approval_requested", plan=plan)
            approved = bool(interrupt({"plan": plan}))
            trace.emit("approval", approved=approved)
        route = " -> ".join(["cartographer", *(["contract"] if needs_contract else []), "answerer"])
        out: dict[str, Any] = {"plan": plan, "approved": approved,
                               "_summary": f"route {route} ({reason})"}  # fmt: skip
        if deps.memory is not None and approved:
            # after the approval: this part runs once, also when the node is replayed
            recalled = deps.memory.recall(question, await deps.tools.repo_roots(),
                                          subject=_subject(plan))  # fmt: skip
            trace.emit("memory_recall", hits=[
                {"id": r.id, "question": r.question, "score": r.score, "saved_at": r.saved_at,
                 "matched_by": r.matched_by,
                 "lines": len(r.lines), "dropped_stale": r.dropped_stale,
                 "dropped_suspect": r.dropped_suspect} for r in recalled])  # fmt: skip
            if recalled:
                lines = [f'memory (accepted {r.saved_at[:10]} for "{r.question}"): {ln}'
                         for r in recalled for ln in r.lines]  # fmt: skip
                out["briefing"] = [{"node": "memory", "lines": lines}]
                out["evidence"] = [e for r in recalled for e in r.evidence]
                out["memory"] = [{"id": r.id, "score": r.score, "lines": len(r.lines)}
                                 for r in recalled]  # fmt: skip
                out["_summary"] += f"; {len(lines)} lines recalled from memory"
        return out

    # ---- cartographer: per-repo map of what the question touches -----------------------
    async def cartographer(state: QAState) -> dict[str, Any]:
        worker = deps.worker_for("cartographer")
        if worker is not None:
            focus = "entry points, functions and tables per repo"
            return await node_worker_briefing("cartographer", worker, state, focus)
        plan, lines, ev = state["plan"], [], []
        terms = focus_terms(state["question"], plan)
        for repo in plan["repos"]:
            eps = await deps.tools.list_endpoints(repo)
            ep_lines = [f"{repo}: entry point {ep['name']} ({ep.get('endpoint_kind')}), "
                        f"handled by {', '.join(ep.get('handlers', []))} {_cite(ep)}"
                        for ep in eps["results"]]  # fmt: skip
            lines += focused(ep_lines, terms, BRIEF_CAP, f"{repo} entry points", "search_code")
            ev += eps["evidence"]
            links = await deps.tools.find_cross_repo_links(repo)
            mine = [u for u in links["results"]["unresolved"] if u.get("repo") == repo]
            un_lines = [f"{repo}: UNRESOLVED {u['from']} -> {u.get('raw')} "
                        f"({u.get('reason')}) {_cite(u)}" for u in mine]  # fmt: skip
            lines += focused(un_lines, terms, BRIEF_CAP_UNRESOLVED,
                             f"{repo} unresolved links", "find_cross_repo_links")  # fmt: skip
            ev += [e for e in links["evidence"] if e["repo"] == repo]
        for sym_id in plan["symbols"]:
            out = await deps.tools.get_symbol(sym_id)
            sym = out["results"] and out["results"]["symbol"]
            if sym and sym.get("repo"):
                lines.append(f"{sym['repo']}: matches the question: {sym['kind']} "
                             f"{sym['name']} {_cite(sym)}")  # fmt: skip
                ev += out["evidence"]
        return {"briefing": [{"node": "cartographer", "lines": lines}],
                "evidence": list(iter_evidence(ev)),
                "_summary": f"{len(lines)} facts for repos {plan['repos']}"}  # fmt: skip

    # ---- contract: how the repos connect -------------------------------------------------
    async def contract(state: QAState) -> dict[str, Any]:
        worker = deps.worker_for("contract")
        if worker is not None:
            return await node_worker_briefing("contract", worker, state,
                                              "HTTP links, shared tables and unresolved links "
                                              "between repos")  # fmt: skip
        out = await deps.tools.find_cross_repo_links()
        res = out["results"]
        terms = focus_terms(state["question"], state["plan"])
        http = [f"HTTP {h.get('method') or ''} {h['from']} ({h['from_repo']}) -> "
                f"{h['to']} ({h['to_repo']}), url {h.get('url')} {_cite(h)}"
                for h in res["http_links"]]  # fmt: skip
        shared = [f"shared table {t['table']} used by "
                  f"{', '.join(f'{r}:{a}' for r, a in t['repos'].items())} {' '.join(t['cites'])}"
                  for t in res["shared_tables"]]  # fmt: skip
        unres = [f"UNRESOLVED {u['from']} -> {u.get('raw')} ({u.get('reason')}) {_cite(u)}"
                 for u in res["unresolved"]]  # fmt: skip
        lines = (focused(http, terms, BRIEF_CAP, "HTTP links", "find_cross_repo_links")
                 + focused(shared, terms, BRIEF_CAP, "shared tables", "find_db_usage")
                 + focused(unres, terms, BRIEF_CAP_UNRESOLVED, "unresolved links",
                           "find_cross_repo_links"))  # fmt: skip
        return {"briefing": [{"node": "contract", "lines": lines}],
                "evidence": list(iter_evidence(out["evidence"])),
                "_summary": f"{len(res['http_links'])} HTTP links, "
                            f"{len(res['shared_tables'])} shared tables, "
                            f"{len(res['unresolved'])} unresolved"}  # fmt: skip

    # ---- answerer: a worker answers from tools + briefing; citations enforced ----------
    async def answerer(state: QAState) -> dict[str, Any]:
        worker = deps.worker_for("answerer")
        if worker is None:
            raise ValueError("the answerer node needs a worker (claude_sdk or generic)")
        attempt = state.get("attempts", 0) + 1
        briefing = "\n".join(f"- {ln}" for b in state.get("briefing", []) for ln in b["lines"])
        prompt = ANSWERER_TASK.format(question=redact(state["question"]).text,
                                      skills=index_text() if deps.skills else "- (none)",
                                      briefing=briefing or "- (none)")  # fmt: skip
        if attempt > 1:
            prompt += ANSWERER_RETRY.format(problems=state.get("problems", ""),
                                            previous=state.get("answer", ""))  # fmt: skip
        r = await run_worker("answerer", worker, WorkerTask(
            project=state["project"], system_prompt=ANSWERER_SYSTEM, prompt=prompt,
            max_turns=deps.max_turns, node="answerer"), state)  # fmt: skip
        seen = [*state.get("evidence", []), *r.evidence]
        report = check_citations(r.text, seen)
        # "nothing found" needs no citation, but only after a real search (D34)
        searched = any(not c.get("error") and c.get("tool") != "load_skill"
                       for c in (*state.get("tool_calls", []), *r.tool_calls))  # fmt: skip
        ok, problems = judge(report, searched)
        dropped: list[str] = []
        labelled: list[str] = []
        if attempt >= MAX_ANSWER_ATTEMPTS and not ok and report.total and not report.invalid:
            # after the one retry, plain lines that still carry no citation are removed and
            # caveats are kept with a label; the rest is checked again. An invalid citation
            # still rejects the answer (D33, D34)
            r.text, dropped, labelled = drop_uncited(r.text)
            report = check_citations(r.text, seen)
            ok, problems = judge(report, searched)
            trace.emit("uncited_dropped", attempt=attempt, lines=len(dropped),
                       text=[d[:120] for d in dropped],
                       kept_as_unverified=len(labelled))  # fmt: skip
        if state.get("reject_first") and attempt == 1 and ok:
            ok, problems = False, "guardrail drill (--reject-first): first answer rejected"
        trace.emit("citation_check", attempt=attempt, passed=ok, total=report.total,
                   valid=report.valid, invalid=report.invalid, uncited=report.uncited_claims,
                   problems=problems)  # fmt: skip
        if ok and deps.memory is not None:  # only an answer that passed the check is kept
            saved = deps.memory.remember(
                state["question"], r.text, await deps.tools.repo_roots(), model=r.model,
                prompt_version=ANSWERER_VERSION, run_id=trace.run_id,
                subject=_subject(state.get("plan", {})))  # fmt: skip
            trace.emit("memory_saved", saved=saved is not None,
                       id=saved["id"] if saved else None,
                       lines=len(saved["lines"]) if saved else 0,
                       files=len(saved["files"]) if saved else 0)  # fmt: skip
        return {
            "answer": r.text, "attempts": attempt, "accepted": ok, "problems": problems,
            "citations": {"total": report.total, "valid": report.valid,
                          "invalid": report.invalid, "uncited": report.uncited_claims,
                          "dropped_uncited": [d[:120] for d in dropped],
                          "kept_unverified": [d[:120] for d in labelled],
                          "nothing_found": report.nothing_found,
                          "prompt_version": ANSWERER_VERSION},
            "evidence": r.evidence, "tool_calls": r.tool_calls,
            "worker_runs": [_usage("answerer", r)],
            "_summary": f"citations {report.valid}/{report.total}, "
                        f"{'accepted' if ok else 'rejected'}",
        }  # fmt: skip

    # ---- routing ---------------------------------------------------------------------------
    def after_planner(state: QAState) -> str:
        to = "cartographer" if state.get("approved", True) else END
        reason = "plan approved" if to != END else "plan rejected by reviewer"
        trace.emit("route", frm="planner", to=to if to != END else "END", reason=reason)
        return to

    def after_cartographer(state: QAState) -> str:
        to = "contract" if state["plan"]["needs_contract"] else "answerer"
        trace.emit("route", frm="cartographer", to=to, reason=state["plan"]["reason"])
        return to

    def after_answerer(state: QAState) -> str:
        retry = not state.get("accepted") and state.get("attempts", 0) < MAX_ANSWER_ATTEMPTS
        left = budget_left(deps.max_cost_usd, state)
        broke = retry and left is not None and left < MIN_BUDGET_USD
        retry = retry and not broke
        to = "answerer" if retry else END
        if retry:
            reason = "citation check failed: retry once"
        elif broke:
            reason = f"citation check failed, cost cap ${deps.max_cost_usd:.2f} spent: stop"
        else:
            reason = "accepted" if state.get("accepted") else "still failing after retry: stop"
        trace.emit("route", frm="answerer", to="answerer" if retry else "END", reason=reason)
        return to

    g = StateGraph(QAState)
    g.add_node("planner", traced("planner", planner))
    g.add_node("cartographer", traced("cartographer", cartographer))
    g.add_node("contract", traced("contract", contract))
    g.add_node("answerer", traced("answerer", answerer))
    g.add_edge(START, "planner")
    g.add_conditional_edges("planner", after_planner, ["cartographer", END])
    g.add_conditional_edges("cartographer", after_cartographer, ["contract", "answerer"])
    g.add_edge("contract", "answerer")
    g.add_conditional_edges("answerer", after_answerer, ["answerer", END])
    return g.compile(checkpointer=checkpointer)


async def run_question(
    app: CompiledStateGraph[QAState],
    question: str,
    *,
    project: str,
    thread_id: str,
    require_approval: bool = False,
    reject_first: bool = False,
    approve: Callable[[dict[str, Any]], bool] | None = None,
) -> dict[str, Any]:
    """Run one question to completion, answering approval interrupts via `approve`."""
    config: RunnableConfig = {"configurable": {"thread_id": thread_id}, "recursion_limit": 25}
    inputs: QAState = {
        "question": question, "project": project,
        "require_approval": require_approval, "reject_first": reject_first,
    }  # fmt: skip
    result: dict[str, Any] = await app.ainvoke(inputs, config)
    while result.get("__interrupt__"):
        payload = result["__interrupt__"][0].value
        decision = approve(payload) if approve is not None else False
        result = await app.ainvoke(Command(resume=decision), config)
    return result


def totals(state: dict[str, Any]) -> dict[str, Any]:
    runs = state.get("worker_runs", [])
    keys = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens",
            "total_tokens", "turns", "tool_calls")  # fmt: skip
    out: dict[str, Any] = {k: sum(int(r.get(k, 0)) for r in runs) for k in keys}
    out["loops_blocked"] = sum(int(r.get("loops_blocked", 0)) for r in runs)
    out["skills_loaded"] = sorted({
        str(c.get("args", {}).get("name")) for c in state.get("tool_calls", [])
        if c.get("tool") == "load_skill" and not c.get("error")})  # fmt: skip
    out["memory_lines"] = sum(int(m.get("lines", 0)) for m in state.get("memory", []))
    out["stopped"] = sorted({r["stop_reason"] for r in runs
                             if r.get("stop_reason", "end_turn") != "end_turn"})  # fmt: skip
    out["cost_usd"] = round(sum(float(r.get("cost_usd", 0.0)) for r in runs), 4)
    out["models"] = sorted({f"{r['backend']}:{r['model']}" for r in runs})
    return out
