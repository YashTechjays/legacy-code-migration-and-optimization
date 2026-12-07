"""CLI for the F2 UI path: `lma ui-port` (registered on the main app in lma/cli.py)."""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.markup import escape

from lma.config import get_settings

console = Console()
REPO_ROOT = Path(__file__).resolve().parents[1]
RUNS_DIR = REPO_ROOT / "runs"


def razor_profile() -> tuple[list[tuple[str, str, dict[str, Any], list[str]]], str, Any]:
    """The ClaudeFixWorker profile for F2: Mode A's tools minus run_tests, plus render."""
    from lma.agents.workers.claude_fix import TOOLS
    from lma.uiport.prompts import UI_GOALS, UI_SYSTEM, UI_TASK, render_ui_context
    from lma.uiport.tools import ui_tool_specs

    def render(task: Any, tools: Any) -> str:
        return UI_TASK.format(
            unit_name=task.unit_name,
            unit_path=task.unit_path,
            attempt=task.attempt,
            goal_text=UI_GOALS[task.goal],
            scope=", ".join(tools.scope),
            context=render_ui_context(task.context),
        )

    return ui_tool_specs(TOOLS), UI_SYSTEM, render


def blazor_profile() -> tuple[list[tuple[str, str, dict[str, Any], list[str]]], str, Any]:
    """The ClaudeFixWorker profile for F2 Blazor: as razor, render also returns the
    structure differences from the Razor-views build."""
    from lma.agents.workers.claude_fix import TOOLS
    from lma.uiport.prompts import BLAZOR_GOALS, BLAZOR_SYSTEM, UI_TASK, render_ui_context
    from lma.uiport.tools import ui_tool_specs

    def render(task: Any, tools: Any) -> str:
        return UI_TASK.format(
            unit_name=task.unit_name,
            unit_path=task.unit_path,
            attempt=task.attempt,
            goal_text=BLAZOR_GOALS[task.goal],
            scope=", ".join(tools.scope),
            context=render_ui_context(task.context),
        )

    return ui_tool_specs(TOOLS, structure=True), BLAZOR_SYSTEM, render


def _worker(kind: str, model: str | None, profile: str = "razor") -> Any:
    if kind == "none":
        return None
    if kind != "claude":
        raise typer.BadParameter("--worker must be claude or none")
    from lma.agents.workers.claude_fix import PROFILES, ClaudeFixWorker

    PROFILES.setdefault("razor", razor_profile())
    PROFILES.setdefault("blazor", blazor_profile())
    w = ClaudeFixWorker(get_settings(), model=model, profile=profile)
    for msg in w.prepare():
        console.print(f"[yellow]{escape(msg)}[/]")
    return w


def _printer(event: str, data: dict[str, Any]) -> None:
    if event == "tool":
        err = f" [red]{escape(str(data['error'])[:120])}[/]" if data.get("error") else ""
        console.print(f"[dim]    {data['tool']} {escape(json.dumps(data['args'])[:100])}{err}[/]")
        return
    colour = {"unit_end": "bold", "unit_blocked": "yellow", "unit_crash": "red"}.get(event, "cyan")
    console.print(f"[{colour}]{event}[/] {escape(json.dumps(data, default=str)[:400])}")


