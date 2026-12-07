"""CLI for PHP upgrade review and runtime tracing: `lma rector`, `lma trace-calls`."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.markup import escape

from lma.cli_migrate import RUNS_DIR, _printer, console
from lma.config import get_settings


def rector(
    target: Annotated[Path, typer.Argument(exists=True, help="target folder or manifest.yaml")],
    repo: Annotated[str, typer.Option(help="the PHP repo to review")],
    to: Annotated[str, typer.Option(help="target PHP version of the level sets")] = "8.3",
    skip: Annotated[
        list[str] | None, typer.Option(help="Rector rule class to skip (repeatable)")
    ] = None,
) -> None:
    """Rector dry run (`make rector` builds the image), offline in Docker on a read-only mount:
    proposed changes per file and rule. Writes runs/rector-<project>-<repo>.json and the
    proposed diff runs/rector-<project>-<repo>.diff; never touches the checkout."""
    from lma.adapters.php.rector import run_rector
    from lma.planning.run import load_target

    s = get_settings()
    m = load_target(target, s.lma_workspace_root)
    spec = next((r for r in m.repos if r.name == repo), None)
    if spec is None:
        raise typer.BadParameter(f"no repo {repo!r} in the manifest")
    rep = run_rector(m.repo_root(spec), to=to, skip=skip)
    if not rep.ran:
        console.print(f"[red]{escape(rep.error)}[/]")
        raise typer.Exit(2)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    out = RUNS_DIR / f"rector-{m.project}-{repo}.json"
    out.write_text(json.dumps(rep.as_dict(), indent=1), encoding="utf-8")
    diff = RUNS_DIR / f"rector-{m.project}-{repo}.diff"
    diff.write_text(rep.unified_diff(), encoding="utf-8")
    console.print(
        f"{len(rep.findings)} finding(s) in {rep.files_changed} of {rep.files_scanned} file(s), "
        f"{rep.seconds} s, level sets up to PHP {rep.to}: {rep.counts}"
    )
    for rule, r in list(rep.by_rule().items())[:15]:
        console.print(
            f"  {rule}: {r['changes']} change(s) in {r['files']} file(s) "
            f"[{r['kind']}, PHP {r['version']}]"
        )
    bound, ev = rep.runtime_bound()
    if bound:
        console.print(
            f"legacy runtime must be older than PHP {bound} ({len(ev)} finding(s), "
            f"e.g. {ev[0].file}:{ev[0].line} {ev[0].rule})"
        )
    if rep.excluded:
        console.print(
            "unparsable (excluded, listed as parse-error): "
            + ", ".join(x["file"] for x in rep.excluded)
        )
    console.print(f"report: {out}\ndiff (not applied): {diff}")


def trace_calls(
    target: Annotated[Path, typer.Argument(exists=True, help="target folder or manifest.yaml")],
    repo: Annotated[str, typer.Option(help="the PHP repo to record")],
    endpoint: Annotated[list[str] | None, typer.Option(help="route (repeatable)")] = None,
    legacy_image: Annotated[
        str | None, typer.Option(help="legacy image with Xdebug (default: the resolved one)")
    ] = None,
    write_graph: Annotated[
        bool, typer.Option(help="write the observed facts to the project's Neo4j graph")
    ] = True,
    check_untraced: Annotated[
        bool, typer.Option(help="also record without Xdebug; responses must be identical")
    ] = True,
    run_tag: Annotated[str, typer.Option(help="prefix for container / run names")] = "",
    database: Annotated[
        str | None, typer.Option(help="database name the legacy config connects to")
    ] = None,
) -> None:
    """Record endpoints on the legacy PHP runtime with Xdebug function traces, then mark the
    graph's CALLS edges seen at runtime `runtime-confirmed` and settle dynamic call sites by
    their observed targets. Never removes an edge. No model is called."""
    from lma.graph.store import GraphStore
    from lma.modeb.run import ModeBConfig
    from lma.modeb.stack import StackError
    from lma.modeb.trace import record_traced, render, summary
    from lma.planning.run import load_target

    s = get_settings()
    m = load_target(target, s.lma_workspace_root)
    cfg = ModeBConfig(
        only=set(endpoint) if endpoint else None,
        phpstan=False,
        rector=False,
        legacy_image=legacy_image,
    )

    async def go() -> dict[str, Any]:
        store = GraphStore.from_settings(s) if write_graph else None
        try:
            return await record_traced(
                m,
                repo,
                cfg,
                log=_printer,
                run_tag=run_tag,
                store=store,
                check_untraced=check_untraced,
                database=database,
            )
        finally:
            if store is not None:
                await store.close()

    try:
        result = asyncio.run(go())
    except (ValueError, StackError) as e:
        console.print(f"[red]{escape(str(e))}[/]")
        raise typer.Exit(2) from e
    result["summary"] = summary(result)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    stem = f"trace-{m.project}-{repo}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    (RUNS_DIR / f"{stem}.json").write_text(json.dumps(result, indent=1, default=str))
    md = render(result)
    (RUNS_DIR / f"{stem}.md").write_text(md)
    console.print(md)
    console.print(f"report: {RUNS_DIR / (stem + '.md')}")


def register(app: typer.Typer) -> None:
    app.command("rector")(rector)
    app.command("trace-calls")(trace_calls)
