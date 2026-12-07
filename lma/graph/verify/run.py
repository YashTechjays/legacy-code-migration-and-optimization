"""`lma verify-graph`: compiler check of the .NET call edges, a second build, the Neo4j
read-back -> runs/verify-<project>-<ts>.{json,md}; verdicts written onto the CALLS edges."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lma.adapters.dotnet.semantic import analyse_repo, dotnet_repos
from lma.graph.build import build_project
from lma.graph.store import GraphStore
from lma.graph.verify.compiler import check_calls
from lma.graph.verify.rebuild import build_twice, canonical, diff_store
from lma.graph.verify.report import render_verify
from lma.graph.verify.spotcheck import (
    EDGE_QUERY,
    Completer,
    ModelChoice,
    SpotResult,
    check_edges,
    edges_from_rows,
    render_spotcheck,
    repo_roots,
    sample_edges,
    summarise,
    verdict_rows,
)
from lma.ingest.manifest import Manifest, discover_manifest, load_manifest
from lma.ir import EdgeKind, IRGraph


def load_target(target: Path, workspace_root: Path | None) -> Manifest:
    return (
        load_manifest(target, workspace_root)
        if target.is_file()
        else discover_manifest(target, workspace_root)
    )


async def run_verify(
    target: Path,
    *,
    repo: str | None,
    solution: str | None,
    rebuild: bool,
    store: GraphStore | None,
    workspace_root: Path | None,
    image: str,
    runs_dir: Path,
    command: str,
) -> tuple[dict[str, Any], Path, Path]:
    m = load_target(target, workspace_root)
    g, _ = build_project(m)
    notes: list[str] = []
    compiler = []
    for spec in dotnet_repos(m, repo):
        a = analyse_repo(m, spec, solution, image)
        chk = check_calls(g, spec.name, a.semantic)
        compiler.append({**chk.as_dict(), "commit": a.sha})
        notes += [f"{spec.name}: {n}" for n in a.notes]
    diffs = []
    if rebuild:
        diffs.append(build_twice(target, workspace_root).as_dict())
    if store is not None:
        nodes, edges = await store.export_project(m.project)
        if nodes:
            diffs.append(diff_store(canonical(g), nodes, edges).as_dict())
            await _write_verdicts(store, m.project, compiler, _now())
        else:
            notes.append(f"project {m.project!r} is not in Neo4j: run `lma ingest` first")
    ts = datetime.now(UTC)
    result = {
        "kind": "verify",
        "project": m.project,
        "generated_at": ts.isoformat(timespec="seconds"),
        "command": command,
        "compiler": compiler,
        "rebuild": diffs,
        "notes": notes,
        "graph": _counts(g),
    }
    jpath, mpath = _write(runs_dir, f"verify-{m.project}-{ts.strftime('%Y%m%dT%H%M%SZ')}", result)
    return result, jpath, mpath


def _write(runs_dir: Path, stem: str, result: dict[str, Any]) -> tuple[Path, Path]:
    runs_dir.mkdir(parents=True, exist_ok=True)
    jpath, mpath = runs_dir / f"{stem}.json", runs_dir / f"{stem}.md"
    jpath.write_text(json.dumps(result, indent=1))
    mpath.write_text(render_verify(result))
    return jpath, mpath


def _counts(g: IRGraph) -> dict[str, int]:
    out: dict[str, int] = {}
    for e in g.edges.values():
        out[e.kind.value] = out.get(e.kind.value, 0) + 1
    return dict(sorted(out.items()))


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


async def _write_verdicts(
    store: GraphStore, project: str, compiler: list[dict[str, Any]], run: str
) -> None:
    rows = [
        {
            "src": e["src"],
            "dst": e["dst"],
            "props": {"verify": e["status"], "verify_detail": e["detail"], "verify_run": run},
        }
        for c in compiler
        for e in c["edges"]
    ]
    await store.set_edge_props(project, EdgeKind.CALLS, rows)


async def run_spot_check(
    target: Path,
    *,
    store: GraphStore,
    completer: Completer,
    choice: ModelChoice,
    n: int,
    seed: int,
    min_per_stratum: int,
    repo: str | None,
    concurrency: int,
    max_cost_usd: float,
    write: bool,
    workspace_root: Path | None,
    runs_dir: Path,
    command: str,
    on_result: Callable[[SpotResult], None] | None = None,
) -> tuple[dict[str, Any], Path, Path]:
    """`lma spot-check`: a model checks a stratified sample of CALLS edges (step 3)."""
    m = load_target(target, workspace_root)
    rows = await store.query(EDGE_QUERY, p=m.project)
    if not rows:
        raise ValueError(f"project {m.project!r} has no CALLS edges in Neo4j: run `lma ingest`")
    usable = edges_from_rows(rows)
    edges = [e for e in usable if repo is None or e.repo == repo]
    roots, notes = repo_roots(m)
    sample, plan = sample_edges(edges, n, seed, min_per_stratum)
    results = await check_edges(sample, roots, completer, concurrency=concurrency,
                                max_cost_usd=max_cost_usd, on_result=on_result)  # fmt: skip
    ts = datetime.now(UTC)
    run = ts.isoformat(timespec="seconds")
    written = 0
    if write:
        written = await store.set_edge_props(m.project, EdgeKind.CALLS, verdict_rows(results, run))
    result = {
        "kind": "spot-check",
        "project": m.project,
        "generated_at": run,
        "command": command,
        "seed": seed,
        "n_requested": n,
        "min_per_stratum": min_per_stratum,
        "repo": repo,
        "population": len(edges),
        "population_skipped": len(rows) - len(usable),
        "model_choice": choice.as_dict(),
        "plan": plan,
        "summary": summarise(results, plan),
        "results": [asdict(r) for r in results],
        "edges_written": written,
        "notes": notes,
    }
    jpath, mpath = _write_spot(runs_dir, f"spotcheck-{m.project}-{ts:%Y%m%dT%H%M%SZ}", result)
    return result, jpath, mpath


def _write_spot(runs_dir: Path, stem: str, result: dict[str, Any]) -> tuple[Path, Path]:
    runs_dir.mkdir(parents=True, exist_ok=True)
    jpath, mpath = runs_dir / f"{stem}.json", runs_dir / f"{stem}.md"
    jpath.write_text(json.dumps(result, indent=1, default=str))
    mpath.write_text(render_spotcheck(result))
    return jpath, mpath
