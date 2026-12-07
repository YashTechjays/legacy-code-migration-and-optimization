"""CLI for the execution layer: `lma migrate`, `lma migrate-status` (registered on the
main app in lma/cli.py)."""

from __future__ import annotations

import asyncio
import json
import sys
import uuid
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from lma.config import get_settings
from lma.verification.review import Reviewer

console = Console()
REPO_ROOT = Path(__file__).resolve().parents[1]
RUNS_DIR = REPO_ROOT / "runs"


def _store(kind: str) -> Any:
    from lma.config import postgres_dsn
    from lma.migrate.jobs import MemoryJobStore, PostgresJobStore

    if kind == "memory":
        return MemoryJobStore()
    if kind != "postgres":
        raise typer.BadParameter("--store must be postgres or memory")
    return PostgresJobStore(postgres_dsn(get_settings()))


def _worker(kind: str, model: str | None) -> Any:
    if kind == "none":
        return None
    if kind != "claude":
        raise typer.BadParameter("--worker must be claude or none")
    from lma.agents.workers.claude_fix import ClaudeFixWorker

    w = ClaudeFixWorker(get_settings(), model=model)
    for msg in w.prepare():
        console.print(f"[yellow]{escape(msg)}[/]")
    return w


def _printer(event: str, data: dict[str, Any]) -> None:
    if event == "tool":
        err = f" [red]{escape(str(data['error'])[:120])}[/]" if data.get("error") else ""
        console.print(f"[dim]    {data['tool']} {escape(json.dumps(data['args'])[:100])}{err}[/]")
        return
    colour = {
        "unit_end": "bold",
        "unit_gated": "yellow",
        "unit_blocked": "yellow",
        "unit_crash": "red",
        "unit_credit": "green",
    }.get(event, "cyan")
    console.print(f"[{colour}]{event}[/] {escape(json.dumps(data, default=str)[:300])}")


