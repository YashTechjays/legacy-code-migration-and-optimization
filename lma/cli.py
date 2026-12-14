"""LMA command line.

lma ingest  <dir>                    parse every repo under dir -> Neo4j, print counts
lma analyse <manifest.yaml>          parse repos -> graph -> Neo4j
lma links   -p <project>             cross-repo links, shared tables, unresolved
lma trace   -p <project> <entry>     deterministic feature trace (no LLM)
lma ask     -p <project> "question"  orchestrator answer with checked citations
lma mcp     -p <project>             MCP server over stdio
lma demo [dir]                       ingest demo-targets/, then ask the 3 demo questions
lma doctor                           pre-demo checks (Neo4j, project, Claude login)
lma eval [--cases ...week3.yaml]     golden set: code-based pass/fail, agent vs no-agent baseline
lma eval-report <run.json>...        Markdown tables from eval results (per model, per tag)
lma eval-repeats <run.json>...       spread over repeats: CIs, pass^k, flaky cases
lma eval-failures <run.json>...      failed trials sorted into failure categories, with counts
lma eval-judge <run.json>...         LLM judge on saved answers + agreement with the code checks
lma eval-labels <sheet.csv>          human label sheet for the judge (--make), then the agreement
lma eval-replay <run.json>...        saved answers scored again with the checks now (offline)
lma eval-gate                        regression gate: floors of lma/evals/gate.yaml (offline)
lma ui                               demo web page on http://127.0.0.1:8420 (live runs + evidence)
lma fetch <dir> [--packages]         clone the manifest's git repos (+ NuGet packages)
lma triage <dir> --solution <sln>    .NET triage: reuse/refactor/rewrite per project + hotspots
lma verify-graph <dir>               call edges vs the compiler, second build, Neo4j read-back
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import sys
import time
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from typing import Annotated, Any, TypeVar

import typer
from mcp.server.fastmcp.exceptions import ToolError
from neo4j.exceptions import ServiceUnavailable
from psycopg import OperationalError
from rich.console import Console
from rich.markdown import Markdown
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from lma.agents.orchestrator import Answer, Orchestrator
from lma.agents.trace import RunTrace
from lma.agents.workers import WorkerUnavailable
from lma.agents.workflow.session import QuestionOutcome, SessionOptions, run_session
from lma.config import get_settings
from lma.evals import failures as eval_failures
from lma.evals import gate as eval_gate
from lma.evals import judge as eval_judge
from lma.evals import replay as eval_replay
from lma.evals.golden import Case, CaseScore, load_cases, summarise
from lma.evals.metrics import (
    case_metrics,
    common_subset,
    failure_table,
    markdown_tables,
    merge_runs,
    summarise_run,
)
from lma.evals.repeats import markdown as repeats_markdown
from lma.evals.repeats import repeat_report, stratified_sample
from lma.gateway.base import GatewayError
from lma.gateway.claude_code import AuthError, claude_login_status
from lma.gateway.gateway import ModelGateway
from lma.graph.build import BuildReport, build_project
from lma.graph.store import GraphStore
from lma.graph.summary import ingest_counts
from lma.ingest.manifest import Manifest, discover_manifest, load_manifest
from lma.ir import EdgeKind, IRGraph, NodeKind
from lma.log import configure_logging
from lma.mcp_server.tools import GraphTools

app = typer.Typer(add_completion=False, no_args_is_help=True, help="Legacy Migration Agent")
console = Console()
T = TypeVar("T")

DEMO_MANIFEST = (
    Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "acme" / "manifest.yaml"
)
DEMO_QUESTION = "Where is order checkout handled and what does it touch across repos?"
REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_TARGETS = REPO_ROOT / "demo-targets"
RUNS_DIR = REPO_ROOT / "runs"
GOLDEN = REPO_ROOT / "lma" / "evals" / "golden.yaml"
DEMO_QUESTIONS = [
    "What touches the orders table, across all repos?",
    "Trace checkout: what happens end to end?",
    "After checkout, which function actually notifies the customer? "
    "What does notify_customer() call?",
    "Why is the monthly revenue report slow and how would you optimize it?",
]

ProjectOpt = Annotated[str, typer.Option("--project", "-p", envvar="LMA_PROJECT")]
WorkerOpt = Annotated[
    str | None,
    typer.Option("--worker", help="worker backend for LLM nodes: claude_sdk | generic"),
]
ModelOpt = Annotated[
    str | None,
    typer.Option("--model", help="model for that worker, e.g. openai:gpt-5.1, ollama:qwen3"),
]
CheckpointOpt = Annotated[
    str | None, typer.Option("--checkpointer", help="postgres (default) | memory")
]
ApproveOpt = Annotated[
    bool, typer.Option("--approve", help="human approval gate after the planner")
]
RejectFirstOpt = Annotated[
    bool, typer.Option(help="guardrail drill: reject each first answer, force one retry")
]
SkillsOpt = Annotated[
    bool, typer.Option("--skills/--no-skills", help="offer the skill library to the answerer")
]
MemoryOpt = Annotated[
    bool,
    typer.Option("--memory/--no-memory", help="recall and save accepted answers of this project"),
]


@app.callback()
def _main(verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False) -> None:
    configure_logging("INFO" if verbose else "WARNING", json=False)


def _with_tools(project: str, fn: Callable[[GraphTools], Awaitable[T]]) -> T:
    async def run() -> T:
        store = GraphStore.from_settings(get_settings())
        try:
            return await fn(GraphTools(store, project))
        finally:
            await store.close()

    return asyncio.run(run())


def _print_report(report: BuildReport, loaded: dict[str, Any] | None) -> None:
    t = Table(title=f"project {report.project}: static analysis")
    for col in ("repo", "files", "php", "parse errors", "calls resolved", "unresolved"):
        t.add_column(col)
    for repo, s in report.repos.items():
        if repo.startswith("_"):
            continue
        t.add_row(
            repo, str(s["files"]), str(s["php_files"]), str(s["parse_errors"]),
            str(s["calls_resolved"]), str(s["calls_unresolved"] + s["includes_unresolved"]),
        )  # fmt: skip
    console.print(t)
    console.print(f"nodes: {report.node_counts}")
    console.print(f"edges: {report.edge_counts}")
    console.print(f"cross-repo HTTP: {report.repos['_links']}   ({report.duration_s}s)")
    if report.tables_not_in_schema:
        console.print(f"[yellow]tables used in code but missing from schema: "
                      f"{report.tables_not_in_schema}[/]")  # fmt: skip
    if loaded:
        console.print(f"[green]{escape(_loaded_text(loaded))}[/]")


async def _load(
    m: Manifest, load: bool, full: bool = False
) -> tuple[IRGraph, BuildReport, dict[str, Any] | None]:
    """Parse the project and write it to Neo4j: only what changed, or everything (`full`)."""
    g, report = build_project(m)
    if not load:
        return g, report, None
    store = GraphStore.from_settings(get_settings())
    try:
        if full:
            return g, report, await store.replace_project(m.project, g)
        return g, report, await store.sync_project(m.project, g)
    finally:
        await store.close()


async def _analyse(manifest: Path, load: bool) -> tuple[BuildReport, dict[str, Any] | None]:
    _, report, loaded = await _load(load_manifest(manifest), load)
    return report, loaded


@app.command()
def analyse(
    manifest: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    load: Annotated[bool, typer.Option(help="write the graph to Neo4j")] = True,
) -> None:
    """Parse every repo in the manifest and (re)build the project graph."""
    report, loaded = asyncio.run(_analyse(manifest, load))
    _print_report(report, loaded)


MAX_LISTED = 12


def _loaded_text(loaded: dict[str, Any]) -> str:
    """One line on what the ingest wrote: a full load, or what an incremental one changed."""
    base = f"Neo4j holds {loaded['nodes']} nodes, {loaded['edges']} edges"
    sync = loaded.get("sync")
    if sync is None:
        return f"{base} (full reload)"
    if sync.get("mode") == "full":
        return f"{base} (full load: {sync.get('reason')})"
    n = [sync[f"nodes_{k}"] for k in ("added", "changed", "removed")]
    e = [sync[f"edges_{k}"] for k in ("added", "changed", "removed")]
    files = sync.get("files_changed", [])
    shown = ", ".join(files[:5]) + (f", +{len(files) - 5} more" if len(files) > 5 else "")
    tail = f"; files: {shown}" if files else ""
    return (f"{base}; incremental: nodes +{n[0]} ~{n[1]} -{n[2]} "
            f"({sync['nodes_unchanged']} untouched), edges +{e[0]} ~{e[1]} -{e[2]} "
            f"({sync['edges_unchanged']} untouched){tail}")  # fmt: skip


def _print_ingest(g: IRGraph, report: BuildReport, loaded: dict[str, Any] | None) -> None:
    c = ingest_counts(g)
    t = Table(title=f"lma ingest: project {report.project!r}", show_header=False)
    rows = [
        ("repos", c.repos), ("files", c.files), ("functions", c.functions),
        ("endpoints", c.endpoints), ("tables", c.tables),
        ("cross-repo links", f"{c.cross_repo_links}  ({c.cross_repo_http_links} HTTP, "
                             f"{c.shared_tables} shared tables)"),
        ("UNRESOLVED edges", c.unresolved_edges),
    ]  # fmt: skip
    if c.views or c.stored_procs or c.reports:
        rows.insert(5, ("views / procs / reports", f"{c.views} / {c.stored_procs} / {c.reports}"))
    modules, packages = g.by_kind(NodeKind.MODULE), g.by_kind(NodeKind.PACKAGE)
    if modules:
        rows.insert(3, (".NET projects / packages", f"{len(modules)} / {len(packages)}"))
    for k, v in rows:
        t.add_row(k, str(v))
    console.print(t)
    http, unresolved = g.edges_of(EdgeKind.CALLS_HTTP), g.edges_of(EdgeKind.UNRESOLVED)
    for e in http[:MAX_LISTED]:
        ev = e.evidence.cite() if e.evidence else "?"
        console.print(f"  [cyan]HTTP[/] {g.nodes[e.src].name} -> {g.nodes[e.dst].name}"
                      f"  ({g.nodes[e.dst].repo})  {escape(ev)}")  # fmt: skip
    for e in unresolved[:MAX_LISTED]:
        ev = e.evidence.cite() if e.evidence else "?"
        console.print(f"  [yellow]UNRESOLVED[/] {g.nodes[e.src].name} -> "
                      f"{g.nodes[e.dst].name} ({e.props.get('reason')})  {escape(ev)}")  # fmt: skip
    hidden = max(0, len(http) - MAX_LISTED) + max(0, len(unresolved) - MAX_LISTED)
    if hidden:
        console.print(f"  [dim]... {hidden} more (lma links -p {report.project})[/]")
    for name, st in report.repos.items():
        if name.startswith("_"):
            continue
        if st.get("dotnet_error"):
            console.print(f"  [yellow]WARN {name}: {st['cs_files']} C# files listed but not "
                          f"parsed: {escape(st['dotnet_error'])}[/]")  # fmt: skip
        elif st.get("cs_files"):
            console.print(f"  [dim]{name}: {st['cs_files']} C# files via Roslyn, "
                          f"{st.get('parse_errors', 0)} parse errors, {st['types']} types, "
                          f"{st['methods']} methods, {st['routes']} routes, calls "
                          f"{st['calls_resolved']} resolved (semantic), SQL statements "
                          f"{st['sql_statements']}, HTTP calls {st['http_calls']}[/]")  # fmt: skip
        if not st.get("php_files"):
            continue
        console.print(f"  [dim]{name}: {st['php_files']} PHP files, {st.get('parse_errors', 0)} "
                      f"parse errors, calls {st.get('calls_resolved', 0)} resolved / "
                      f"{st.get('calls_unresolved', 0)} unresolved, includes "
                      f"{st.get('includes_resolved', 0)} / {st.get('includes_unresolved', 0)}, "
                      f"SQL via constants {st.get('sql_tables_via_constants', 0)}[/]")  # fmt: skip
    where = _loaded_text(loaded) if loaded else "not loaded (--no-load)"
    console.print(f"[dim]parse+link {report.duration_s}s; {where}[/]")


@app.command()
def ingest(
    root: Annotated[Path, typer.Argument(exists=True, file_okay=False)],
    load: Annotated[bool, typer.Option(help="write the graph to Neo4j")] = True,
    full: Annotated[
        bool,
        typer.Option(
            "--full",
            help="delete and reload the project instead of writing only "
            "what changed (also removes Feature nodes and verdicts)",
        ),
    ] = False,
) -> None:
    """Parse every repo under ROOT (manifest.yaml if present) into the project graph.
    Neo4j gets only the nodes and edges that changed since the last ingest."""
    t0 = time.monotonic()
    try:
        manifest = discover_manifest(root, get_settings().lma_workspace_root)
        g, report, loaded = asyncio.run(_load(manifest, load, full))
    except ServiceUnavailable as e:
        console.print("[red]Neo4j is not reachable: run `make up`[/]")
        raise typer.Exit(2) from e
    except FileNotFoundError as e:
        console.print(f"[red]{escape(str(e))}[/]")
        raise typer.Exit(2) from e
    _print_ingest(g, report, loaded)
    console.print(f"[dim]total {time.monotonic() - t0:.2f}s[/]")


@app.command()
def fetch(
    root: Annotated[Path, typer.Argument(exists=True, file_okay=False)],
    packages: Annotated[
        bool,
        typer.Option(
            "--packages",
            help="also download the NuGet packages the .NET projects declare "
            "(network: the NuGet feed only; lib/ folders only)",
        ),
    ] = False,
) -> None:
    """Clone the manifest's git repos (pinned) into the workspace. Read-only after."""
    from lma.ingest.git import GitError, fetch_repos

    manifest = discover_manifest(root, get_settings().lma_workspace_root)
    try:
        results = fetch_repos(manifest)
    except GitError as e:
        console.print(f"[red]{escape(str(e))}[/]")
        raise typer.Exit(2) from e
    if not results:
        console.print("no git repos in the manifest")
    for r in results:
        state = "cloned" if r.cloned else "already there"
        console.print(f"  {r.url} @ {r.ref} -> {r.path}  [dim]{r.commit_sha[:12]} ({state})[/]")
    if packages:
        _restore_packages(manifest)


