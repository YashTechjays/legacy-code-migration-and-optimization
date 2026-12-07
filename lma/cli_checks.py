"""CLI: `lma spot-check` (graph verification step 3: a model checks a sample of CALLS
edges) and `lma yarp-routes` (per-endpoint YARP routes for .NET web units). Registered on
the main app in lma/cli.py."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Annotated, Any

import typer
from neo4j.exceptions import ServiceUnavailable
from rich.console import Console
from rich.markup import escape

from lma.config import get_settings

console = Console()
REPO_ROOT = Path(__file__).resolve().parents[1]
RUNS_DIR = REPO_ROOT / "runs"


def spot_check(
    target: Annotated[Path, typer.Argument(exists=True, help="target folder or manifest.yaml")],
    n: Annotated[int, typer.Option("--n", help="edges to sample")] = 100,
    seed: Annotated[int, typer.Option(help="sampling seed")] = 7,
    min_per_stratum: Annotated[int, typer.Option(help="minimum edges per stratum")] = 8,
    repo: Annotated[str | None, typer.Option(help="only edges from this repo")] = None,
    model: Annotated[str | None, typer.Option(help="worker model (default: LMA model)")] = None,
    effort: Annotated[str | None, typer.Option(help="worker effort (default: LMA effort)")] = None,
    concurrency: Annotated[int, typer.Option(help="parallel model calls")] = 4,
    max_cost: Annotated[float, typer.Option(help="stop starting calls at this spend (USD)")] = 4.0,
    write: Annotated[bool, typer.Option(help="write spot_check props onto the edges")] = True,
) -> None:
    """A model spot-checks a stratified sample of CALLS edges; share confirmed with a 95% CI."""
    from lma.gateway.oneshot import complete
    from lma.graph.store import GraphStore
    from lma.graph.verify.run import load_target, run_spot_check
    from lma.graph.verify.spotcheck import choose_model

    s = get_settings()
    m = load_target(target, s.lma_workspace_root)
    choice = choose_model(m, model or s.lma_default_model)
    completer: Any
    if choice.route is not None:
        route = choice.route

        async def _second(system: str, prompt: str) -> Any:
            return await complete(route, system, prompt, max_tokens=800)

        completer = _second
    else:
        from lma.agents.workers.claude_completer import ClaudeCompleter

        cc = ClaudeCompleter(s, choice.model, effort)
        for warn in cc.prepare():
            console.print(f"[yellow]{escape(warn)}[/]")
        completer = cc
    console.print(f"model: {choice.model} ({choice.source}). {escape(choice.note)}")
    cmd = "lma spot-check " + " ".join(sys.argv[2:])
    done = [0]

    def tick(r: Any) -> None:
        done[0] += 1
        console.print(f"  [{done[0]}] {r.verdict:<11} {escape(r.call_site)}", highlight=False)

    async def _go() -> tuple[dict[str, Any], Path, Path]:
        store = GraphStore.from_settings(s)
        try:
            return await run_spot_check(
                target,
                store=store,
                completer=completer,
                choice=choice,
                n=n,
                seed=seed,
                min_per_stratum=min_per_stratum,
                repo=repo,
                concurrency=concurrency,
                max_cost_usd=max_cost,
                write=write,
                workspace_root=s.lma_workspace_root,
                runs_dir=RUNS_DIR,
                command=cmd,
                on_result=tick,
            )
        finally:
            await store.close()

    try:
        result, jpath, mpath = asyncio.run(_go())
    except ServiceUnavailable as e:
        console.print("[red]Neo4j is not reachable: run `make up`[/]")
        raise typer.Exit(2) from e
    except (ValueError, FileNotFoundError) as e:
        console.print(f"[red]{escape(str(e))}[/]")
        raise typer.Exit(2) from e
    sm = result["summary"]
    w = sm["weighted"] or {}
    console.print(
        f"answered {sm['answered']}/{sm['sampled']}: {sm['counts']}; share confirmed "
        f"{sm['confirmed_share_raw']} (CI {sm['confirmed_ci95_raw']}), weighted "
        f"{w.get('share')} (CI {w.get('ci95')}); cost {sm['cost_usd']}"
    )
    console.print(f"report: {mpath}\njson:   {jpath}")


def yarp_routes_cmd(
    target: Annotated[Path, typer.Argument(exists=True, help="target folder or manifest.yaml")],
    repo: Annotated[str, typer.Option(help=".NET repo in the manifest")],
    app_unit: Annotated[
        list[str] | None,
        typer.Option(
            "--app", help="web unit (name or .csproj) to route; default: every web project"
        ),
    ] = None,
    assume_migrated: Annotated[
        list[str] | None, typer.Option(help="preview: treat this unit as verified")
    ] = None,
    move: Annotated[
        list[str] | None, typer.Option(help="preview: send this route path to the migrated cluster")
    ] = None,
    validate: Annotated[
        bool, typer.Option(help="load in YARP (.NET 10, Docker) and probe")
    ] = False,
) -> None:
    """YARP routes per endpoint for a .NET repo's web units (strangler front end)."""
    from datetime import UTC, datetime

    from lma.delivery.run import yarp_routes
    from lma.delivery.yarp import render_routes_md
    from lma.graph.verify.run import load_target

    m = load_target(target, get_settings().lma_workspace_root)
    if repo not in {r.name for r in m.repos}:
        raise typer.BadParameter(f"no repo {repo!r} in {m.project}")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = RUNS_DIR / f"yarp-{m.project}-{repo}-{stamp}"
    r = yarp_routes(
        m,
        repo,
        apps=app_unit,
        assume_migrated=assume_migrated,
        move=move,
        validate=validate,
        out=out,
    )
    console.print(render_routes_md(r))
    c = r.get("check")
    if c:
        if c.get("error"):
            console.print(f"[red]YARP check did not run: {escape(c['error'])}[/]")
        else:
            console.print(
                f"YARP check: loaded={c['yarp_loaded']} {c['start_error'] or ''} "
                f"probes {c['probes']}, asserted {c['asserted']}, passed {c['passed']}, "
                f"failed {c['failed']}, not asserted (overlaps) "
                f"{len(c['not_asserted'])}"
            )
    console.print(f"written: {out}")
    if c and not c.get("ok"):
        raise typer.Exit(1)


def register(app: typer.Typer) -> None:
    app.command("spot-check")(spot_check)
    app.command("yarp-routes")(yarp_routes_cmd)
