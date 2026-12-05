"""`lma triage`: one .NET solution -> triage + hotspots -> runs/triage-<project>-<ts>.{json,md},
optionally written back onto the graph (Module, Function and Class properties)."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lma.adapters.dotnet.semantic import analyse_repo, dotnet_repos
from lma.graph.build import build_project
from lma.graph.store import GraphStore
from lma.ingest.churn import Churn, file_churn
from lma.ingest.git import clone_dir
from lma.ingest.manifest import GitSource, Manifest, discover_manifest, load_manifest
from lma.paths.b1_dotnet10 import load_triage_rules
from lma.planning.hotspots import hotspots
from lma.planning.report import render_triage
from lma.planning.triage import Thresholds, summarise, triage_projects


def load_target(target: Path, workspace_root: Path | None) -> Manifest:
    return (
        load_manifest(target, workspace_root)
        if target.is_file()
        else discover_manifest(target, workspace_root)
    )


def _churn(m: Manifest, repo: str, since: str | None) -> Churn:
    spec = next(r for r in m.repos if r.name == repo)
    if not isinstance(spec.source, GitSource):
        return Churn(False, "local tree: no git history for this repo", {})
    return file_churn(
        clone_dir(m.workspace_root, m.project, spec.source), spec.source.subdir, since
    )


def run_triage(
    target: Path,
    *,
    solution: str | None,
    repo: str | None,
    since: str | None,
    thresholds: Thresholds,
    workspace_root: Path | None,
    image: str,
    runs_dir: Path,
    command: str,
) -> tuple[dict[str, Any], Path, Path]:
    m = load_target(target, workspace_root)
    specs = dotnet_repos(m, repo)
    if len(specs) > 1:
        raise ValueError(
            f"several .NET repos: pick one with --repo ({', '.join(s.name for s in specs)})"
        )
    spec = specs[0]
    rules = load_triage_rules()
    a = analyse_repo(m, spec, solution, image)
    triages = triage_projects(
        spec.name,
        a.root,
        a.projects,
        a.semantic,
        rules,
        thresholds,
        missing_packages=a.missing_packages,
        portable=a.portable,
    )
    g, _ = build_project(m)
    churn = _churn(m, spec.name, since)
    files = {f for p in a.projects for f in p.files}
    hs = hotspots(
        g,
        repo=spec.name,
        churn=churn.files,
        churn_measured=churn.measured,
        churn_note=churn.reason
        if not churn.measured
        else f"{churn.commits} commits, {churn.reason}",
        only_paths=files,
    )
    ts = datetime.now(UTC)
    notes = list(a.notes)
    tfms = sorted({p.tfm or "?" for p in a.projects})
    if any(t not in ("v4.8", "net48") for t in tfms):
        notes.append(
            f"project targets {', '.join(tfms)}; all are compiled against the .NET "
            "Framework 4.8 reference assemblies (a superset for 4.x)"
        )
    if a.cached:
        notes.append("semantic analysis read from the cache for this commit")
    result: dict[str, Any] = {
        "kind": "triage",
        "project": m.project,
        "repo": spec.name,
        "solution": solution,
        "commit": a.sha,
        "generated_at": ts.isoformat(timespec="seconds"),
        "command": command,
        "rules_version": rules.version,
        "thresholds": asdict(thresholds),
        "notes": notes,
        "summary": summarise(triages),
        "projects": [t.as_dict() for t in triages],
        "hotspots": hs.as_dict(),
        "semantic": {
            "framework": a.semantic.get("framework"),
            "projects_compiled": len(a.semantic.get("projects", [])),
            "external_types": len(a.semantic.get("external", {})),
            "packages_restored": a.packages_dir is not None,
        },
    }
    runs_dir.mkdir(parents=True, exist_ok=True)
    stem = f"triage-{m.project}-{ts.strftime('%Y%m%dT%H%M%SZ')}"
    jpath, mpath = runs_dir / f"{stem}.json", runs_dir / f"{stem}.md"
    jpath.write_text(json.dumps(result, indent=1))
    mpath.write_text(render_triage(result))
    return result, jpath, mpath


async def write_triage_to_graph(store: GraphStore, result: dict[str, Any]) -> dict[str, int]:
    """Triage and hotspot properties on the project's graph (the project must be ingested)."""
    project, repo, run = result["project"], result["repo"], result["generated_at"]
    modules = [
        {
            "id": f"Module:{repo}:{p['path']}",
            "props": {
                "triage_bucket": p["bucket"],
                "pct_rewrite": p["pct"]["rewrite"],
                "pct_refactor": p["pct"]["refactor"],
                "pct_reuse": p["pct"]["reuse"],
                "needs_human": p["needs_human"],
                "human_reasons": p["human_reasons"],
                "triage_tags": [x["tag"] for x in p["reasons"]],
                "bind_coverage": p["bind_coverage"],
                "triage_confidence": p["confidence"],
                "triage_run": run,
            },
        }
        for p in result["projects"]
    ]
    funcs = [
        {"id": fid, "props": {"api_tags": tags}}
        for p in result["projects"]
        for fid, tags in p["function_tags"].items()
    ]
    classes = [
        {
            "id": c["uid"],
            "props": {
                "fan_in": c["fan_in"],
                "fan_out": c["fan_out"],
                "scc_size": c["scc_size"],
                "churn_commits": c["churn_commits"],
                "churn_lines": c["churn_lines"],
                "hotspot_score": c["score"],
                "hotspot_review": c["review"],
                "hotspot_run": run,
            },
        }
        for c in result["hotspots"]["classes"]
    ]
    return {
        "modules": await store.set_node_props(project, modules),
        "functions": await store.set_node_props(project, funcs),
        "classes": await store.set_node_props(project, classes),
    }