def _restore_packages(manifest: Manifest) -> None:
    from lma.adapters.dotnet.projects import load_projects
    from lma.adapters.dotnet.semantic import packages_dir_for
    from lma.ingest.nuget import restore

    wanted = {(k.id, k.version) for spec in manifest.repos if spec.language == "dotnet"
              for p in load_projects(manifest.repo_root(spec)) for k in p.packages
              if k.version}  # fmt: skip
    if not wanted:
        console.print("no NuGet packages declared")
        return
    feed = get_settings().lma_nuget_url
    dest = packages_dir_for(manifest)
    console.print(f"NuGet: {len(wanted)} packages from {feed} -> {dest}")
    res = restore(wanted, dest, feed)
    console.print(f"  restored {len(res.restored)}, already there {len(res.already)}, "
                  f"failed {len(res.failed)}")  # fmt: skip
    for label, why in sorted(res.failed.items())[:MAX_LISTED]:
        console.print(f"  [yellow]failed[/] {escape(label)}: {escape(why)}")


@app.command()
def links(project: ProjectOpt, repo: str | None = None) -> None:
    """Cross-repo HTTP links, shared tables and unresolved links."""
    out = _with_tools(project, lambda t: t.find_cross_repo_links(repo))
    console.print_json(json.dumps(out["results"]))


@app.command()
def trace(project: ProjectOpt, entry: str) -> None:
    """Deterministic trace from an entry point (no LLM)."""
    out = _with_tools(project, lambda t: t.trace_feature(entry))
    res = out["results"]
    if res is None:
        console.print(f"[red]{out.get('notes')}[/]")
        raise typer.Exit(1)
    console.print(f"[bold]entry[/] {res['entry']['id']}   repos: {res['repos_involved']}")
    for s in res["steps"]:
        if s["rel"] in ("CALLS", "CALLS_HTTP", "EXPOSES", "READS", "WRITES", "UNRESOLVED"):
            extra = f" ({s.get('reason') or s.get('method') or ''})" if s["rel"] in (
                "UNRESOLVED", "CALLS_HTTP") else ""  # fmt: skip
            console.print(f"  {s['from']}  -[{s['rel']}]->  {s['to']}{extra}")
    console.print(f"[bold]tables[/] {res['tables']}")
    console.print(f"[bold]same-table coupling[/] {res['other_code_touching_same_tables']}")
    console.print(f"[dim]{len(out['evidence'])} evidence spans[/]")


def _render_answer(ans: Answer) -> None:
    console.print(Panel(Markdown(ans.text or "_(no answer text)_"), title=ans.question))
    c, u = ans.citations, ans.loop.usage
    status = "[green]PASS[/]" if c.ok and not c.uncited_claims else "[yellow]REVIEW[/]"
    console.print(
        f"citation check {status}: {c.valid}/{c.total} citations match tool evidence"
        f" (precision {c.precision:.0%}); uncited claim lines: {len(c.uncited_claims)}"
    )
    for bad in c.invalid:
        console.print(f"  [red]not backed by evidence:[/] {bad}")
    for claim in c.uncited_claims[:5]:
        console.print(f"  [yellow]uncited:[/] {claim}")
    console.print(
        f"[dim]model {ans.loop.model} | {ans.prompt_version} | stop {ans.loop.stop_reason} | "
        f"turns {ans.loop.turns} | tools {[n for n, _ in ans.loop.tool_calls]} | "
        f"tokens in/out {u.input_tokens}/{u.output_tokens} | ${u.cost_usd:.4f} | "
        f"redactions {ans.loop.redactions}[/]"
    )


async def _ask(project: str, question: str) -> Answer:
    s = get_settings()
    gateway = ModelGateway.from_settings(s)
    store = GraphStore.from_settings(s)
    try:
        orch = Orchestrator(GraphTools(store, project), gateway, max_turns=s.lma_max_agent_turns)
        return await orch.ask(question)
    finally:
        await store.close()