def migrate(
    target: Annotated[Path, typer.Argument(exists=True, help="target folder or manifest.yaml")],
    solution: Annotated[str | None, typer.Option(help="repo-relative .sln")] = None,
    repo: Annotated[str | None, typer.Option(help="the .NET repo, if there are several")] = None,
    worker: Annotated[str, typer.Option(help="fix worker: claude | none")] = "claude",
    model: Annotated[str | None, typer.Option(help="model for the fix worker")] = None,
    max_attempts: int = 3,
    max_turns: int = 60,
    unit_budget: Annotated[float, typer.Option(help="USD cap per unit")] = 3.0,
    run_budget: Annotated[float, typer.Option(help="USD cap per run")] = 20.0,
    approve: Annotated[
        list[str] | None, typer.Option(help="unit name approved by a person (repeatable)")
    ] = None,
    approver: Annotated[str, typer.Option(help="name recorded with --approve")] = "operator",
    gates: Annotated[bool, typer.Option(help="ask at each gated unit (interactive)")] = False,
    only: Annotated[list[str] | None, typer.Option(help="unit name to run (repeatable)")] = None,
    force: Annotated[bool, typer.Option(help="re-run finished units")] = False,
    store: Annotated[str, typer.Option(help="job table: postgres | memory")] = "postgres",
    checkpointer: Annotated[str, typer.Option(help="postgres | memory")] = "postgres",
    thread: Annotated[str | None, typer.Option(help="resume this workflow thread")] = None,
    windows_host: Annotated[
        bool,
        typer.Option(
            help="run the legacy tests on the configured Windows host first "
            "(rung 2 baseline; creates and deletes a cloud VM)"
        ),
    ] = False,
) -> None:
    """Mode A (B1): migrate a .NET Framework solution to .NET 10, unit by unit, with checks."""
    from lma.adapters.dotnet.sidecar import SidecarUnavailable
    from lma.agents.workflow.checkpoint import open_checkpointer
    from lma.agents.workflow.migrate_graph import build_migrate_workflow, run_migrate_workflow
    from lma.memory.playbook import Memory, playbook_for, record_outcomes
    from lma.migrate.loop import LoopConfig, Migrator, sidecar_indexer
    from lma.migrate.run import plan_migration, report, write_run
    from lma.migrate.sandbox import DotnetSandbox

    s = get_settings()
    sandbox = DotnetSandbox()
    why = sandbox.available()
    if why:
        console.print(f"[red]sandbox unavailable: {escape(why)}[/]")
        raise typer.Exit(2)
    try:
        plan = plan_migration(
            target,
            solution=solution,
            repo=repo,
            workspace_root=s.lma_workspace_root,
            image=s.lma_roslyn_image,
        )
    except (ValueError, FileNotFoundError, SidecarUnavailable) as e:
        console.print(f"[red]{escape(str(e))}[/]")
        raise typer.Exit(2) from e
    console.print(f"workspace: {plan.ws.root}\nunits (leaves first):")
    for u in plan.units:
        gate = f" [yellow]gate: {', '.join(u.gate_reasons)}[/]" if u.gate else ""
        console.print(f"  {u.order:>3} {u.name} ({u.kind}{', tests' if u.is_test else ''}){gate}")
    cfg = LoopConfig(
        max_attempts=max_attempts,
        max_turns=max_turns,
        unit_budget_usd=unit_budget,
        run_budget_usd=run_budget,
        approved=dict.fromkeys(approve or [], approver),
        only=set(only) if only else None,
        force=force,
    )
    w = _worker(worker, model)
    jobs_store = _store(store)
    legacy = None
    if windows_host:
        from lma.migrate.run import legacy_baseline
        from lma.winhost.base import HostError
        from lma.winhost.config import require_host

        try:
            legacy = legacy_baseline(plan, require_host(s), _printer)
        except (ValueError, HostError) as e:
            console.print(f"[red]{escape(str(e))}[/]")
            raise typer.Exit(2) from e
    mig = Migrator(
        project=plan.manifest.project,
        ws=plan.ws,
        units=plan.units,
        projects=plan.projects,
        store=jobs_store,
        sandbox=sandbox,
        worker=w,
        indexer=sidecar_indexer(s.lma_roslyn_image),
        cfg=cfg,
        portable=plan.portable,
        playbook=playbook_for(s.lma_workspace_root.resolve(), plan.manifest.project),
        log=_printer,
        reviewer=Reviewer.for_manifest(plan.manifest, getattr(w, "model", None)),
        legacy_tests=legacy,
    )

    def decide(payload: dict[str, Any]) -> str | bool:
        console.print(
            f"[yellow]gate[/] {payload['unit']} ({payload['kind']}): "
            f"{', '.join(payload['reasons'])}"
        )
        return (
            approver if typer.confirm("approve this unit for the agent?", default=False) else False
        )

    async def go() -> list[Any]:
        from datetime import UTC, datetime

        t0 = datetime.now(UTC)
        async with open_checkpointer(s, checkpointer) as saver:
            app = build_migrate_workflow(mig, saver)
            tid = thread or f"migrate-{plan.manifest.project}-{uuid.uuid4().hex[:8]}"
            console.print(f"[dim]workflow thread {tid} ({checkpointer} checkpoints)[/]")
            await run_migrate_workflow(
                mig, app, thread_id=tid, interactive=gates, decide=decide if gates else None
            )
        jobs: list[Any] = await jobs_store.list(plan.manifest.project, plan.spec.name)
        result = report(plan, jobs, "lma migrate " + " ".join(sys.argv[2:]), t0, mig.spent, w)
        result["thread"] = tid
        if legacy is not None:
            result["legacy_tests"] = legacy.as_dict()
        result["memory"] = record_outcomes(
            s.lma_workspace_root.resolve(), plan.manifest.project, plan.ws.evidence_dir()
        )
        for uid, who in cfg.approved.items():
            Memory(s.lma_workspace_root.resolve(), plan.manifest.project).record_decision(
                "approve-gated-unit", uid, who
            )
        jpath, mpath = write_run(RUNS_DIR, f"migrate-{plan.manifest.project}", t0, result)
        _print_jobs(result)
        console.print(f"report: {mpath}\njson:   {jpath}\nevidence: {plan.ws.evidence_dir()}")
        return jobs

    asyncio.run(go())


