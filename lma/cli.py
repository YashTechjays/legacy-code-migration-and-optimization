"""LMA command line.

lma ingest  <dir>                    parse every repo under dir -> Neo4j, print counts
lma analyse <manifest.yaml>          parse repos -> graph -> Neo4j
lma links   -p <project>             cross-repo links, shared tables, unresolved
lma trace   -p <project> <entry>     deterministic feature trace (no LLM)
lma ask     -p <project> "question"  orchestrator answer with checked citations
lma mcp     -p <project>             MCP server over stdio
lma demo [dir]                       ingest demo-targets/, then ask the 3 demo questions
lma doctor                           pre-demo checks (Neo4j, project, Claude login)
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated, Any, TypeVar

import typer
from neo4j.exceptions import ServiceUnavailable
from rich.console import Console
from rich.markdown import Markdown
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from lma.agents.orchestrator import Answer, Orchestrator
from lma.agents.sdk_agent import DemoAgent, QuestionResult, RunTrace
from lma.config import get_settings
from lma.gateway.base import GatewayError
from lma.gateway.claude_code import AuthError, agent_env, claude_login_status
from lma.gateway.gateway import ModelGateway
from lma.graph.build import BuildReport, build_project
from lma.graph.store import GraphStore
from lma.graph.summary import ingest_counts
from lma.ingest.manifest import Manifest, discover_manifest, load_manifest
from lma.ir import EdgeKind, IRGraph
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
DEMO_QUESTIONS = [
    "What touches the orders table, across all repos?",
    "Trace checkout: what happens end to end?",
    "After checkout, which function actually notifies the customer? "
    "What does notify_customer() call?",
]

ProjectOpt = Annotated[str, typer.Option("--project", "-p", envvar="LMA_PROJECT")]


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


def _print_report(report: BuildReport, loaded: dict[str, int] | None) -> None:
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
        console.print(f"[green]loaded into Neo4j:[/] {loaded}")


async def _load(m: Manifest, load: bool) -> tuple[IRGraph, BuildReport, dict[str, int] | None]:
    g, report = build_project(m)
    if not load:
        return g, report, None
    store = GraphStore.from_settings(get_settings())
    try:
        return g, report, await store.replace_project(m.project, g)
    finally:
        await store.close()


async def _analyse(manifest: Path, load: bool) -> tuple[BuildReport, dict[str, int] | None]:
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


def _print_ingest(g: IRGraph, report: BuildReport, loaded: dict[str, int] | None) -> None:
    c = ingest_counts(g)
    t = Table(title=f"lma ingest: project {report.project!r}", show_header=False)
    rows = [
        ("repos", c.repos), ("files", c.files), ("functions", c.functions),
        ("endpoints", c.endpoints), ("tables", c.tables),
        ("cross-repo links", f"{c.cross_repo_links}  ({c.cross_repo_http_links} HTTP, "
                             f"{c.shared_tables} shared tables)"),
        ("UNRESOLVED edges", c.unresolved_edges),
    ]  # fmt: skip
    for k, v in rows:
        t.add_row(k, str(v))
    console.print(t)
    for e in g.edges_of(EdgeKind.CALLS_HTTP):
        ev = e.evidence.cite() if e.evidence else "?"
        console.print(f"  [cyan]HTTP[/] {g.nodes[e.src].name} -> {g.nodes[e.dst].name}"
                      f"  ({g.nodes[e.dst].repo})  {escape(ev)}")  # fmt: skip
    for e in g.edges_of(EdgeKind.UNRESOLVED):
        ev = e.evidence.cite() if e.evidence else "?"
        console.print(f"  [yellow]UNRESOLVED[/] {g.nodes[e.src].name} -> "
                      f"{g.nodes[e.dst].name} ({e.props.get('reason')})  {escape(ev)}")  # fmt: skip
    where = f"loaded into Neo4j {loaded}" if loaded else "not loaded (--no-load)"
    console.print(f"[dim]parse+link {report.duration_s}s; {where}[/]")


@app.command()
def ingest(
    root: Annotated[Path, typer.Argument(exists=True, file_okay=False)],
    load: Annotated[bool, typer.Option(help="write the graph to Neo4j")] = True,
) -> None:
    """Parse every repo under ROOT (manifest.yaml if present) into the project graph."""
    t0 = time.monotonic()
    try:
        g, report, loaded = asyncio.run(_load(discover_manifest(root), load))
    except ServiceUnavailable as e:
        console.print("[red]Neo4j is not reachable: run `make up`[/]")
        raise typer.Exit(2) from e
    _print_ingest(g, report, loaded)
    console.print(f"[dim]total {time.monotonic() - t0:.2f}s[/]")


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
    engine: Annotated[
        str, typer.Option(help="sdk = Claude Agent SDK + 4 tools; gateway = Messages API")
    ] = "sdk",
    reject_first: Annotated[
        bool, typer.Option(help="guardrail drill: reject the first answer, force one retry")
    ] = False,
    as_json: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Answer a question with citations checked against tool evidence."""
    if engine == "sdk":
        _run_agent(project, [question], reject_first=reject_first)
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