@app.command()
def ask(
    project: ProjectOpt,
    question: str,
    worker: WorkerOpt = None,
    model: ModelOpt = None,
    checkpointer: CheckpointOpt = None,
    approve: ApproveOpt = False,
    reject_first: RejectFirstOpt = False,
    engine: Annotated[
        str, typer.Option(help="workflow = LangGraph workflow; gateway = legacy Messages API")
    ] = "workflow",
    max_cost: Annotated[
        float | None,
        typer.Option(help="USD cap for this question (default LMA_MAX_COST_USD_PER_RUN)"),
    ] = None,
    skills: SkillsOpt = True,
    memory: MemoryOpt = True,
    as_json: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Answer a question through the workflow, with citations checked against evidence."""
    if engine == "workflow":
        opts = SessionOptions(worker=worker, model=model, checkpointer=checkpointer,
                              reject_first=reject_first, require_approval=approve,
                              approve=_confirm_plan, max_cost_usd=max_cost,
                              skills=skills, memory=memory)  # fmt: skip
        _run_workflow(project, [question], opts)
        return
    t0 = time.monotonic()
    try:
        ans = asyncio.run(_ask(project, question))
    except GatewayError as e:
        console.print(f"[red]model gateway:[/] {e}")
        raise typer.Exit(2) from e
    if as_json:
        payload: dict[str, Any] = {
            "question": ans.question, "answer": ans.text, "citations_valid": ans.citations.valid,
            "citations_total": ans.citations.total, "invalid": ans.citations.invalid,
            "uncited_claims": ans.citations.uncited_claims, "model": ans.loop.model,
            "cost_usd": ans.loop.usage.cost_usd, "tool_calls": ans.loop.tool_calls,
        }  # fmt: skip
        console.print_json(json.dumps(payload, default=str))
    else:
        _render_answer(ans)
        console.print(f"[dim]wall clock {time.monotonic() - t0:.1f}s[/]")


# --- LangGraph workflow (demo slice) ------------------------------------------------------


def _print_event(rec: dict[str, Any]) -> None:
    ev = rec["event"]
    if ev == "question":
        console.rule(f"Q{rec['index']}. {escape(rec['question'])}")
    elif ev == "run_start":
        nodes = " · ".join(f"{n}={w}" for n, w in rec["nodes"].items())
        console.print(f"[dim]workflow: {nodes} · checkpointer {rec['checkpointer']}[/]")
    elif ev == "node_start":
        attempt = f" (attempt {rec['attempt']})" if rec.get("attempt") else ""
        console.print(f"[bold blue]▶ {rec['node']}{attempt}[/] [dim]{rec['worker']}[/]")
    elif ev == "node_end":
        console.print(f"  [dim]done in {rec['ms']} ms: {escape(str(rec.get('summary', '')))}[/]")
    elif ev == "route":
        console.print(f"  [blue]→ {rec['to']}[/] [dim]({escape(str(rec['reason']))})[/]")
    elif ev == "tool_call":
        args = escape(json.dumps(rec["args"], ensure_ascii=False))
        red = f" · [magenta]{rec['redactions']} redacted[/]" if rec.get("redactions") else ""
        err = f" · [red]{rec['error']}[/]" if rec.get("error") else ""
        console.print(f"    [cyan]tool[/] [bold]{rec['tool']}[/] {args} -> "
                      f"{rec['result_chars']:,} chars · {rec['latency_ms']} ms · "
                      f"{rec['evidence']} evidence spans{red}{err}")  # fmt: skip
    elif ev == "memory_recall":
        for h in rec["hits"]:
            stale = f", {h['dropped_stale']} stale dropped" if h["dropped_stale"] else ""
            how = f"by {h.get('matched_by', 'words')}, similarity {h['score']}{stale}"
            src = f'"{escape(h["question"])}" ({how})'
            console.print(f"  [magenta]memory:[/] {h['lines']} lines from the answer to {src}")
    elif ev == "memory_saved":
        if rec["saved"]:
            console.print(f"  [magenta]memory:[/] saved {rec['lines']} cited lines "
                          f"({rec['files']} files hashed) as {rec['id']}")  # fmt: skip
    elif ev == "worker_stopped":
        spent = f"${rec['cost_usd']:.3f} of ${rec.get('budget_usd')}"
        console.print(f"  [yellow]worker stopped by a cap: {rec['reason']}[/] "
                      f"[dim](turns {rec['turns']}, {spent})[/]")  # fmt: skip
    elif ev == "citation_check":
        if rec["passed"]:
            console.print(
                f"  [green]citation check (attempt {rec['attempt']}): PASS[/] "
                f"{rec['valid']}/{rec['total']} citations match tool evidence"
            )
        else:
            console.print(f"  [red]citation check (attempt {rec['attempt']}): REJECTED[/] "
                          f"{escape(rec['problems'])}")  # fmt: skip
    elif ev == "approval_requested":
        console.print(f"  [yellow]approval gate: plan {escape(json.dumps(rec['plan']))}[/]")


def _render_outcome(o: QuestionOutcome) -> None:
    st, t = o.state, o.totals
    if "answer" not in st:
        console.print("[yellow]stopped before answering (plan not approved)[/]")
        return
    ok = bool(st.get("accepted"))
    body = Markdown(st.get("answer") or "_(no answer text)_")
    console.print(Panel(body, title=escape(o.question), border_style="green" if ok else "red"))
    if not ok and "budget_exceeded" in t.get("stopped", []):
        console.print("[red]guardrail: stopped by the cost cap before an answer passed the "
                      "citation check; treat as unverified (raise --max-cost)[/]")  # fmt: skip
    elif not ok:
        console.print("[red]guardrail: answer still fails the citation check after one retry; "
                      "treat as unverified[/]")  # fmt: skip
    c = st.get("citations", {})
    console.print(
        f"[bold]question totals:[/] {o.seconds:.1f}s · path {' → '.join(st.get('path', []))} · "
        f"{t['tool_calls']} tool calls · {t['turns']} model turns · tokens {t['total_tokens']:,} "
        f"(in {t['input_tokens']:,} / out {t['output_tokens']:,} / cache read "
        f"{t['cache_read_tokens']:,} / cache write {t['cache_write_tokens']:,}) · "
        f"~${t['cost_usd']:.3f} API-equivalent · citations {c.get('valid', 0)}/{c.get('total', 0)}"
        f" · {', '.join(t['models'])}"
        f" · skills {', '.join(t.get('skills_loaded', [])) or 'none'}"
        f" · memory lines {t.get('memory_lines', 0)}"
    )


def _confirm_plan(payload: dict[str, Any]) -> bool:
    plan = payload.get("plan", {})
    console.print(f"[yellow]plan: route {' -> '.join(plan.get('route', []))}, repos "
                  f"{plan.get('repos')}, reason: {plan.get('reason')}[/]")  # fmt: skip
    return typer.confirm("approve this plan?", default=True)


SHORT = {"planner": "plan", "cartographer": "carto", "contract": "contract", "answerer": "answer"}


def _run_workflow(project: str, questions: list[str], opts: SessionOptions) -> None:
    trace = RunTrace(RUNS_DIR, _print_event)
    s = get_settings()
    opts.cwd = opts.cwd or RUNS_DIR
    t0 = time.monotonic()

    async def go() -> list[QuestionOutcome]:
        return await run_session(s, project, questions, trace, opts, on_outcome=_render_outcome)

    try:
        results = asyncio.run(go())
    except WorkerUnavailable as e:
        trace.emit("skipped", reason=str(e))
        console.print(f"[yellow]skipped: {escape(str(e))}[/]")
        raise typer.Exit(0) from e
    except AuthError as e:
        trace.emit("error", kind="auth", message=str(e))
        console.print(f"[red]AUTH: {escape(str(e))}[/]")
        raise typer.Exit(3) from e
    except GatewayError as e:
        trace.emit("error", kind="model", message=str(e))
        console.print(f"[red]model: {escape(str(e))}[/]")
        raise typer.Exit(2) from e
    except ServiceUnavailable as e:
        console.print("[red]Neo4j is not reachable: run `make up`[/]")
        raise typer.Exit(2) from e
    except OperationalError as e:
        console.print("[red]Postgres (checkpointer) is not reachable: run `make up`, or pass "
                      "--checkpointer memory[/]")  # fmt: skip
        raise typer.Exit(2) from e
    wall = round(time.monotonic() - t0, 1)
    trace.emit("run_end", seconds=wall, questions=len(results),
               accepted=sum(bool(r.state.get("accepted")) for r in results))  # fmt: skip
    if len(results) > 1:
        t = Table(title="run summary")
        for col in ("question", "path", "verified", "tools", "tokens", "seconds"):
            t.add_column(col)
        for r in results:
            path = "→".join(SHORT.get(n, n) for n in r.state.get("path", []))
            t.add_row(escape(r.question[:56]), path, "yes" if r.state.get("accepted") else "NO",
                      str(r.totals["tool_calls"]), f"{r.totals['total_tokens']:,}",
                      f"{r.seconds:.1f}")  # fmt: skip
        console.print(t)
    shown = (
        trace.path.relative_to(REPO_ROOT) if trace.path.is_relative_to(REPO_ROOT) else trace.path
    )
    console.print(f"[dim]trace saved to {shown} (wall {wall}s)[/]")


def _eval_printer(rec: dict[str, Any]) -> None:
    if rec["event"] == "question":
        console.print(f"[dim]… {escape(rec['question'][:90])}[/]")
    elif rec["event"] == "citation_check" and not rec["passed"]:
        console.print(f"  [yellow]citation check rejected attempt {rec['attempt']}; retrying[/]")


def _write_skip(dest: Path, cases_file: Path, model: str, worker: str | None, reason: str) -> None:
    """A result file for a run that could not start (missing key, server down)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    rel = cases_file.relative_to(REPO_ROOT) if cases_file.is_relative_to(REPO_ROOT) else cases_file
    dest.write_text(json.dumps({"cases_file": str(rel), "model": model, "worker": worker,
                                "skipped": reason, "cases": []}, indent=1))  # fmt: skip
    console.print(f"[dim]skip recorded in {dest}[/]")


class EvalBudgetExceeded(Exception):
    """`lma eval --max-cost`: the run stopped after the case that crossed the cap."""


def _run_eval_cases(
    cases: list[Case], opts: SessionOptions, trace: RunTrace, rows: list[dict[str, Any]],
    max_cost: float | None = None, repeat: int = 1,
) -> None:  # fmt: skip
    """Run the cases (one workflow session per project), scoring each answer into `rows`
    as it arrives (tagged with `repeat`). With `max_cost`, raise EvalBudgetExceeded after
    the case that takes the run's API-equivalent cost (all rows so far, every repeat) over
    the cap; the rows scored so far stay in `rows`."""
    s = get_settings()
    spent = sum(float(r.get("cost_usd") or 0.0) for r in rows)
    for project in dict.fromkeys(c.project for c in cases):
        group = iter([c for c in cases if c.project == project])

        def on_outcome(o: QuestionOutcome, group: Iterator[Case] = group) -> None:
            nonlocal spent
            case = next(group)
            st = o.state
            briefing = "\n".join(ln for b in st.get("briefing", []) for ln in b["lines"])
            answer = st.get("answer") or ""
            agent = case_metrics(case, answer, bool(st.get("accepted")))
            base = case_metrics(case, briefing, None)
            cost = float(o.totals.get("cost_usd") or 0.0)
            rows.append({
                "id": case.id, "repeat": repeat, "project": case.project,
                "tags": list(case.tags),
                "question": case.question, "agent_pass": agent["pass"],
                "agent_failures": agent["failures"], "baseline_pass": base["pass"],
                "baseline_failures": base["failures"], "attempts": st.get("attempts"),
                "citations": st.get("citations", {}), "seconds": round(o.seconds, 1),
                "tokens": o.totals.get("total_tokens"), "tool_calls": o.totals.get("tool_calls"),
                "cost_usd": cost, "cost_usd_api_equivalent": cost,
                "models": o.totals.get("models"), "answer": answer,
                "agent": agent, "baseline": base,
                # for lma/evals/failures.py and the cost-per-step table
                "tools": [{"tool": c.get("tool"), "args": c.get("args"),
                           "error": c.get("error"), "evidence": c.get("evidence")}
                          for c in st.get("tool_calls", [])],
                "evidence_paths": sorted({f"{e.get('repo')}/{e.get('path')}"
                                          for e in st.get("evidence", []) if e.get("path")}),
                "stopped": o.totals.get("stopped"),
                "loops_blocked": o.totals.get("loops_blocked"),
                "steps": [{k: r.get(k) for k in ("node", "turns", "tool_calls", "cost_usd",
                                                 "seconds", "total_tokens", "stop_reason")}
                          for r in st.get("worker_runs", [])],
            })  # fmt: skip
            spent += cost
            mark = "[green]PASS[/]" if agent["pass"] else "[red]FAIL[/]"
            console.print(f"  {mark} {case.id} #{repeat} ({o.seconds:.1f}s, ${cost:.3f}, "
                          f"run ${spent:.2f})"
                          + (f" [red]{escape('; '.join(agent['failures']))}[/]"
                             if agent["failures"] else ""))  # fmt: skip
            if max_cost is not None and spent > max_cost:
                raise EvalBudgetExceeded(f"spent ${spent:.2f} > --max-cost ${max_cost:.2f}")

        qs = [c.question for c in cases if c.project == project]
        tagged = dataclasses.replace(opts, thread_tag=f"r{repeat}") if repeat > 1 else opts
        asyncio.run(run_session(s, project, qs, trace, tagged, on_outcome=on_outcome))


def _root_error(e: BaseException) -> str:
    """Innermost error of nested exception groups, as `Type: message` (first line)."""
    while isinstance(e, BaseExceptionGroup) and e.exceptions:
        e = e.exceptions[0]
    return f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}"[:300]