def _print_jobs(r: dict[str, Any]) -> None:
    t = Table(title=f"migration {r['project']}/{r['repo']}  (agent ${r['cost_usd']:.2f})")
    for col in ("#", "unit", "kind", "status", "attempts", "cost", "detail"):
        t.add_column(col)
    for u in r["units"]:
        t.add_row(
            str(u["order"]),
            u["name"],
            u["kind"],
            u["status"],
            str(u["attempts"]),
            f"${u['cost_usd']:.2f}",
            escape(str(u["detail"])[:70]),
        )
    console.print(t)


def catchup(
    target: Annotated[Path, typer.Argument(exists=True, help="target folder or manifest.yaml")],
    solution: Annotated[str | None, typer.Option(help="repo-relative .sln")] = None,
    repo: Annotated[str | None, typer.Option(help="the .NET repo, if there are several")] = None,
    worker: Annotated[str, typer.Option(help="fix worker: claude | none")] = "claude",
    model: Annotated[str | None, typer.Option(help="model for the fix worker")] = None,
    plan_only: Annotated[
        bool,
        typer.Option(help="sync lma/legacy and show the plan; the migration branch is not touched"),
    ] = False,
    unit_budget: Annotated[float, typer.Option(help="USD cap per unit")] = 3.0,
    run_budget: Annotated[float, typer.Option(help="USD cap per run")] = 20.0,
    store: Annotated[str, typer.Option(help="job table: postgres | memory")] = "postgres",
    accept_schema: Annotated[
        bool, typer.Option(help="a person reviewed the pending schema scripts: carry them")
    ] = False,
    approver: Annotated[str, typer.Option(help="name recorded with --accept-schema")] = "",
) -> None:
    """Catch up the migration with legacy commits made after the cutoff (Mode A).
    Git targets: run `lma fetch <target>` first to pull the new legacy commits."""
    from datetime import UTC, datetime

    from lma.adapters.dotnet.sidecar import SidecarUnavailable
    from lma.memory.playbook import Memory, playbook_for
    from lma.migrate.catchup import accept_schema as accept
    from lma.migrate.catchup import plan_catchup, render_catchup, run_catchup, sync_legacy
    from lma.migrate.loop import LoopConfig, Migrator, sidecar_indexer
    from lma.migrate.run import plan_migration, write_run
    from lma.migrate.sandbox import DotnetSandbox

    s = get_settings()
    try:
        plan = plan_migration(
            target,
            solution=solution,
            repo=repo,
            workspace_root=s.lma_workspace_root,
            image=s.lma_roslyn_image,
        )
    except (ValueError, FileNotFoundError, SidecarUnavailable) as e:
        console.print(f"[red]{escape(str(e))}[/]")
        raise typer.Exit(2) from e
    sandbox = DotnetSandbox()
    jobs_store = _store(store)
    cw = None if plan_only else _worker(worker, model)
    mig = Migrator(
        project=plan.manifest.project,
        ws=plan.ws,
        units=plan.units,
        projects=plan.projects,
        store=jobs_store,
        sandbox=sandbox,
        worker=cw,
        indexer=sidecar_indexer(s.lma_roslyn_image),
        cfg=LoopConfig(unit_budget_usd=unit_budget, run_budget_usd=run_budget),
        portable=plan.portable,
        playbook=playbook_for(s.lma_workspace_root.resolve(), plan.manifest.project),
        log=_printer,
        reviewer=Reviewer.for_manifest(plan.manifest, getattr(cw, "model", None)),
    )

    async def go() -> None:
        t0 = datetime.now(UTC)
        head = sync_legacy(plan.manifest, plan.spec, plan.ws)
        cp = await plan_catchup(plan.ws, plan.units, jobs_store, plan.manifest.project)
        console.print(f"legacy head {head[:12]}; {len(cp.commits)} new commit(s)")
        if accept_schema:
            if not approver:
                raise typer.BadParameter("--accept-schema needs --approver <name>")
            files = [f for i in cp.items if i.action == "schema" for f in i.files]
            sha = accept(plan.ws, files, approver)
            Memory(s.lma_workspace_root.resolve(), plan.manifest.project).record_decision(
                "accept-schema", ", ".join(files) or "(none)", approver
            )
            console.print(f"schema scripts carried: {sha or 'nothing pending'}")
            cp = await plan_catchup(plan.ws, plan.units, jobs_store, plan.manifest.project)
        if not plan_only and cp.items:
            why = sandbox.available()
            if why:
                console.print(f"[red]sandbox unavailable: {escape(why)}[/]")
                raise typer.Exit(2)
            await run_catchup(mig, cp)
        result = {
            "command": "lma catchup " + " ".join(sys.argv[2:]),
            "plan_only": plan_only,
            "project": plan.manifest.project,
            "repo": plan.spec.name,
            "cost_usd": mig.spent,
            **cp.as_dict(),
        }
        jpath, mpath = write_run(
            RUNS_DIR, f"catchup-{plan.manifest.project}", t0, result, render_catchup
        )
        console.print(render_catchup(result))
        console.print(f"report: {mpath}\njson:   {jpath}")

    asyncio.run(go())