# --- Agent SDK engine (demo slice) -------------------------------------------------------


def _print_event(rec: dict[str, Any]) -> None:
    ev = rec["event"]
    if ev == "session":
        console.print(f"[dim]  session: model {rec.get('model')}, tools {rec.get('tools')}, "
                      f"api key source: {rec.get('api_key_source')}[/]")  # fmt: skip
    elif ev == "tool_call":
        args = escape(json.dumps(rec["args"], ensure_ascii=False))
        red = f" · [magenta]{rec['redactions']} redacted {rec['redaction_kinds']}[/]" if rec[
            "redactions"] else ""  # fmt: skip
        err = f" · [red]{rec['error']}[/]" if rec.get("error") else ""
        console.print(f"  [cyan]tool[/] [bold]{rec['tool']}[/] {args}  -> "
                      f"{rec['result_chars']:,} chars · {rec['latency_ms']} ms · "
                      f"{rec['evidence']} evidence spans{red}{err}")  # fmt: skip
    elif ev == "tool_denied":
        console.print(f"  [red]DENIED tool {rec['tool']} (not a read-only lma tool)[/]")
    elif ev == "citation_check":
        if rec["passed"]:
            console.print(
                f"  [green]citation check (attempt {rec['attempt']}): PASS[/] "
                f"{rec['valid']}/{rec['total']} citations match tool evidence"
            )
        else:
            console.print(f"  [red]citation check (attempt {rec['attempt']}): REJECTED[/] "
                          f"{escape(rec['problems'])}")  # fmt: skip
    elif ev == "retry":
        console.print("  [yellow]retrying once with the rejection reason...[/]")


def _render_result(r: QuestionResult) -> None:
    title = escape(r.question)
    border = "green" if r.accepted else "red"
    body = Markdown(r.answer or "_(no answer text)_")
    console.print(Panel(body, title=title, border_style=border))
    if not r.accepted:
        console.print("[red]guardrail: answer still fails the citation check after one retry; "
                      "treat as unverified[/]")  # fmt: skip
    total = r.input_tokens + r.output_tokens + r.cache_read_tokens + r.cache_write_tokens
    console.print(
        f"[bold]question totals:[/] {r.seconds:.1f}s · {len(r.tool_calls)} tool calls · "
        f"{r.turns} turns · tokens {total:,} (in {r.input_tokens:,} / out {r.output_tokens:,} "
        f"/ cache read {r.cache_read_tokens:,} / cache write {r.cache_write_tokens:,}) · "
        f"~${r.cost_usd:.3f} API-equivalent · citations {r.citations.valid}/{r.citations.total}"
        f"{' · retried' if r.retried else ''} · redactions {r.redactions}"
    )