@app.command("eval")
def eval_golden(
    cases_file: Annotated[
        Path,
        typer.Option(
            "--cases",
            exists=True,
            dir_okay=False,
            help="golden.yaml (13 cases, Week 1) or week3.yaml (Week 3 set)",
        ),
    ] = GOLDEN,
    only: Annotated[
        list[str] | None, typer.Option("--only", help="case id, project or tag (repeatable)")
    ] = None,
    worker: WorkerOpt = None,
    model: ModelOpt = None,
    checkpointer: CheckpointOpt = None,
    max_cost: Annotated[
        float | None,
        typer.Option(
            "--max-cost",
            help="stop once the run's API-equivalent cost passes this "
            "many USD (partial results are written)",
        ),
    ] = None,
    out: Annotated[
        Path | None, typer.Option(help="results JSON (default runs/eval-<ts>.json)")
    ] = None,
    repeats: Annotated[
        int, typer.Option("--repeats", min=1, max=20, help="run every selected case N times")
    ] = 1,
    same_cases: Annotated[
        list[Path] | None,
        typer.Option(
            "--same-cases",
            exists=True,
            dir_okay=False,
            help="keep only the case ids found in these `lma eval` result JSONs",
        ),
    ] = None,
    sample: Annotated[
        int | None,
        typer.Option("--sample", min=1, help="stratified sample of N cases (by project)"),
    ] = None,
    seed: Annotated[int, typer.Option(help="seed of --sample")] = 1,
    skills: SkillsOpt = True,
) -> None:
    """Golden set: each case runs through the workflow; code-based checks score the answer
    and, as a no-agent baseline, the deterministic graph briefing alone. Also reports
    citation precision, cross-repo link recall, cost and latency (lma/evals/metrics.py).
    With --repeats N each case runs N times (`lma eval-repeats` reports the spread)."""
    cases = load_cases(cases_file)
    if only:
        cases = [c for c in cases if c.id in only or c.project in only or set(c.tags) & set(only)]
    if same_cases:
        keep = {r["id"] for f in same_cases
                for r in json.loads(f.read_text(encoding="utf-8")).get("cases", [])}  # fmt: skip
        cases = [c for c in cases if c.id in keep]
    if sample:
        cases = stratified_sample(cases, sample, seed)
    if not cases:
        console.print("[yellow]no cases selected[/]")
        raise typer.Exit(1)
    trace = RunTrace(RUNS_DIR, _eval_printer)
    # memory stays off: a remembered answer would leak from one run of a case into the next
    opts = SessionOptions(worker=worker, model=model, checkpointer=checkpointer, cwd=RUNS_DIR,
                          skills=skills, memory=False)  # fmt: skip
    stamp = time.strftime("%Y%m%dT%H%M%S")
    dest = out or RUNS_DIR / f"eval-{stamp}.json"
    t0 = time.monotonic()
    rows: list[dict[str, Any]] = []
    stopped = None
    try:
        for rep in range(1, repeats + 1):
            if repeats > 1:
                console.print(f"[bold]repeat {rep}/{repeats}[/]")
            _run_eval_cases(cases, opts, trace, rows, max_cost, repeat=rep)
    except EvalBudgetExceeded as e:
        stopped = str(e)
        console.print(f"[yellow]stopped: {escape(stopped)}; writing partial results[/]")
    except WorkerUnavailable as e:
        # e.g. no GEMINI_API_KEY: record the skip (no cases, nothing spent) and exit 0, so a
        # script that runs several models goes on with the next one
        reason = str(e)
        console.print(f"[yellow]skipped {escape(model or worker or 'run')}: {escape(reason)}[/]")
        _write_skip(dest, cases_file, model or get_settings().lma_default_model, worker, reason)
        raise typer.Exit(0) from e
    except AuthError as e:
        console.print(f"[red]AUTH: {escape(str(e))}[/]")
        raise typer.Exit(3) from e
    except (GatewayError, ServiceUnavailable, OperationalError) as e:
        console.print(f"[red]{type(e).__name__}: {escape(str(e))}; run `make up` / `lma doctor`[/]")
        raise typer.Exit(2) from e
    except Exception as e:
        # e.g. the provider answers 503 after the retries: the finished cases are paid for,
        # so they are written out; the case that failed is not scored and its cost is unknown
        if not rows:
            raise
        stopped = f"error after {len(rows)} cases: {_root_error(e)}"
        console.print(f"[red]stopped: {escape(stopped)}; writing partial results[/]")
    wall = round(time.monotonic() - t0, 1)

    def _summary(key: str) -> dict[str, Any]:
        return summarise([CaseScore(r["id"], r[key]) for r in rows])

    tags = sorted({t for r in rows for t in r["tags"]})
    by_tag = {t: {"agent": sum(r["agent_pass"] for r in rows if t in r["tags"]),
                  "baseline": sum(r["baseline_pass"] for r in rows if t in r["tags"]),
                  "total": sum(t in r["tags"] for r in rows)} for t in tags}  # fmt: skip
    table = Table(title=f"golden set ({len(rows)} cases, {wall}s)")
    for col in ("case", "tags", "agent", "baseline (no agent)", "tries", "s", "tokens", "USD"):
        table.add_column(col)
    for r in rows:
        table.add_row(r["id"], ",".join(r["tags"]), "PASS" if r["agent_pass"] else "FAIL",
                      "pass" if r["baseline_pass"] else "fail", str(r["attempts"]),
                      f"{r['seconds']:.1f}", f"{r['tokens'] or 0:,}",
                      f"{r['cost_usd']:.3f}")  # fmt: skip
    console.print(table)
    agent, base = _summary("agent_pass"), _summary("baseline_pass")
    metrics = summarise_run(rows)
    m = metrics["overall"]["agent"]
    models = sorted({x for r in rows for x in (r.get("models") or [])})
    console.print(f"[bold]agent {agent['passed']}/{agent['total']}[/] · no-agent baseline "
                  f"{base['passed']}/{base['total']} · citation precision "
                  f"{m['citation_precision']['rate']} · link recall {m['link_recall']['rate']} · "
                  f"${m['cost_usd']:.2f} API-equivalent · median {m['latency_s']['median']}s · "
                  f"{', '.join(models)} · by tag: "
                  + ", ".join(f"{t} {v['agent']}/{v['total']} (base {v['baseline']})"
                              for t, v in by_tag.items()))  # fmt: skip
    dest.parent.mkdir(parents=True, exist_ok=True)
    trace_rel = (
        trace.path.relative_to(REPO_ROOT) if trace.path.is_relative_to(REPO_ROOT) else trace.path
    )
    dest.write_text(json.dumps({
        "cases_file": str(cases_file.relative_to(REPO_ROOT) if cases_file.is_relative_to(REPO_ROOT)
                          else cases_file),
        "model": model or get_settings().lma_default_model, "models": models,
        "selected": len(cases), "repeats": repeats, "stopped": stopped,
        "trace": str(trace_rel), "seconds": wall, "agent": agent, "baseline": base,
        "by_tag": by_tag, "metrics": metrics, "cases": rows,
    }, indent=1, default=str))  # fmt: skip
    if repeats > 1:
        label = model or get_settings().lma_default_model
        spread = repeat_report([{"label": label, "cases": rows}])
        console.print(repeats_markdown(spread), markup=False, highlight=False)
    console.print(f"[dim]results {dest} · trace {trace_rel}[/]")