def _kv(items: list[str] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for it in items or []:
        k, sep, v = it.partition("=")
        if not sep or not k.strip():
            raise typer.BadParameter(f"expected KEY=VALUE, got {it!r}")
        out[k.strip()] = v
    return out


def ui_port(
    target_path: Annotated[
        Path,
        typer.Argument(exists=True, help="target folder or manifest.yaml", metavar="TARGET"),
    ],
    project: Annotated[str, typer.Option(help="the web project (name or .csproj path)")],
    solution: Annotated[str | None, typer.Option(help="repo-relative .sln")] = None,
    repo: Annotated[str | None, typer.Option(help="the .NET repo, if there are several")] = None,
    worker: Annotated[str, typer.Option(help="fix worker: claude | none")] = "claude",
    model: Annotated[str | None, typer.Option(help="model for the fix worker")] = None,
    max_attempts: int = 3,
    max_turns: int = 60,
    unit_budget: Annotated[float, typer.Option(help="USD cap for the agent")] = 3.0,
    render: Annotated[bool, typer.Option(help="run the render check (Docker)")] = True,
    setting: Annotated[
        list[str] | None,
        typer.Option(help="stand-in appSetting for the render run, KEY=VALUE (repeatable)"),
    ] = None,
    page: Annotated[
        list[str] | None, typer.Option(help="extra URL path to request (repeatable)")
    ] = None,
    store: Annotated[str, typer.Option(help="job table: postgres | memory")] = "postgres",
    key: Annotated[
        str | None, typer.Option(help="job-table project key (default <project>/f2)")
    ] = None,
    windows_host: Annotated[
        bool,
        typer.Option(
            help="rung 6: run the legacy MVC 5 app on the configured Windows host "
            "and compare with Playwright (creates and deletes a cloud VM)"
        ),
    ] = False,
    target: Annotated[
        str | None,
        typer.Option(
            help="F2 target: razor (MVC views, default) | blazor (static SSR); "
            "default from the manifest's migration_path.ui_target"
        ),
    ] = None,
    reference: Annotated[
        Path | None,
        typer.Option(
            help="blazor: the Razor-views build to compare page structure with "
            "(default: the Razor-views target's render copy in the workspace)"
        ),
    ] = None,
) -> None:
    """F2: port a .NET web project's UI to .NET 10, with checks: ASP.NET Core MVC views
    (default) or a Blazor Web App with static SSR (--target blazor). MVC 5 views are
    converted (rule pack, then the agent) and built; Web Forms get a spec and a draft for a
    person. UI parity against the legacy app (rung 6) runs only with --windows-host (the
    legacy UI needs .NET Framework on Windows)."""
    from lma.adapters.dotnet.sidecar import SidecarUnavailable
    from lma.cli_migrate import _store
    from lma.migrate.loop import sidecar_indexer
    from lma.migrate.sandbox import DotnetSandbox
    from lma.planning.run import load_target
    from lma.uiport.blazor import BLAZOR_HEADER, BlazorPorter, graph_routes, ui_target_for
    from lma.uiport.render import RenderCheck
    from lma.uiport.run import UiConfig, UiPorter, plan_ui, write_run

    s = get_settings()
    if target is None:
        try:
            target = ui_target_for(load_target(target_path, s.lma_workspace_root), repo)
        except (ValueError, FileNotFoundError) as e:
            console.print(f"[red]{escape(str(e))}[/]")
            raise typer.Exit(2) from e
    if target not in ("razor", "blazor"):
        raise typer.BadParameter("--target must be razor or blazor")
    blazor = target == "blazor"
    sandbox = DotnetSandbox(name_prefix="lma-f2-blz" if blazor else None)
    why = sandbox.available()
    if why:
        console.print(f"[red]sandbox unavailable: {escape(why)}[/]")
        raise typer.Exit(2)
    try:
        plan = plan_ui(
            target_path,
            project=project,
            solution=solution,
            repo=repo,
            workspace_root=s.lma_workspace_root,
            area="ui-blazor" if blazor else "ui",
        )
    except (ValueError, FileNotFoundError, SidecarUnavailable) as e:
        console.print(f"[red]{escape(str(e))}[/]")
        raise typer.Exit(2) from e
    job_key = key or (f"{plan.manifest.project}/f2-blazor" if blazor else plan.key)
    console.print(
        f"workspace: {plan.ws.root}\nbase: {escape(plan.base)}\ntarget: {target}\n"
        f"unit: {plan.project.name} ({plan.kind}), job key {job_key}"
    )
    cfg = UiConfig(
        max_attempts=max_attempts,
        max_turns=max_turns,
        unit_budget_usd=unit_budget,
        render=render,
        settings=_kv(setting),
        pages=list(page or []),
        key=key,
    )
    legacy_ui = None
    if windows_host and plan.kind == "mvc":
        from lma.uiport.parity import LegacyUi
        from lma.winhost.config import require_host

        try:
            host = require_host(s)
        except ValueError as e:
            console.print(f"[red]{escape(str(e))}[/]")
            raise typer.Exit(2) from e
        if not solution:
            console.print("[red]--windows-host needs --solution (MSBuild builds the .sln)[/]")
            raise typer.Exit(2)
        legacy_ui = LegacyUi(host, plan.ws.repo_dir(plan.ws.legacy_checkout()), solution,
                             plan.project.dir, cfg.settings)  # fmt: skip
    common: dict[str, Any] = {
        "store": _store(store),
        "sandbox": sandbox,
        "worker": _worker(worker, model, target) if plan.kind == "mvc" else None,
        "indexer": sidecar_indexer(s.lma_roslyn_image),
        "cfg": cfg,
        "log": _printer,
        "legacy_ui": legacy_ui,
    }
    porter: UiPorter
    if blazor:
        known = asyncio.run(graph_routes(s, plan.manifest.project, plan.spec.name))
        console.print(
            f"route facts: code + {len(known)} graph Endpoint node(s)"
            if known
            else "route facts: code only (the project is not in the graph)"
        )
        porter = BlazorPorter(
            plan,
            renderer=RenderCheck(name_prefix="lma-f2-blz", require_header=BLAZOR_HEADER),
            reference=reference,
            routes_from_graph=known,
            **common,
        )
    else:
        porter = UiPorter(plan, renderer=RenderCheck(), **common)
    t0 = datetime.now(UTC)
    job = asyncio.run(porter.run())
    jpath, mpath = write_run(
        RUNS_DIR,
        plan,
        job,
        porter.spent,
        "lma ui-port " + " ".join(sys.argv[2:]),
        t0,
        path=porter.PATH,
        key=porter.key,
    )
    console.print(
        f"[bold]{plan.project.name}: {job.status}[/] ({job.attempts} attempt(s), "
        f"${porter.spent:.2f}) {escape(job.detail[:300])}"
    )
    console.print(f"report: {mpath}\njson:   {jpath}\nevidence: {job.evidence}")


def register(app: typer.Typer) -> None:
    app.command("ui-port")(ui_port)