def migrate_status(
    project: Annotated[str, typer.Option("--project", "-p", envvar="LMA_PROJECT")],
    store: Annotated[str, typer.Option(help="postgres | memory")] = "postgres",
) -> None:
    """The job table for one project: one row per unit."""

    async def go() -> list[Any]:
        rows: list[Any] = await _store(store).list(project)
        return rows

    jobs = asyncio.run(go())
    t = Table(title=f"units of {project}")
    for col in ("repo", "unit", "status", "attempts", "cost", "updated", "detail"):
        t.add_column(col)
    for j in jobs:
        t.add_row(
            j.repo,
            j.name,
            j.status,
            str(j.attempts),
            f"${j.cost_usd:.2f}",
            j.updated,
            escape(j.detail[:70]),
        )
    console.print(t)


def register(app: typer.Typer) -> None:
    app.command("migrate")(migrate)
    app.command("migrate-status")(migrate_status)
    app.command("catchup")(catchup)
    app.command("env")(env)
    app.command("modeb")(modeb)
    app.command("deliver")(deliver)
    app.command("data-dryrun")(data_dryrun)
    app.command("optimize")(optimize)
    app.command("phpstan")(phpstan_cmd)
    from lma.cli_frontend import frontend  # F1 (React + TypeScript), UI parity

    app.command("frontend")(frontend)


def env(
    target: Annotated[Path, typer.Argument(exists=True, help="target folder or manifest.yaml")],
    build: Annotated[
        bool, typer.Option(help="docker build missing recipe images (network)")
    ] = False,
    smoke: Annotated[bool, typer.Option(help="run the smoke test where an image exists")] = True,
) -> None:
    """Environment resolver: runtime per repo, fallback-ladder rung, label, stand-ins."""
    from datetime import UTC, datetime

    from lma.envresolver.resolve import render_env, resolve_project
    from lma.planning.run import load_target

    s = get_settings()
    m = load_target(target, s.lma_workspace_root)
    from lma.winhost.config import configured_host

    host = configured_host(s)
    rs = resolve_project(
        m,
        build=build,
        smoke=smoke,
        windows_host=host.label if host else None,
        rector_dir=RUNS_DIR,
    )
    md = render_env(m.project, rs)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    stem = f"env-{m.project}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    (RUNS_DIR / f"{stem}.json").write_text(json.dumps([r.as_dict() for r in rs], indent=1))
    (RUNS_DIR / f"{stem}.md").write_text(md)
    t = Table(title=f"environments {m.project}")
    for col in ("repo", "language", "rung", "label", "image", "stand-ins", "smoke"):
        t.add_column(col)
    for r in rs:
        sm = "-" if r.smoke is None else ("passed" if r.smoke["ok"] else "FAILED")
        t.add_row(
            r.repo,
            str(r.profile.get("language")),
            f"{r.rung} {r.rung_name}",
            r.label,
            r.image or "-",
            str(len(r.stand_ins)),
            sm,
        )
    console.print(t)
    console.print(f"report: {RUNS_DIR / (stem + '.md')}")