@app.command("eval-report")
def eval_report(
    results: Annotated[
        list[Path], typer.Argument(exists=True, dir_okay=False, help="`lma eval` result JSONs")
    ],
    out: Annotated[Path | None, typer.Option(help="write the Markdown here")] = None,
) -> None:
    """Markdown tables (overall, per tag, per project; one column group per model) from
    `lma eval` results. Files of the same model are merged (a run split by --max-cost).
    With several models, the tables are repeated on the cases every model ran. No model call."""
    parts = []
    for f in results:
        data = json.loads(f.read_text(encoding="utf-8"))
        if data.get("skipped"):
            console.print(f"[yellow]{f.name}: {data.get('model')} skipped ({data['skipped']})[/]")
            continue
        if int(data.get("repeats") or 1) > 1:
            console.print(f"[red]{f}: a --repeats run; use `lma eval-repeats`[/]")
            raise typer.Exit(1)
        if "metrics" not in data:
            console.print(f"[red]{f}: no metrics (a run from before Week 3?)[/]")
            raise typer.Exit(1)
        parts.append({**data, "label": data.get("model") or f.stem, "source": f.name})
    runs = merge_runs(parts)
    text = "## All cases each model ran\n\n" + markdown_tables(runs)
    if len(runs) > 1:
        common = common_subset(runs)
        n = len(common[0]["cases"])
        text += f"\n## Like for like: the {n} cases every model ran\n\n" + markdown_tables(common)
    for r in runs:
        text += f"\n### Failed cases: {r['label']}\n\n{failure_table(r)}\n"
    if out:
        out.write_text(text + "\n", encoding="utf-8")
        console.print(f"[dim]wrote {out}[/]")
    else:
        console.print(text, markup=False, highlight=False)


@app.command("eval-repeats")
def eval_repeats(
    results: Annotated[
        list[Path], typer.Argument(exists=True, dir_okay=False, help="`lma eval` result JSONs")
    ],
    common: Annotated[
        bool, typer.Option(help="also report on the case ids every model ran")
    ] = True,
    out: Annotated[Path | None, typer.Option(help="write the Markdown here")] = None,
    json_out: Annotated[Path | None, typer.Option("--json", help="write the numbers here")] = None,
    same_cases: Annotated[
        list[Path] | None,
        typer.Option(
            "--same-cases",
            exists=True,
            dir_okay=False,
            help="keep only the case ids found in these `lma eval` result JSONs",
        ),
    ] = None,
) -> None:
    """Spread over repeated runs (lma/evals/repeats.py): per model mean accuracy, per-pass
    min/max, 95% intervals (bootstrap over cases, Wilson), pass^k, pass@k, flaky cases;
    the same for citation precision, link recall, cost and latency. Trials of one case are
    pooled across files of the same model, in the order given. No model call."""
    runs, skipped = [], []
    for f in results:
        data = json.loads(f.read_text(encoding="utf-8"))
        label = data.get("model") or f.stem
        if data.get("skipped"):
            skipped.append(f"- {label}: skipped ({data['skipped']})")
            continue
        runs.append({"label": label, "cases": data.get("cases", [])})
    if same_cases:
        keep = {r["id"] for f in same_cases
                for r in json.loads(f.read_text(encoding="utf-8")).get("cases", [])}  # fmt: skip
        runs = [{**run, "cases": [r for r in run["cases"] if r["id"] in keep]} for run in runs]
    report = repeat_report(runs)
    text = "### All trials each model ran\n\n" + repeats_markdown(report)
    data_out: dict[str, Any] = {"all": report}
    if common and len(report) > 1:
        per_label: dict[str, set[str]] = {}
        for run in runs:
            per_label.setdefault(run["label"], set()).update(r["id"] for r in run["cases"])
        ids = set.intersection(*(v for v in per_label.values() if v))
        shared = repeat_report(runs, ids)
        data_out["common"] = {"case_ids": sorted(ids), "models": shared}
        text += f"\n### Like for like: the {len(ids)} cases every model ran\n\n"
        text += repeats_markdown(shared)
    if skipped:
        text += "\n### Skipped runs\n\n" + "\n".join(skipped) + "\n"
    if json_out:
        json_out.write_text(json.dumps(data_out, indent=1), encoding="utf-8")
    if out:
        out.write_text(text, encoding="utf-8")
        console.print(f"[dim]wrote {out}[/]")
    else:
        console.print(text, markup=False, highlight=False)


CasesOpt = Annotated[
    list[Path] | None,
    typer.Option("--cases", exists=True, dir_okay=False,
                 help="case files the results belong to (default: week3 + heldout + heldout2)"),
]  # fmt: skip
EVAL_SETS = (
    REPO_ROOT / "lma" / "evals" / "week3.yaml",
    REPO_ROOT / "lma" / "evals" / "heldout.yaml",
    REPO_ROOT / "lma" / "evals" / "heldout2.yaml",
)


def _load_case_index(files: list[Path] | None) -> dict[str, Case]:
    out: dict[str, Case] = {}
    for f in files or [p for p in EVAL_SETS if p.exists()]:
        out.update({c.id: c for c in load_cases(f)})
    return out


def _read_runs(results: list[Path]) -> tuple[list[dict[str, Any]], list[str]]:
    """Result files as `{"label", "cases", "source"}` runs, plus a line per skipped run."""
    runs, skipped = [], []
    names = [f.name for f in results]
    for f in results:
        data = json.loads(f.read_text(encoding="utf-8"))
        label = data.get("model") or f.stem
        if data.get("skipped"):
            skipped.append(f"- {label}: skipped ({data['skipped']})")
            continue
        # two files with one name (in different folders) keep apart by their folder
        source = f.name if names.count(f.name) == 1 else f"{f.parent.name}/{f.name}"
        runs.append({"label": label, "cases": data.get("cases", []), "source": source})
    return runs, skipped


def _pooled_note(runs: list[dict[str, Any]]) -> str:
    """Says which result files were added together under one model name, if any were."""
    by_label: dict[str, list[str]] = {}
    for run in runs:
        by_label.setdefault(run["label"], []).append(run["source"])
    lines = [f"- {label}: {' + '.join(files)}" for label, files in by_label.items()
             if len(files) > 1]  # fmt: skip
    if not lines:
        return ""
    return (
        "\n### Pooled files\n\nThese files have the same model name and are counted "
        "together. Pass them one at a time to compare them.\n\n" + "\n".join(lines) + "\n"
    )


def step_cost_markdown(runs: list[dict[str, Any]]) -> str:
    """Mean cost, seconds and model turns per trial, split by workflow step: the answerer's
    first attempt and its retry after a rejected citation check. Rows without `steps`
    (result files from before 14 Dec 2026) are left out and counted."""
    lines = [
        "| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds "
        "| Mean turns | Share of the model's cost |",
        "|---|---|---|---|---|---|---|---|",
    ]
    by_label: dict[str, list[dict[str, Any]]] = {}
    for run in runs:
        by_label.setdefault(run["label"], []).extend(run["cases"])
    for label, rows in by_label.items():
        with_steps = [r for r in rows if r.get("steps") is not None]
        total = sum(float(s.get("cost_usd") or 0) for r in with_steps for s in r["steps"])
        groups: dict[str, list[dict[str, Any]]] = {}
        for r in with_steps:
            for i, s in enumerate(r["steps"], start=1):
                name = f"{s.get('node')} attempt {i}" if i == 1 else f"{s.get('node')} retry"
                groups.setdefault(name, []).append(s)
        for name, steps in groups.items():
            n = len(steps)
            cost = sum(float(s.get("cost_usd") or 0) for s in steps)
            secs = sum(float(s.get("seconds") or 0) for s in steps)
            turns = sum(int(s.get("turns") or 0) for s in steps)
            share = f"{cost / total * 100:.0f}%" if total else "n/a"
            lines.append(f"| {label} | {len(with_steps)} | {name} | {n} | {cost / n:.4f} "
                         f"| {secs / n:.1f} | {turns / n:.1f} | {share} |")  # fmt: skip
        if len(with_steps) < len(rows):
            lines.append(f"| {label} | {len(rows) - len(with_steps)} | (no step data) "
                         "| - | - | - | - | - |")  # fmt: skip
    return "\n".join(lines)


@app.command("eval-failures")
def eval_failures_cmd(
    results: Annotated[
        list[Path], typer.Argument(exists=True, dir_okay=False, help="`lma eval` result JSONs")
    ],
    cases_files: CasesOpt = None,
    out: Annotated[Path | None, typer.Option(help="write the Markdown here")] = None,
    json_out: Annotated[Path | None, typer.Option("--json", help="write the numbers here")] = None,
) -> None:
    """Failed trials sorted into failure categories (hallucinated, looped, bad arguments,
    gave up, wrong tool, left out; rules in lma/evals/failures.py), with a count per model,
    and the cost per workflow step. Files of one model are pooled. No model call."""
    runs, skipped = _read_runs(results)
    report = eval_failures.failure_report(runs, _load_case_index(cases_files))
    text = eval_failures.markdown(report)
    text += "\n### Cost per step (per trial)\n\n" + step_cost_markdown(runs) + "\n"
    text += _pooled_note(runs)
    if skipped:
        text += "\n### Skipped runs\n\n" + "\n".join(skipped) + "\n"
    if json_out:
        json_out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    if out:
        out.write_text(text, encoding="utf-8")
        console.print(f"[dim]wrote {out}[/]")
    else:
        console.print(text, markup=False, highlight=False)


class _RouteCompleter:
    """A gateway route (OpenAI-compatible) behind the judge's `complete(system, prompt)`."""

    def __init__(self, model: str) -> None:
        from lma.gateway.routes import resolve_route

        self.route = resolve_route(model)

    async def complete(self, system: str, prompt: str) -> Any:
        from lma.gateway.oneshot import complete

        return await complete(self.route, system, prompt, max_tokens=800)


def _judge_completer(model: str) -> Any:
    """Claude models judge through the local Claude Code login; any other model through
    its gateway route (needs that provider's key)."""
    if model.startswith("claude-"):
        from lma.agents.workers.claude_oneshot import ClaudeOneShot

        judge = ClaudeOneShot(get_settings(), model=model, effort="low", budget_usd=0.5)
        judge.prepare()
        return judge
    return _RouteCompleter(model)


