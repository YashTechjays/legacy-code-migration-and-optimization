"""`lma deliver`: PR bundles, strangler routing, and (Mode B) the proxy check, written to
workspaces/<project>/delivery/<repo>/. Nothing is pushed anywhere: a person opens the PRs."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lma.delivery.bundles import modea_bundles, modeb_bundles
from lma.delivery.routes import as_rows, render_nginx, route_table
from lma.delivery.strangler import strangler_check
from lma.delivery.yarp import build_routes, render_routes_md, render_yarp_config, unit_statuses
from lma.delivery.yarp_check import YarpCheckUnavailable, run_check
from lma.envresolver.resolve import resolve_repo
from lma.graph.build import build_project
from lma.ingest.manifest import Manifest
from lma.migrate.workspace import open_workspace
from lma.modeb.run import output_repo
from lma.modeb.spec import EndpointSpec, build_spec, endpoints, make_cases


def delivery_dir(m: Manifest, repo: str) -> Path:
    d = (m.workspace_root / m.project / "delivery" / repo).resolve()
    (d / "bundles").mkdir(parents=True, exist_ok=True)
    return d


def deliver_modeb(m: Manifest, repo: str, *, strangler: bool = True) -> dict[str, Any]:
    spec_r = next(r for r in m.repos if r.name == repo)
    root = m.repo_root(spec_r)
    g, _ = build_project(m)
    specs: dict[str, EndpointSpec] = {}
    eps = endpoints(g, repo)
    for route, script, pat in eps:
        s = build_spec(m.project, repo, root, g, route, script, pat)
        s.cases = make_cases(s)
        specs[route] = s
    base = (m.workspace_root / m.project / "modeb").resolve()
    routes = route_table(eps, base / "evidence", lambda r: specs[r].slug)
    for rt in routes:
        if rt.status == "not migrated" and specs[rt.route].unsupported:
            rt.status = "gated: " + "; ".join(specs[rt.route].unsupported)
    out = delivery_dir(m, repo)
    (out / "routes.json").write_text(json.dumps(as_rows(routes), indent=1))
    (out / "strangler.nginx.conf").write_text(render_nginx(routes))
    app = output_repo(m, repo)
    report: dict[str, Any] = {
        "kind": "delivery",
        "project": m.project,
        "repo": repo,
        "path": "B3 PHP -> FastAPI",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "routes": as_rows(routes),
        "bundles": modeb_bundles(app, routes, out / "bundles"),
        "strangler": None,
    }
    if strangler:
        res = resolve_repo(spec_r, root)
        database = next(iter(specs.values())).database if specs else "app"
        if res.image is None:
            report["strangler"] = {"ok": False, "error": f"no runtime resolved ({res.label})"}
        else:
            report["strangler"] = strangler_check(
                m,
                routes=routes,
                specs=specs,
                legacy_root=root,
                legacy_image=res.image,
                env={v: "lma-stand-in" for v in res.profile.get("env_vars", [])},
                app_dir=app,
                recordings=base / "recordings",
                database=database,
                work=base,
            )
    _write(out, report)
    return report


def yarp_routes(
    m: Manifest,
    repo: str,
    *,
    apps: list[str] | None = None,
    assume_migrated: list[str] | None = None,
    move: list[str] | None = None,
    validate: bool = False,
    out: Path | None = None,
) -> dict[str, Any]:
    """YARP routes for one .NET repo's web units (lma/delivery/yarp.py), optionally loaded
    in the real YARP and probed (yarp_check.py). Writes strangler.yarp.json + routes."""
    spec_r = next(r for r in m.repos if r.name == repo)
    g, _ = build_project(m)
    ev = (m.workspace_root / m.project / "migration" / repo / "evidence").resolve()
    res = build_routes(g, repo, m.repo_root(spec_r), unit_statuses(ev), apps=apps,
                       assume_migrated=assume_migrated, move=move)  # fmt: skip
    config = render_yarp_config(res)
    res |= {
        "kind": "yarp-routes",
        "project": m.project,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "evidence_dir": str(ev),
        "preview": bool(assume_migrated or move),
        "check": None,
    }
    if validate:
        try:
            res["check"] = run_check(config, res["routes"])
        except YarpCheckUnavailable as e:
            res["check"] = {"ok": False, "error": str(e)}
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        (out / "strangler.yarp.json").write_text(config)
        (out / "yarp-routes.json").write_text(json.dumps(res, indent=1, default=str))
        (out / "yarp-routes.md").write_text(render_routes_md(res))
    return res


def deliver_modea(m: Manifest, repo: str, jobs: list[Any] | None = None) -> dict[str, Any]:
    spec_r = next(r for r in m.repos if r.name == repo)
    ws = open_workspace(m, spec_r)
    out = delivery_dir(m, repo)
    # .NET strangler front end: YARP, one route per endpoint of the repo's web units; only
    # routes of verified units go to the migrated cluster (yarp.py).
    yr = yarp_routes(m, repo, out=out)
    routes = [
        {"route": f"{','.join(r['methods']) or 'any'} {r['path']}", "status": r["status"],
         "upstream": r["cluster"]}
        for r in yr["routes"]
    ]  # fmt: skip
    flagged = sum(bool(r["flags"]) for r in yr["routes"])
    report: dict[str, Any] = {
        "kind": "delivery",
        "project": m.project,
        "repo": repo,
        "path": "B1 .NET Framework -> .NET 10",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "routes": routes,
        "routes_note": f"YARP config strangler.yarp.json: {len(routes)} route(s) from "
        f"{yr['handlers']} endpoint handler(s) in {len(yr['units'])} web unit(s); "
        f"{flagged} flagged for a person (yarp-routes.md); unmatched requests go to legacy",
        "bundles": modea_bundles(ws, out / "bundles", jobs),
        "strangler": None,
    }
    _write(out, report)
    return report


def _write(out: Path, report: dict[str, Any]) -> None:
    (out / "delivery.json").write_text(json.dumps(report, indent=1, default=str))
    (out / "README.md").write_text(render_delivery(report))


def render_delivery(r: dict[str, Any]) -> str:
    b = r["bundles"]
    sc = b["series_check"]
    out = [
        f"# Delivery: {r['project']} / {r['repo']} ({r['path']})",
        "",
        "Nothing here is pushed or merged: a person opens the pull requests, in order.",
        "",
        "## Pull request bundles",
        "",
        "| # | bundle | status | draft | files | +/- | merge after |",
        "|---:|---|---|---|---:|---|---|",
    ]
    for x in b["bundles"]:
        out.append(
            f"| {x['n']} | {x['title']} | {x['status']} | {'yes' if x['draft'] else 'no'} | "
            f"{len(x['files'])} | +{x['lines_added']}/-{x['lines_removed']} | "
            f"{', '.join(x['depends'])} |"
        )
    out += [
        "",
        f"Series check: applied in order on `{str(b['base'])[:12]}` the bundles "
        + (
            "reproduce the migrated tree exactly"
            if sc.get("reproduces")
            else "do NOT reproduce the migrated tree"
        )
        + "; reverted in reverse order they "
        + ("give the base back." if sc.get("revert_ok") else "do NOT give the base back."),
    ]
    if b["not_delivered"]:
        out += ["", "## Not delivered", "", "| unit | status | why |", "|---|---|---|"]
        out += [
            f"| {x['unit']} | {x['status']} | {str(x['why'])[:120]} |" for x in b["not_delivered"]
        ]
    if r["routes"]:
        out += ["", "## Routing (strangler)", "", "| route | status | goes to |", "|---|---|---|"]
        out += [f"| {x['route']} | {x['status']} | {x['upstream']} |" for x in r["routes"]]
    if r.get("routes_note"):
        out += ["", f"Routing: {r['routes_note']}."]
    s = r.get("strangler")
    if s:
        out += ["", "## Strangler check (generated nginx config, run in Docker)", ""]
        if s.get("error"):
            out.append(f"Did not run: {s['error']}")
        else:
            out += ["| route | expected | result | detail |", "|---|---|---|---|"]
            out += [
                f"| {e['route']} | {e['expected_upstream']} | {'ok' if e['ok'] else 'FAILED'} "
                f"| {e['detail']} |"
                for e in s["endpoints"]
            ]
    return "\n".join(out) + "\n"