def modeb(
    target: Annotated[Path, typer.Argument(exists=True, help="target folder or manifest.yaml")],
    repo: Annotated[str, typer.Option(help="the PHP or .NET repo to migrate")],
    endpoint: Annotated[
        list[str] | None, typer.Option(help="route, or 'VERB /route' for .NET (repeatable)")
    ] = None,
    worker: Annotated[str, typer.Option(help="claude | none")] = "claude",
    model: Annotated[str | None, typer.Option(help="model for the generator")] = None,
    max_attempts: int = 3,
    unit_budget: Annotated[float, typer.Option(help="USD cap per endpoint")] = 3.0,
    run_budget: Annotated[float, typer.Option(help="USD cap per run")] = 15.0,
    changed_only: Annotated[
        bool, typer.Option(help="catch-up: skip endpoints verified on unchanged legacy files")
    ] = False,
    phpstan: Annotated[
        bool, typer.Option(help="PHPStan findings feed the spec and add juggling cases")
    ] = True,
    windows_host: Annotated[
        bool,
        typer.Option(
            help="B2 .NET Framework: record on the configured Windows host "
            "(creates and deletes a cloud VM)"
        ),
    ] = False,
    rector: Annotated[
        bool, typer.Option(help="Rector (dry run) upgrade findings feed the spec notes")
    ] = True,
    trace: Annotated[
        bool, typer.Option(help="Xdebug traces of the legacy run -> runtime-confirmed graph")
    ] = False,
    legacy_image: Annotated[
        str | None, typer.Option(help="override the resolved legacy runtime image")
    ] = None,
    run_tag: Annotated[str, typer.Option(help="prefix for container / run names")] = "",
) -> None:
    """Mode B (B3 PHP, B2 .NET): record legacy endpoints, generate FastAPI, replay, verify.
    Re-running is the catch-up: endpoints are re-recorded and the existing port replayed;
    the agent is called only where the new recording no longer matches."""
    from datetime import UTC, datetime

    from lma.modeb.run import ModeBConfig, render_modeb, run_modeb
    from lma.modeb.stack import StackError
    from lma.planning.run import load_target

    s = get_settings()
    m = load_target(target, s.lma_workspace_root)
    w = None
    if worker == "claude":
        from lma.agents.workers.claude_fix import ClaudeFixWorker

        lang = next((r.language for r in m.repos if r.name == repo), "php")
        w = ClaudeFixWorker(s, model=model, profile="modeb-b2" if lang == "dotnet" else "modeb")
        for msg in w.prepare():
            console.print(f"[yellow]{escape(msg)}[/]")
    elif worker != "none":
        raise typer.BadParameter("--worker must be claude or none")
    cfg = ModeBConfig(
        max_attempts=max_attempts,
        unit_budget_usd=unit_budget,
        run_budget_usd=run_budget,
        only=set(endpoint) if endpoint else None,
        changed_only=changed_only,
        phpstan=phpstan,
        rector=rector,
        trace=trace,
        legacy_image=legacy_image,
        run_tag=run_tag,
    )
    if windows_host:
        from lma.winhost.config import require_host

        try:
            cfg.windows_host = require_host(s)
        except ValueError as e:
            console.print(f"[red]{escape(str(e))}[/]")
            raise typer.Exit(2) from e
    try:
        result = asyncio.run(run_modeb(m, repo, worker=w, cfg=cfg, log=_printer))
    except (ValueError, StackError) as e:
        console.print(f"[red]{escape(str(e))}[/]")
        raise typer.Exit(2) from e
    if result.get("runtime_calls"):
        result["graph_written"] = _write_runtime(m.project, result["runtime_calls"])
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    stem = f"modeb-{m.project}-{repo}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    (RUNS_DIR / f"{stem}.json").write_text(json.dumps(result, indent=1, default=str))
    md = render_modeb(result)
    (RUNS_DIR / f"{stem}.md").write_text(md)
    console.print(md)
    console.print(f"report: {RUNS_DIR / (stem + '.md')}")