@app.command("eval-judge")
def eval_judge_cmd(
    results: Annotated[
        list[Path], typer.Argument(exists=True, dir_okay=False, help="`lma eval` result JSONs")
    ],
    judge_model: Annotated[
        str, typer.Option("--judge-model", help="model that grades (claude-* or provider:model)")
    ] = "claude-opus-5-5",
    cases_files: CasesOpt = None,
    out: Annotated[
        Path | None, typer.Option(help="verdicts JSON (default runs/judge-<ts>.json)")
    ] = None,
    max_cost: Annotated[
        float, typer.Option("--max-cost", help="stop after this many USD of judge calls")
    ] = 5.0,
    limit: Annotated[int | None, typer.Option(help="judge at most N answers")] = None,
) -> None:
    """LLM judge (lma/evals/judge.py) on the saved answers of `lma eval` results: one
    verdict per answer against the case's `truth`. Makes no agent run. Prints how far the
    judge agrees with the code checks (raw agreement, Cohen's kappa) and writes every
    verdict. Cases without `truth` are skipped and counted. Rerun with the same --out to
    continue: answers already judged there are kept."""
    cases = _load_case_index(cases_files)
    runs, _ = _read_runs(results)
    dest = out or RUNS_DIR / f"judge-{time.strftime('%Y%m%dT%H%M%S')}.json"
    done: dict[str, dict[str, Any]] = {}
    if dest.exists():
        prev = json.loads(dest.read_text(encoding="utf-8"))
        same = (prev.get("judge_model"), prev.get("judge_version")) == (
            judge_model, eval_judge.JUDGE_VERSION)  # fmt: skip
        if not same:
            # never mix verdicts of two judges or two prompt versions in one file
            console.print(
                f"[red]{escape(str(dest))} holds verdicts of {prev.get('judge_model')} / "
                f"{prev.get('judge_version')}, not {escape(judge_model)} / "
                f"{eval_judge.JUDGE_VERSION}. Choose another --out.[/]")  # fmt: skip
            raise typer.Exit(2)
        done = {v["key"]: v for v in prev.get("verdicts", [])}
    todo, no_truth = [], 0
    for run in runs:
        for row in run["cases"]:
            case = cases.get(row["id"])
            if case is None or not case.truth:
                no_truth += 1
                continue
            key = f"{run['source']}:{eval_judge.trial_key(row)}"
            if key not in done:
                todo.append(eval_judge.Todo(key, run["source"], run["label"], case, row))
    if limit is not None:
        todo = todo[:limit]
    try:
        completer = _judge_completer(judge_model)
    except AuthError as e:
        console.print(f"[red]AUTH: {escape(str(e))}[/]")
        raise typer.Exit(3) from e
    except GatewayError as e:
        console.print(f"[yellow]judge {escape(judge_model)} not available: {escape(str(e))}[/]")
        raise typer.Exit(0) from e

    def _save(verdicts_by_key: dict[str, dict[str, Any]], stopped: str | None) -> None:
        verdicts = list(verdicts_by_key.values())
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        tmp.write_text(json.dumps({
            "judge_model": judge_model, "judge_version": eval_judge.JUDGE_VERSION,
            "results": [f.name for f in results], "skipped_no_truth": no_truth,
            "stopped": stopped, **eval_judge.summarise(verdicts), "verdicts": verdicts,
        }, indent=1), encoding="utf-8")  # fmt: skip
        tmp.replace(dest)  # a crash while writing leaves the previous file whole

    def _show(item: eval_judge.Todo, verdict: eval_judge.Verdict, spent: float) -> None:
        code = bool(item.row["agent_pass"])
        mark = "[green]agree[/]" if verdict.passed == code else "[yellow]DIFFER[/]"
        console.print(f"  {mark} {escape(item.key)}: judge {verdict.verdict}, code "
                      f"{'pass' if code else 'fail'} (${spent:.2f})")  # fmt: skip

    stopped = asyncio.run(eval_judge.run_judge(
        completer, todo, done, max_cost=max_cost, checkpoint=_save,
        stop_on=(GatewayError,), on_verdict=_show))  # fmt: skip
    summary = eval_judge.summarise(list(done.values()))
    console.print(eval_judge.agreement_markdown(
        f"Judge {judge_model} vs code checks", "code checks", "judge",
        summary["agreement_with_code_checks"]), markup=False, highlight=False)  # fmt: skip
    for label, m in summary["by_model"].items():
        console.print(f"  {label}: code {m['code_pass']}/{m['answers']}, judge "
                      f"{m['judge_pass']}/{m['answers']} correct, {m['judge_partial']} partial, "
                      f"{m['judge_incorrect']} incorrect")  # fmt: skip
    if stopped:
        console.print(f"[yellow]stopped: {escape(stopped)}[/]")
    console.print(f"[dim]{len(done)} verdicts, {no_truth} answers without a reference "
                  f"skipped, ${summary['cost_usd']:.2f} API-equivalent · {dest}[/]")  # fmt: skip


@app.command("eval-labels")
def eval_labels_cmd(
    sheet: Annotated[Path, typer.Argument(help="CSV sheet to write (--make) or to read")],
    judged: Annotated[
        Path, typer.Option("--judge", exists=True, dir_okay=False, help="`lma eval-judge` JSON")
    ],
    results: Annotated[
        list[Path] | None,
        typer.Option("--results", exists=True, dir_okay=False, help="`lma eval` JSONs (--make)"),
    ] = None,
    make: Annotated[bool, typer.Option("--make", help="write an empty sheet to fill in")] = False,
    n: Annotated[int, typer.Option(help="answers on the sheet (--make)")] = 30,
    seed: Annotated[int, typer.Option(help="seed of the sample (--make)")] = 1,
    cases_files: CasesOpt = None,
) -> None:
    """Human labels for the judge. `--make` writes a CSV of N saved answers (half where the
    judge and the code checks disagree, half where they agree; seeded) with the question,
    the reference and the answer, and an empty `human` column: fill in correct / partial /
    incorrect. It does not show the judge's or the code checks' verdict. Without `--make`
    it reads the filled sheet and prints human vs judge and human vs code checks."""
    import csv
    import random

    data = json.loads(judged.read_text(encoding="utf-8"))
    verdicts = {v["key"]: v for v in data["verdicts"] if v["pass"] is not None}
    if make:
        cases = _load_case_index(cases_files)
        answers = {f"{run['source']}:{eval_judge.trial_key(r)}": r
                   for run in _read_runs(results or [])[0] for r in run["cases"]}  # fmt: skip
        keys = sorted(k for k in verdicts if k in answers)
        rng = random.Random(seed)  # noqa: S311 (a sample, not a secret)
        split = [k for k in keys if verdicts[k]["pass"] != verdicts[k]["code_pass"]]
        same = [k for k in keys if verdicts[k]["pass"] == verdicts[k]["code_pass"]]
        rng.shuffle(split)
        rng.shuffle(same)
        half = min(len(split), n // 2)
        picked = split[:half] + same[: n - half]
        rng.shuffle(picked)
        with sheet.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["key", "question", "reference", "answer", "human"])
            for k in picked:
                c = cases[answers[k]["id"]]
                w.writerow([k, c.question.strip(), c.truth, answers[k]["answer"], ""])
        console.print(f"[dim]wrote {len(picked)} answers to {sheet}; fill in the `human` "
                      "column with correct, partial or incorrect[/]")  # fmt: skip
        return
    with sheet.open(newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if (r.get("human") or "").strip()]
    bad = [r["key"] for r in rows if r["human"].strip().lower() not in eval_judge.VERDICTS]
    if bad or not rows:
        console.print(f"[red]no usable labels, or labels that are not one of "
                      f"{eval_judge.VERDICTS}: {bad[:5]}[/]")  # fmt: skip
        raise typer.Exit(1)
    human = {r["key"]: r["human"].strip().lower() == "correct" for r in rows}
    for title, other in (
        ("Human vs judge", {k: bool(v["pass"]) for k, v in verdicts.items()}),
        ("Human vs code checks", {k: bool(v["code_pass"]) for k, v in verdicts.items()}),
    ):
        stats, split_keys = eval_judge.compare(human, other)
        console.print(eval_judge.agreement_markdown(title, "human", title.split()[-1], stats),
                      markup=False, highlight=False)  # fmt: skip
        console.print(f"  split on: {', '.join(split_keys) or 'none'}", markup=False)
    # the sheet over-samples the trials where judge and code checks disagree; weight back
    strata = {k: "differ" if v["pass"] != v["code_pass"] else "same" for k, v in verdicts.items()}
    sizes = {name: sum(1 for x in strata.values() if x == name) for name in ("differ", "same")}
    judge_pass = {k: bool(v["pass"]) for k, v in verdicts.items()}
    est = eval_judge.weighted_agreement(
        {k: (human[k], judge_pass[k]) for k in human if k in judge_pass}, strata, sizes
    )
    if est is not None:
        console.print(
            f"Human vs judge, weighted back to all {sum(sizes.values())} judged answers "
            f"({sizes['differ']} where judge and checks differ, {sizes['same']} where they "
            f"agree): {est * 100:.0f}% estimated agreement.",
            markup=False,
            highlight=False,
        )


@app.command("eval-replay")
def eval_replay_cmd(
    results: Annotated[
        list[Path], typer.Argument(exists=True, dir_okay=False, help="`lma eval` result JSONs")
    ],
    cases_files: CasesOpt = None,
    out: Annotated[Path | None, typer.Option(help="write the Markdown here")] = None,
    strict: Annotated[
        bool, typer.Option("--strict", help="exit 1 when any trial's result changed")
    ] = False,
) -> None:
    """Score the saved answers of result files again with the code checks as they are now
    (lma/evals/replay.py). Needs no model, no graph and no checkout: it reproduces the pass
    counts of a committed run, and shows what a changed check does to existing answers.
    The workflow's citation verdict is taken from the saved row."""
    cases = _load_case_index(cases_files)
    reports = []
    for f in results:
        data = json.loads(f.read_text(encoding="utf-8"))
        if data.get("skipped"):
            continue
        reports.append((f.name, str(data.get("model") or f.stem),
                        eval_replay.replay(data.get("cases", []), cases)))  # fmt: skip
    text = eval_replay.markdown(reports)
    if out:
        out.write_text(text, encoding="utf-8")
        console.print(f"[dim]wrote {out}[/]")
    else:
        console.print(text, markup=False, highlight=False)
    changed = sum(len(r["changed"]) for _, _, r in reports)
    if strict and changed:
        console.print(f"[red]{changed} trial(s) score differently with the current checks[/]")
        raise typer.Exit(1)