async def _agent_session(
    project: str, questions: list[str], trace: RunTrace, reject_first: bool
) -> list[QuestionResult]:
    s = get_settings()
    env, warnings = agent_env(s)
    for w in warnings:
        console.print(f"[yellow]{w}[/]")
    store = GraphStore.from_settings(s)
    out: list[QuestionResult] = []
    try:
        agent = DemoAgent(
            GraphTools(store, project), trace, model=s.lma_default_model, effort=s.lma_effort,
            env=env, max_turns=s.lma_max_agent_turns, reject_first=reject_first, cwd=RUNS_DIR,
        )  # fmt: skip
        trace.emit(
            "run_start", project=project, provider=s.lma_llm_provider,
            model=s.lma_default_model, effort=s.lma_effort, questions=len(questions),
        )  # fmt: skip
        for i, q in enumerate(questions, start=1):
            if len(questions) > 1:
                console.rule(f"Q{i}. {escape(q)}")
            else:
                console.print(f"[bold]Q:[/] {escape(q)}")
            r = await agent.ask(q)
            _render_result(r)
            out.append(r)
    finally:
        await store.close()
    return out


def _run_agent(
    project: str, questions: list[str], *, reject_first: bool = False
) -> list[QuestionResult]:
    trace = RunTrace(RUNS_DIR, _print_event)
    t0 = time.monotonic()
    try:
        results = asyncio.run(_agent_session(project, questions, trace, reject_first))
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
    wall = round(time.monotonic() - t0, 1)
    trace.emit("run_end", seconds=wall, accepted=sum(r.accepted for r in results),
               questions=len(results))  # fmt: skip
    if len(results) > 1:
        t = Table(title="run summary")
        for col in ("question", "verified", "tools", "tokens", "seconds"):
            t.add_column(col)
        for r in results:
            tok = r.input_tokens + r.output_tokens + r.cache_read_tokens + r.cache_write_tokens
            t.add_row(escape(r.question[:60]), "yes" if r.accepted else "NO",
                      str(len(r.tool_calls)), f"{tok:,}", f"{r.seconds:.1f}")  # fmt: skip
        console.print(t)
    shown = (
        trace.path.relative_to(REPO_ROOT) if trace.path.is_relative_to(REPO_ROOT) else trace.path
    )
    console.print(f"[dim]trace saved to {shown} (wall {wall}s)[/]")
    return results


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
    console.print(f"     provider {provider}, model {s.lma_default_model}, effort {s.lma_effort}")
    raise typer.Exit(0 if ok else 1)


@app.command()
def mcp(
    project: ProjectOpt,
    demo_tools: Annotated[bool, typer.Option("--demo", help="only the 4 demo tools")] = False,
) -> None:
    """Serve the read-only graph tools over MCP (stdio)."""
    from lma.mcp_server.server import DEMO_TOOLS, build_server

    build_server(project, DEMO_TOOLS if demo_tools else None).run("stdio")


@app.command()
def demo(
    root: Annotated[Path, typer.Argument(exists=True, file_okay=False)] = DEMO_TARGETS,
    llm: Annotated[bool, typer.Option(help="ask the 3 demo questions (Agent SDK)")] = True,
    reject_first: Annotated[
        bool, typer.Option(help="guardrail drill: reject each first answer, force one retry")
    ] = False,
) -> None:
    """Demo slice: ingest demo-targets/ into Neo4j, then ask the 3 demo questions."""
    console.rule("1. lma ingest: 3 legacy PHP repos -> knowledge graph (deterministic, no LLM)")
    ingest(root=root, load=True)
    if not llm:
        return
    project = discover_manifest(root).project
    console.rule("2. agent: Claude Agent SDK + 4 read-only graph tools, citations enforced")
    _run_agent(project, DEMO_QUESTIONS, reject_first=reject_first)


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


if __name__ == "__main__":
    app()