def _write_runtime(project: str, reports: list[dict[str, Any]]) -> Any:
    """Observed calls -> the project's Neo4j graph; an unreachable graph is reported."""
    from lma.graph.runtime import write_runtime
    from lma.graph.store import GraphStore

    async def go() -> list[dict[str, int]]:
        store = GraphStore.from_settings(get_settings())
        try:
            await store.check()
            return [await write_runtime(store, project, r) for r in reports]
        finally:
            await store.close()

    try:
        return asyncio.run(go())
    except Exception as e:  # the run's evidence stays valid without the graph
        return f"not written: {str(e)[:200]}"


def deliver(
    target: Annotated[Path, typer.Argument(exists=True, help="target folder or manifest.yaml")],
    repo: Annotated[str, typer.Option(help="the repo to deliver")],
    mode: Annotated[str, typer.Option(help="A (.NET -> .NET 10) | B (PHP -> FastAPI)")] = "B",
    strangler: Annotated[bool, typer.Option(help="Mode B: run the proxy check")] = True,
    store: Annotated[str, typer.Option(help="Mode A job table: postgres | memory")] = "postgres",
) -> None:
    """PR bundles (patch + evidence + rollback) and strangler routing; never pushes."""
    from lma.delivery.run import deliver_modea, deliver_modeb, delivery_dir, render_delivery
    from lma.planning.run import load_target

    m = load_target(target, get_settings().lma_workspace_root)
    if repo not in {r.name for r in m.repos}:
        raise typer.BadParameter(f"no repo {repo!r} in {m.project}")

    async def jobs() -> list[Any]:
        rows: list[Any] = await _store(store).list(m.project, repo)
        return rows

    r = (
        deliver_modea(m, repo, asyncio.run(jobs()))
        if mode.upper() == "A"
        else deliver_modeb(m, repo, strangler=strangler)
    )
    console.print(render_delivery(r))
    console.print(f"written: {delivery_dir(m, repo)}")
    ok = r["bundles"]["series_check"].get("ok", True) and (
        r["strangler"] is None or r["strangler"].get("ok")
    )
    if not ok:
        raise typer.Exit(1)


def data_dryrun(
    target: Annotated[Path, typer.Argument(exists=True, help="target folder or manifest.yaml")],
    script: Annotated[Path, typer.Argument(exists=True, help="the .sql script")],
    database: Annotated[str, typer.Option(help="database name the app uses")] = "app",
) -> None:
    """Run a data / schema script on a synthetic sandbox copy (never a client database)."""
    from datetime import UTC, datetime

    from lma.delivery.data import dry_run, render_dry_run
    from lma.planning.run import load_target

    m = load_target(target, get_settings().lma_workspace_root)
    work = (m.workspace_root / m.project / "delivery").resolve()
    r = dry_run(m, script, database, work)
    md = render_dry_run(r)
    stem = f"data-dryrun-{m.project}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    (RUNS_DIR / f"{stem}.json").write_text(json.dumps(r, indent=1, default=str))
    (RUNS_DIR / f"{stem}.md").write_text(md)
    console.print(md)
    if not r.get("ok"):
        raise typer.Exit(1)


