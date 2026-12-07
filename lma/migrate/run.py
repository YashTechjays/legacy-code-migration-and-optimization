"""`lma migrate`: plan the units of one .NET repo (triage gates), open the migration
workspace, run the Mode A loop, write a run report (runs/migrate-<project>-<ts>.{json,md})."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lma.adapters.dotnet.projects import ProjectInfo
from lma.adapters.dotnet.semantic import analyse_repo, dotnet_repos
from lma.ingest.manifest import Manifest, RepoSpec
from lma.migrate.jobs import Job, JobStore
from lma.migrate.loop import NO_BASELINE, Log, LoopConfig, MethodIndexer, Migrator, Playbook
from lma.migrate.sandbox import DotnetSandbox
from lma.migrate.units import Unit, plan_units
from lma.migrate.worker import FixWorker
from lma.migrate.workspace import MigrationWorkspace, open_workspace
from lma.paths.b1_dotnet10 import load_triage_rules
from lma.planning.run import load_target
from lma.planning.triage import Thresholds, triage_projects
from lma.verification.review import Reviewer
from lma.winhost.base import WindowsHost
from lma.winhost.jobs import LegacyTests, assembly_of, run_legacy_tests


@dataclass
class MigrationPlan:
    manifest: Manifest
    spec: RepoSpec
    ws: MigrationWorkspace
    units: list[Unit]
    projects: dict[str, ProjectInfo]
    portable: dict[str, bool | None]
    solution: str | None
    legacy_sha: str | None


def plan_migration(
    target: Path,
    *,
    solution: str | None,
    repo: str | None,
    workspace_root: Path | None,
    image: str,
) -> MigrationPlan:
    m = load_target(target, workspace_root)
    specs = dotnet_repos(m, repo)
    if len(specs) > 1:
        raise ValueError(
            f"several .NET repos: pick one with --repo ({', '.join(s.name for s in specs)})"
        )
    spec = specs[0]
    a = analyse_repo(m, spec, solution, image)
    triage = triage_projects(
        spec.name,
        a.root,
        a.projects,
        a.semantic,
        load_triage_rules(),
        Thresholds(),
        missing_packages=a.missing_packages,
        portable=a.portable,
    )
    units = plan_units(spec.name, a.projects, triage)
    portable = {
        f"{k.id}/{k.version}": a.portable(f"{k.id}/{k.version}")
        for p in a.projects
        for k in p.packages
    }
    ws = open_workspace(m, spec)
    return MigrationPlan(
        m, spec, ws, units, {p.path: p for p in a.projects}, portable, solution, a.sha
    )


async def run_migration(
    plan: MigrationPlan,
    *,
    store: JobStore,
    sandbox: DotnetSandbox,
    worker: FixWorker | None,
    indexer: MethodIndexer | None,
    cfg: LoopConfig,
    runs_dir: Path,
    command: str,
    playbook: Playbook | None = None,
    log: Log | None = None,
    windows_host: WindowsHost | None = None,
) -> tuple[dict[str, Any], Path, Path]:
    legacy = legacy_baseline(plan, windows_host, log) if windows_host is not None else None
    mig = Migrator(
        project=plan.manifest.project,
        ws=plan.ws,
        units=plan.units,
        projects=plan.projects,
        store=store,
        sandbox=sandbox,
        worker=worker,
        indexer=indexer,
        cfg=cfg,
        portable=plan.portable,
        playbook=playbook,
        log=log,
        reviewer=Reviewer.for_manifest(plan.manifest, getattr(worker, "model", None)),
        legacy_tests=legacy,
    )
    t0 = datetime.now(UTC)
    jobs = await mig.run()
    result = report(plan, jobs, command, t0, mig.spent, worker)
    result["legacy_tests"] = (
        legacy.as_dict() if legacy is not None else {"ran": False, "reason": NO_BASELINE}
    )
    jpath, mpath = write_run(runs_dir, f"migrate-{plan.manifest.project}", t0, result)
    return result, jpath, mpath


def legacy_baseline(
    plan: MigrationPlan, host: WindowsHost, log: Log | None = None
) -> LegacyTests | None:
    """Run the legacy test projects on .NET Framework (Windows host), once per run."""
    tests = {
        u.name: (u.dir, assembly_of(plan.ws.repo_dir(plan.ws.legacy_checkout()), u.path))
        for u in plan.units
        if u.is_test
    }
    if not tests or not plan.solution:
        if log:
            log("legacy_tests", {"ran": False, "reason": "no test project or no solution"})
        return None
    root = plan.ws.repo_dir(plan.ws.legacy_checkout())
    if log:
        log("legacy_tests_start", {"host": host.label, "projects": sorted(tests)})
    res = run_legacy_tests(host, root, plan.solution, tests)
    if log:
        log("legacy_tests", {"build_ok": res.build.ok,
                             "projects": {n: res.summary(n) for n in tests}})  # fmt: skip
    return res


def write_run(
    runs_dir: Path,
    prefix: str,
    t0: datetime,
    result: dict[str, Any],
    render: Callable[[dict[str, Any]], str] | None = None,
) -> tuple[Path, Path]:
    runs_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{prefix}-{t0.strftime('%Y%m%dT%H%M%SZ')}"
    jpath, mpath = runs_dir / f"{stem}.json", runs_dir / f"{stem}.md"
    jpath.write_text(json.dumps(result, indent=1, default=str))
    mpath.write_text((render or render_run)(result))
    return jpath, mpath


def report(
    plan: MigrationPlan,
    jobs: list[Job],
    command: str,
    t0: datetime,
    spent: float,
    worker: FixWorker | None,
) -> dict[str, Any]:
    by_id = {j.unit: j for j in jobs}
    rows: list[dict[str, Any]] = []
    for u in plan.units:
        j = by_id.get(u.id)
        rows.append(
            {
                "order": u.order,
                "name": u.name,
                "path": u.path,
                "kind": u.kind,
                "test": u.is_test,
                "bucket": u.bucket,
                "gate": u.gate_reasons,
                "status": j.status if j else "not run",
                "attempts": j.attempts if j else 0,
                "cost_usd": j.cost_usd if j else 0.0,
                "detail": j.detail if j else "",
                "evidence": j.evidence if j else None,
                "commit": j.commit if j else None,
                "approved_by": j.approved_by if j else None,
            }
        )
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return {
        "kind": "migration-run",
        "project": plan.manifest.project,
        "repo": plan.spec.name,
        "solution": plan.solution,
        "path": "B1 .NET Framework -> .NET 10",
        "legacy_commit": plan.legacy_sha,
        "cutoff": plan.ws.cutoff(),
        "migration_head": plan.ws.head(),
        "workspace": str(plan.ws.root),
        "started_at": t0.isoformat(timespec="seconds"),
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "command": command,
        "worker": {
            "backend": getattr(worker, "backend", None),
            "model": getattr(worker, "model", None),
        },
        "cost_usd": round(spent, 4),
        "counts": counts,
        "units": rows,
    }


def render_run(r: dict[str, Any]) -> str:
    out = [
        f"# Migration run: {r['project']} / {r['repo']}",
        "",
        f"{r['path']}. Legacy cutoff `{(r['cutoff'] or '')[:12]}`, migration branch head "
        f"`{(r['migration_head'] or '')[:12]}`. Worker: {r['worker']['backend'] or 'none'} "
        f"({r['worker']['model'] or '-'}). Agent cost ${r['cost_usd']:.2f}. "
        f"{r['started_at']} -> {r['finished_at']}. Command: `{r['command']}`.",
        "",
        "Status meanings: verified = builds and the existing tests that cover it pass, guards "
        "clean; compiles = builds, no test covers it; needs-review = builds but a guard "
        "fired; gated = waits for a person; blocked = a dependency is not migrated.",
        "",
        "| Status | Units |",
        "|---|---:|",
    ]
    out += [f"| {k} | {v} |" for k, v in sorted(r["counts"].items())]
    out += [
        "",
        "| # | Unit | Kind | Status | Attempts | Cost | Detail |",
        "|---:|---|---|---|---:|---:|---|",
    ]
    for u in r["units"]:
        out.append(
            f"| {u['order']} | {u['name']} | {u['kind']}{' (tests)' if u['test'] else ''} "
            f"| **{u['status']}** | {u['attempts']} | ${u['cost_usd']:.2f} | "
            f"{str(u['detail']).replace('|', '/')[:160]} |"
        )
    return "\n".join(out) + "\n"