@app.command("eval-gate")
def eval_gate_cmd(
    config: Annotated[
        Path, typer.Option(exists=True, dir_okay=False, help="floors per result file")
    ] = REPO_ROOT / "lma" / "evals" / "gate.yaml",
    cases_files: CasesOpt = None,
) -> None:
    """Regression gate (lma/evals/gate.py): every result file named in the config must stay
    above its floors (pass rate, cases right in every pass, cost per trial), scored with the
    checks as they are now. Exit 1 when a floor is broken. No model call."""
    cases = _load_case_index(cases_files)
    failed = 0
    for floor in eval_gate.load_floors(config):
        path = REPO_ROOT / floor.result
        if not path.exists():
            console.print(f"[red]FAIL[/] {escape(floor.result)}: file not found")
            failed += 1
            continue
        rows = json.loads(path.read_text(encoding="utf-8")).get("cases", [])
        m = eval_gate.measure(rows, cases)
        bad = eval_gate.violations(floor, m)
        failed += bool(bad)
        mark = "[red]FAIL[/]" if bad else "[green]ok[/]  "
        console.print(
            f"{mark} {escape(floor.result)}: {m['passed']}/{m['trials']} ({m['pass_rate']:.0%}), "
            f"right in every pass {m['all_passes']:.0%}, ${m['cost_per_trial']:.3f} per trial"
        )
        for b in bad:
            console.print(f"       {escape(b)}")
    if failed:
        raise typer.Exit(1)