def optimize(
    target: Annotated[Path, typer.Argument(exists=True, help="target folder or manifest.yaml")],
    report: Annotated[str, typer.Option(help="report name (see analyze_report)")],
    candidate: Annotated[
        list[Path] | None, typer.Option(help="a rewrite script to evaluate (repeatable)")
    ] = None,
    worker: Annotated[str, typer.Option(help="rewrite agent: claude | none")] = "claude",
    model: Annotated[str | None, typer.Option(help="model for the rewrite agent")] = None,
    orders: Annotated[int, typer.Option(help="synthetic rows in the main table")] = 20_000,
    runs: Annotated[int, typer.Option(help="timed runs per probe (after a warm-up)")] = 3,
    budget: Annotated[float, typer.Option(help="USD cap for the rewrite agent")] = 3.0,
    ladder: Annotated[
        bool,
        typer.Option(help="also run ladder steps c-f (summary table, cache, blobs, async job)"),
    ] = False,
    policy: Annotated[
        Path | None,
        typer.Option(help="freshness policy YAML (default: <target>/optimization-policy.yaml)"),
    ] = None,
) -> None:
    """Optimization after parity: evaluate rewrites and indexes on a sandbox (identical
    results + measured speed-up), write reviewed scripts. Never touches a client database."""
    from lma.graph.store import GraphStore
    from lma.mcp_server.tools import GraphTools
    from lma.optimize.run import OptConfig, optimize_report, render_optimization
    from lma.optimize.sandbox import Scale
    from lma.planning.run import load_target

    s = get_settings()
    m = load_target(target, s.lma_workspace_root)

    async def analysis() -> dict[str, Any]:
        store = GraphStore.from_settings(s)
        try:
            await store.check()
            out: dict[str, Any] = await GraphTools(store, m.project).analyze_report(report)
            return out
        finally:
            await store.close()

    a = asyncio.run(analysis())
    if not a.get("results"):
        console.print(f"[red]{escape('; '.join(a.get('notes') or ['no analysis']))}[/]")
        raise typer.Exit(2)
    w = None
    if worker == "claude":
        from lma.agents.workers.claude_fix import ClaudeFixWorker

        w = ClaudeFixWorker(s, model=model, profile="sql")
        for msg in w.prepare():
            console.print(f"[yellow]{escape(msg)}[/]")
    elif worker != "none":
        raise typer.BadParameter("--worker must be claude or none")
    if policy is None:
        guess = (target if target.is_dir() else target.parent) / "optimization-policy.yaml"
        policy = guess if guess.is_file() else None
    cfg = OptConfig(
        scale=Scale(orders=orders),
        runs=runs,
        budget_usd=budget,
        ladder=ladder,
        policy_path=policy,
    )
    r = asyncio.run(
        optimize_report(
            m,
            a["results"]["report"]["name"],
            a["results"],
            worker=w,
            rewrite_files=candidate or [],
            cfg=cfg,
            log=_printer,
        )
    )
    console.print(render_optimization(r))
    console.print(f"written: {(m.workspace_root / m.project / 'optimize' / r['report']).resolve()}")


def phpstan_cmd(
    target: Annotated[Path, typer.Argument(exists=True, help="target folder or manifest.yaml")],
    repo: Annotated[str, typer.Option(help="the PHP repo to analyse")],
) -> None:
    """PHPStan with the strict rules on one PHP repo, offline in Docker (`make phpstan` builds
    the image). Writes runs/phpstan-<project>-<repo>.json and prints the counts."""
    import json

    from lma.adapters.php.phpstan import run_phpstan
    from lma.planning.run import load_target

    s = get_settings()
    m = load_target(target, s.lma_workspace_root)
    spec = next((r for r in m.repos if r.name == repo), None)
    if spec is None:
        raise typer.BadParameter(f"no repo {repo!r} in the manifest")
    rep = run_phpstan(m.repo_root(spec))
    if not rep.ran:
        console.print(f"[red]{escape(rep.error)}[/]")
        raise typer.Exit(2)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    out = RUNS_DIR / f"phpstan-{m.project}-{repo}.json"
    out.write_text(json.dumps(rep.as_dict(), indent=1), encoding="utf-8")
    console.print(
        f"{len(rep.findings)} finding(s) in {rep.files_with_findings} file(s), "
        f"{rep.seconds} s: {rep.counts}"
    )
    if rep.excluded:
        console.print(f"unparsable (excluded, listed as parse-error): {', '.join(rep.excluded)}")
    console.print(f"report: {out}")
