"""CLI for the F1 frontend path: `lma frontend` (registered from lma/cli_migrate.py)."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer
from rich.markup import escape

from lma.cli_migrate import RUNS_DIR, _printer, console
from lma.config import get_settings


def _overlays(items: list[str] | None) -> dict[str, Path]:
    out: dict[str, Path] = {}
    for item in items or []:
        rel, sep, host = item.partition("=")
        p = Path(host).expanduser()
        if not sep or not rel or not p.is_file():
            raise typer.BadParameter(
                f"--overlay wants REPO_PATH=FILE with an existing file: {item}"
            )
        out[rel.strip().lstrip("/")] = p.resolve()
    return out


def frontend(
    target: Annotated[Path, typer.Argument(exists=True, help="target folder or manifest.yaml")],
    repo: Annotated[str, typer.Option(help="the repo whose pages to migrate")],
    page: Annotated[
        list[str] | None, typer.Option(help="route, e.g. /checkout.php (repeatable)")
    ] = None,
    worker: Annotated[
        str, typer.Option(help="claude | none (replay the existing port)")
    ] = "claude",
    model: Annotated[str | None, typer.Option(help="model for the page agent")] = None,
    max_attempts: int = 2,
    max_turns: int = 80,
    unit_budget: Annotated[float, typer.Option(help="USD cap per page")] = 3.0,
    run_budget: Annotated[float, typer.Option(help="USD cap per run")] = 8.0,
    overlay: Annotated[
        list[str] | None,
        typer.Option(help="stand-in file mounted read-only over a repo path: REPO_PATH=FILE"),
    ] = None,
    data_fixture: Annotated[
        Path | None, typer.Option(exists=True, help="SQL applied on top of the base data")
    ] = None,
    database: Annotated[str | None, typer.Option(help="database name the legacy code uses")] = None,
    shot_threshold: Annotated[float, typer.Option(help="share of pixels allowed to differ")] = 0.01,
    output: Annotated[
        Path | None, typer.Option(help="output repo (default under workspaces)")
    ] = None,
) -> None:
    """F1: record legacy pages in a browser, port them to React + TypeScript, check UI parity
    (rung 6) on every case incl. hidden data variants. Needs `make ui-sidecar` (lma-ui:1)."""
    from lma.frontend.run import F1Config, render_frontend, run_frontend
    from lma.modeb.stack import StackError
    from lma.planning.run import load_target

    s = get_settings()
    m = load_target(target, s.lma_workspace_root)
    w = None
    if worker == "claude":
        from lma.agents.workers.claude_fix import ClaudeFixWorker

        w = ClaudeFixWorker(s, model=model, profile="f1")
        for msg in w.prepare():
            console.print(f"[yellow]{escape(msg)}[/]")
    elif worker != "none":
        raise typer.BadParameter("--worker must be claude or none")
    cfg = F1Config(
        max_attempts=max_attempts,
        max_turns=max_turns,
        unit_budget_usd=unit_budget,
        run_budget_usd=run_budget,
        only=set(page) if page else None,
        shot_threshold=shot_threshold,
        overlays=_overlays(overlay),
        data_fixture=data_fixture.resolve() if data_fixture else None,
        database=database,
        output=output.resolve() if output else None,
    )
    try:
        result = asyncio.run(run_frontend(m, repo, worker=w, cfg=cfg, log=_printer))
    except (ValueError, StackError) as e:
        console.print(f"[red]{escape(str(e))}[/]")
        raise typer.Exit(2) from e
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    stem = f"f1-{m.project}-{repo}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    (RUNS_DIR / f"{stem}.json").write_text(json.dumps(result, indent=1, default=str))
    md = render_frontend(result)
    (RUNS_DIR / f"{stem}.md").write_text(md)
    console.print(md)
    ev_dir = Path(result["output_repo"]).parent / "evidence"
    console.print(f"report: {RUNS_DIR / (stem + '.md')}; evidence: {ev_dir}")