@app.command()
def ui(
    port: Annotated[int, typer.Option(help="port on 127.0.0.1")] = 8420,
    open_browser: Annotated[bool, typer.Option("--open/--no-open")] = True,
) -> None:
    """Demo web page: pick a golden case or type a question, watch the workflow live, open
    cited source lines. Localhost only (no authentication)."""
    import threading
    import webbrowser

    import uvicorn

    from lma.api.demo import create_app

    url = f"http://127.0.0.1:{port}"
    console.print(f"[bold]LMA demo UI[/] on {url}  (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(1.2, webbrowser.open, args=(url,)).start()
    uvicorn.run(create_app(get_settings()), host="127.0.0.1", port=port, loop="asyncio",
                log_level="warning")  # fmt: skip


@app.command()
def triage(
    target: Annotated[Path, typer.Argument(exists=True, help="target folder or manifest.yaml")],
    solution: Annotated[
        str | None, typer.Option(help="repo-relative .sln (default: every .csproj in the repo)")
    ] = None,
    repo: Annotated[str | None, typer.Option(help="the .NET repo, if there are several")] = None,
    since: Annotated[str | None, typer.Option(help="churn window, e.g. 2018-01-01")] = None,
    rewrite_pct: float = 50.0,
    reuse_max_pct: float = 5.0,
    write: Annotated[bool, typer.Option(help="write the results onto the graph")] = True,
    explain: Annotated[str | None, typer.Option(help="print the tags behind one project")] = None,
) -> None:
    """Triage one .NET solution: reuse / refactor / rewrite per project, measured, + hotspots."""
    from lma.adapters.dotnet.sidecar import SidecarUnavailable
    from lma.planning.run import run_triage, write_triage_to_graph
    from lma.planning.triage import Thresholds

    s = get_settings()
    cmd = "lma triage " + " ".join(sys.argv[2:])
    try:
        result, jpath, mpath = run_triage(
            target, solution=solution, repo=repo, since=since,
            thresholds=Thresholds(rewrite_pct=rewrite_pct, reuse_max_pct=reuse_max_pct),
            workspace_root=s.lma_workspace_root, image=s.lma_roslyn_image, runs_dir=RUNS_DIR,
            command=cmd)  # fmt: skip
    except (ValueError, FileNotFoundError, SidecarUnavailable) as e:
        console.print(f"[red]{escape(str(e))}[/]")
        raise typer.Exit(2) from e
    _print_triage(result, explain)
    if write:

        async def _write() -> dict[str, int]:
            store = GraphStore.from_settings(s)
            try:
                return await write_triage_to_graph(store, result)
            finally:
                await store.close()

        try:
            n = asyncio.run(_write())
            console.print(f"[dim]graph: {n['modules']} modules, {n['functions']} functions, "
                          f"{n['classes']} classes updated[/]")  # fmt: skip
        except ServiceUnavailable:
            console.print("[yellow]Neo4j not reachable: results not written to the graph[/]")
    console.print(f"report: {mpath}\njson:   {jpath}")


def _print_triage(r: dict[str, Any], explain: str | None) -> None:
    t = Table(title=f"triage {r['project']}/{r['repo']} {r['solution'] or ''}")
    for col in ("project", "type", "lines", "rewrite", "refactor", "reuse", "bucket", "human",
                "bind", "conf"):  # fmt: skip
        t.add_column(col)
    for p in r["projects"]:
        cov = "n/a" if p["bind_coverage"] is None else f"{p['bind_coverage'] * 100:.1f}%"
        t.add_row(p["name"], p["project_type"], str(sum(p["lines"].values())),
                  f"{p['pct']['rewrite']}%", f"{p['pct']['refactor']}%", f"{p['pct']['reuse']}%",
                  p["bucket"], ",".join(p["human_reasons"]) or "-", cov,
                  p["confidence"])  # fmt: skip
    console.print(t)
    sm = r["summary"]
    console.print(f"buckets {sm['buckets']}  lines {sm['lines_pct']}  needs human "
                  f"{sm['needs_human']}/{sm['projects']}")  # fmt: skip
    h = r["hotspots"]
    console.print(f"hotspots ({', '.join(h['metrics'])}; churn: {h['churn_note']}), "
                  f"{len(h['cycles'])} class cycles:")  # fmt: skip
    for c in h["classes"][:10]:
        console.print(f"  {c['score']:.3f}  {c['name']}  in {c['fan_in']} out {c['fan_out']} "
                      f"cycle {c['scc_size']} churn {c['churn_commits']}")  # fmt: skip
    for n in r["notes"]:
        console.print(f"[yellow]note:[/] {escape(n)}")
    if explain:
        p = next((p for p in r["projects"] if p["name"] == explain), None)
        if p is None:
            console.print(f"[red]no project {explain!r}[/]")
            return
        for x in p["reasons"]:
            console.print(f"  {x['tag']} ({x['cls']}): {x['lines']} lines, {x['units']} units, "
                          f"e.g. {', '.join(x['examples'])}")  # fmt: skip
        for fid, tags in p["function_tags"].items():
            if tags:
                console.print(f"    {fid.split(':', 2)[-1]}: {', '.join(tags)}")


@app.command("verify-graph")
def verify_graph(
    target: Annotated[Path, typer.Argument(exists=True, help="target folder or manifest.yaml")],
    repo: Annotated[str | None, typer.Option(help="only this .NET repo")] = None,
    solution: Annotated[str | None, typer.Option(help="repo-relative .sln")] = None,
    rebuild: Annotated[bool, typer.Option(help="build the graph twice and diff")] = True,
    neo4j: Annotated[bool, typer.Option(help="diff against Neo4j and write verdicts")] = True,
) -> None:
    """Verify the graph: C# call edges vs the compiler, a second build, the Neo4j copy."""
    from lma.adapters.dotnet.sidecar import SidecarUnavailable
    from lma.graph.verify.run import run_verify

    s = get_settings()
    cmd = "lma verify-graph " + " ".join(sys.argv[2:])

    async def _go() -> tuple[dict[str, Any], Path, Path]:
        store = GraphStore.from_settings(s) if neo4j else None
        try:
            return await run_verify(target, repo=repo, solution=solution, rebuild=rebuild,
                                    store=store, workspace_root=s.lma_workspace_root,
                                    image=s.lma_roslyn_image, runs_dir=RUNS_DIR,
                                    command=cmd)  # fmt: skip
        finally:
            if store is not None:
                await store.close()

    try:
        result, jpath, mpath = asyncio.run(_go())
    except ServiceUnavailable as e:
        console.print("[red]Neo4j is not reachable: run `make up`, or pass --no-neo4j[/]")
        raise typer.Exit(2) from e
    except (ValueError, FileNotFoundError, SidecarUnavailable, RuntimeError) as e:
        console.print(f"[red]{escape(str(e))}[/]")
        raise typer.Exit(2) from e
    for c in result["compiler"]:
        share = "n/a" if c["confirmed_share"] is None else f"{c['confirmed_share'] * 100:.1f}%"
        console.print(f"{c['repo']}: CALLS checked {c['checked']}, confirmed {share} "
                      f"({c['counts']}), missing {len(c['missing'])}, UNRESOLVED resolvable "
                      f"{len(c['unresolved_resolvable'])}/{c['unresolved_total']}")  # fmt: skip
    for d in result["rebuild"]:
        console.print(f"{d['label']}: {d['differences']} differences "
                      f"(nodes {d['nodes']}, edges {d['edges']})")  # fmt: skip
    for n in result["notes"]:
        console.print(f"[yellow]note:[/] {escape(n)}")
    console.print(f"report: {mpath}\njson:   {jpath}")


@app.command()
def doctor(project: Annotated[str, typer.Option("--project", "-p")] = "demo") -> None:
    """Pre-demo checks: Neo4j reachable, project loaded, model login/credentials present."""
    s = get_settings()

    async def graph_counts() -> dict[str, int]:
        store = GraphStore.from_settings(s)
        try:
            rows = await store.query(
                "MATCH (n:Node {project_id: $p}) RETURN n.kind AS kind, count(*) AS n", p=project
            )
            return {r["kind"]: r["n"] for r in rows}
        finally:
            await store.close()

    ok = True
    try:
        counts = asyncio.run(graph_counts())
        loaded = bool(counts)
        console.print(f"{'[green]OK[/]' if loaded else '[red]EMPTY[/]'}  Neo4j {s.neo4j_uri}, "
                      f"project {project!r}: {sum(counts.values())} nodes")  # fmt: skip
        ok &= loaded
    except Exception as e:
        console.print(f"[red]FAIL[/] Neo4j {s.neo4j_uri}: {type(e).__name__} (run `make up`)")
        ok = False
    provider = s.lma_llm_provider
    if provider == "claude_code":
        status = claude_login_status()
        console.print(f"{'[green]OK[/]' if status.logged_in else '[red]FAIL[/]'}  Claude Code "
                      f"login: {status.detail}"
                      f"{'' if status.logged_in else ' -> run `claude` and log in'}")  # fmt: skip
        ok &= status.logged_in
        if os.environ.get("ANTHROPIC_API_KEY") or s.anthropic_api_key.get_secret_value():
            console.print("[yellow]WARN[/] ANTHROPIC_API_KEY is set (shell or .env); the agent "
                          "strips it, but unset it to be sure the login is used")  # fmt: skip
    else:
        has_key = bool(s.anthropic_api_key.get_secret_value()) or provider != "anthropic"
        console.print(f"{'[green]OK[/]' if has_key else '[red]MISSING[/]'}  provider {provider}"
                      " credentials (value not shown)")  # fmt: skip
        ok &= has_key
    if s.lma_checkpointer == "postgres":
        try:
            asyncio.run(_postgres_ping(s))
            console.print(f"[green]OK[/]  Postgres (workflow checkpoints) {s.postgres_host}:"
                          f"{s.postgres_port}")  # fmt: skip
        except Exception as e:
            console.print(f"[red]FAIL[/] Postgres (workflow checkpoints): {type(e).__name__} "
                          "(run `make up`, or use --checkpointer memory)")  # fmt: skip
            ok = False
    console.print(f"     provider {provider}, model {s.lma_default_model}, effort {s.lma_effort}")
    raise typer.Exit(0 if ok else 1)


async def _postgres_ping(s: Any) -> None:
    import psycopg

    from lma.config import postgres_dsn

    async with await psycopg.AsyncConnection.connect(postgres_dsn(s), connect_timeout=3) as conn:
        await conn.execute("SELECT 1")


@app.command()
def mcp(
    project: ProjectOpt,
    demo_tools: Annotated[bool, typer.Option("--demo", help="only the demo tools")] = False,
) -> None:
    """Serve the read-only graph tools over MCP (stdio)."""
    from lma.mcp_server.server import DEMO_TOOLS, build_server

    build_server(project, DEMO_TOOLS if demo_tools else None).run("stdio")


@app.command()
def tool(
    project: ProjectOpt,
    name: Annotated[str, typer.Argument(help="tool name, e.g. search_code")],
    args: Annotated[str, typer.Argument(help="JSON arguments")] = "{}",
) -> None:
    """Call one MCP tool in-process, through the same server (and secret redaction) the
    agent uses, and print exactly what the model would receive. No LLM."""
    from lma.mcp_server.server import ALL_TOOLS, build_server

    if name not in ALL_TOOLS:
        console.print(f"[red]unknown tool {name!r}[/]; tools: {', '.join(ALL_TOOLS)}")
        raise typer.Exit(2)
    try:
        arguments = json.loads(args)
    except json.JSONDecodeError as e:
        console.print(f"[red]arguments must be JSON[/]: {e}")
        raise typer.Exit(2) from e

    async def call() -> Any:
        store = GraphStore.from_settings(get_settings())
        try:
            await store.check()
            out = await build_server(project, [name], store=store).call_tool(name, arguments)
            return out[1] if isinstance(out, tuple) else out
        finally:
            await store.close()

    try:
        result = asyncio.run(call())
    except ServiceUnavailable as e:
        console.print("[red]Neo4j is not reachable: run `make up`[/]")
        raise typer.Exit(2) from e
    except ToolError as e:  # bad input or timeout: what an MCP client gets as an error result
        console.print(f"[red]tool error (returned to the model as an error result):[/] "
                      f"{escape(str(e))}")  # fmt: skip
        raise typer.Exit(2) from e
    text = json.dumps(result, indent=2, default=str)
    console.print_json(text)
    n = text.count("[REDACTED:")
    console.print(f"[dim]{name} via the MCP server: {len(text):,} chars, "
                  f"{len(result.get('evidence', [])) if isinstance(result, dict) else 0} "
                  f"evidence spans[/]" + (f" · [magenta]{n} redacted[/]" if n else ""))  # fmt: skip


@app.command("trace-export")
def trace_export(
    run: Annotated[Path, typer.Argument(exists=True, dir_okay=False, help="runs/<id>.jsonl")],
    out: Annotated[Path | None, typer.Option(help="write the OTLP JSON here")] = None,
    endpoint: Annotated[
        str | None,
        typer.Option(
            help="OTLP/HTTP endpoint to send it to, e.g. http://localhost:4318 "
            "(default LMA_OTLP_ENDPOINT)"
        ),
    ] = None,
) -> None:
    """A run trace as OpenTelemetry spans (OTLP/JSON): to a file, to a collector, or both.
    Answer text and tool results are not exported."""
    import httpx

    from lma.agents import otlp

    payload = otlp.export_file(run)
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    console.print(f"{len(spans)} spans, trace id {spans[0]['traceId']}")
    if out is not None:
        out.write_text(json.dumps(payload, indent=1), encoding="utf-8")
        console.print(f"written to {out}")
    target = endpoint or get_settings().lma_otlp_endpoint
    if target:
        try:
            console.print(f"sent to {target}: HTTP {otlp.post(payload, target)}")
        except httpx.HTTPError as e:
            console.print(f"[red]could not send to {target}:[/] {escape(str(e))}")
            raise typer.Exit(2) from e
    elif out is None:
        console.print("[yellow]nothing written: give --out or --endpoint[/]")


@app.command("skills")
def skills_cmd(
    name: Annotated[str | None, typer.Argument(help="print this skill's instructions")] = None,
) -> None:
    """The skill library: how-to guides the answerer loads on demand (lma/skills/library)."""
    from lma.skills.registry import library

    lib = library()
    if name is not None:
        if name not in lib:
            console.print(f"[red]no skill {name!r}[/]; skills: {', '.join(lib)}")
            raise typer.Exit(2)
        console.print(Markdown(lib[name].body))
        return
    table = Table(title=f"skills ({len(lib)})")
    for col in ("name", "v", "when to use it", "chars"):
        table.add_column(col)
    for s in lib.values():
        table.add_row(s.name, str(s.version), s.description, str(len(s.body)))
    console.print(table)


@app.command("memory")
def memory_cmd(
    project: ProjectOpt,
    forget: Annotated[str | None, typer.Option(help="remove the entry with this id")] = None,
    clear: Annotated[bool, typer.Option("--clear", help="remove every entry")] = False,
) -> None:
    """Question memory of a project: accepted answers offered to later similar questions."""
    from lma.memory.qa import QAMemory

    mem = QAMemory(get_settings().lma_workspace_root, project)
    if clear or forget:
        console.print(f"removed {mem.forget(None if clear else forget)} entries")
        return
    rows = mem.entries()
    table = Table(title=f"question memory of {project} ({len(rows)} entries, {mem.file})")
    for col in ("id", "saved", "uses", "lines", "files", "question"):
        table.add_column(col)
    for e in rows:
        table.add_row(e["id"], e["saved_at"][:16], str(e["uses"]), str(len(e["lines"])),
                      str(len(e["files"])), e["question"][:70])  # fmt: skip
    console.print(table)


@app.command()
def demo(
    root: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = DEMO_TARGETS,
    llm: Annotated[bool, typer.Option(help="ask the demo questions")] = True,
    worker: WorkerOpt = None,
    model: ModelOpt = None,
    checkpointer: CheckpointOpt = None,
    approve: ApproveOpt = False,
    reject_first: RejectFirstOpt = False,
) -> None:
    """Demo slice: ingest demo-targets/ into Neo4j, then the demo questions via the workflow."""
    from lma.mcp_server.server import DEMO_TOOLS

    console.rule("1. lma ingest: 3 legacy PHP repos -> knowledge graph (deterministic, no LLM)")
    ingest(root=root, load=True)
    if not llm:
        return
    project = discover_manifest(root).project
    n_tools = len(DEMO_TOOLS)
    console.rule("2. LangGraph workflow: planner → cartographer → contract → answerer "
                 f"(worker + {n_tools} read-only MCP tools, citations enforced)")  # fmt: skip
    opts = SessionOptions(worker=worker, model=model, checkpointer=checkpointer,
                          reject_first=reject_first, require_approval=approve,
                          approve=_confirm_plan)  # fmt: skip
    _run_workflow(project, DEMO_QUESTIONS, opts)


@app.command("demo-acme")
def demo_acme(
    question: str = DEMO_QUESTION,
    llm: Annotated[bool, typer.Option(help="ask via the Messages-API gateway")] = True,
) -> None:
    """Older 3-repo fixture walkthrough (analyse, links, trace, gateway answer)."""
    console.rule("1. static analysis: 3 repos + shared schema -> graph")
    report, loaded = asyncio.run(_analyse(DEMO_MANIFEST, load=True))
    _print_report(report, loaded)
    console.rule("2. cross-repo links (deterministic)")
    links(project=report.project)
    console.rule("3. trace: shop-web/checkout.php (deterministic)")
    trace(project=report.project, entry="shop-web/checkout.php")
    if llm:
        console.rule("4. orchestrator answer (LLM via gateway, citations verified)")
        ask(project=report.project, question=question, engine="gateway", as_json=False)


from lma.cli_migrate import register as _register_migrate  # noqa: E402

_register_migrate(app)
from lma.cli_summarise import register as _register_summarise  # noqa: E402

_register_summarise(app)

from lma.cli_checks import register as _register_checks  # noqa: E402

_register_checks(app)

from lma.cli_ui import register as _register_ui  # noqa: E402

_register_ui(app)  # F2 `lma ui-port`
from lma.cli_policy import register as _register_policy  # noqa: E402

_register_policy(app)  # `lma policy draft | keygen | sign | verify`

from lma.cli_winhost import register as _register_winhost  # noqa: E402

_register_winhost(app)  # `lma winhost` (Windows host for .NET Framework runs)

from lma.cli_php import register as _register_php  # noqa: E402

_register_php(app)  # `lma rector`, `lma trace-calls`

if __name__ == "__main__":
    app()
