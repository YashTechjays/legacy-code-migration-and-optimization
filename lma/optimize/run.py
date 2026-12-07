"""`lma optimize`: for one report, after parity, evaluate optimization candidates in ladder
order (rewrite, then index, then both) on a sandbox and write the accepted ones as
reviewed migration scripts with evidence. Later ladder steps (summary table, cache,
pre-generation, async job) stay recommendations: they need product / client decisions."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lma.graph.build import build_project
from lma.ingest.manifest import Manifest
from lma.migrate.worker import FixTask, FixWorker
from lma.modeb.spec import build_spec, endpoints
from lma.optimize.evaluate import Candidate, Verdict, evaluate
from lma.optimize.prompts import OPT_VERSION
from lma.optimize.sandbox import FROZEN_NOW, Probe, Scale
from lma.optimize.tools import OptTools

Log = Callable[[str, dict[str, Any]], None]
_PROC = re.compile(r"CREATE\s+(?:DEFINER\s*=\s*\S+\s+)?PROCEDURE\s+`?(\w+)`?\s*\(([^)]*)\)", re.I)
_VIEW = re.compile(r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:\w+\s*=\s*\S+\s+)*VIEW\s+`?(\w+)`?", re.I)


@dataclass
class OptConfig:
    scale: Scale = field(default_factory=Scale)
    check_scale: Scale = field(default_factory=lambda: Scale(users=200, orders=4000))
    runs: int = 3
    max_attempts: int = 2
    max_turns: int = 40
    budget_usd: float = 3.0
    ladder: bool = False  # also run steps (c)-(f) (summary table, cache, blobs, async)
    policy_path: Path | None = None  # per-report freshness policy (client sign-off)
    hit_runs: int = 50  # timed cache hits / blob reads per request


def sql_objects(m: Manifest) -> dict[str, tuple[str, str]]:
    """name -> (repo/path, file text) for every procedure and view in the repos."""
    out: dict[str, tuple[str, str]] = {}
    for spec in m.repos:
        root = m.repo_root(spec)
        for p in sorted(root.rglob("*.sql")) if root.is_dir() else []:
            text = p.read_text(encoding="utf-8", errors="replace")
            for rx in (_PROC, _VIEW):
                for mt in rx.finditer(text):
                    out.setdefault(mt.group(1), (f"{spec.name}/{p.relative_to(root)}", text))
    return out


def probes_for(
    names: list[str], objects: dict[str, tuple[str, str]]
) -> tuple[list[Probe], list[str]]:
    year = int(FROZEN_NOW[:4])
    probes, notes = [], []
    for n in names:
        _, text = objects[n]
        pm = next((x for x in _PROC.finditer(text) if x.group(1) == n), None)
        if pm is None:  # a view
            probes.append(Probe(n, f"SELECT * FROM `{n}`", ordered=False))  # noqa: S608 - \w+ name
            continue
        params = [p.split() for p in pm.group(2).split(",") if p.strip()]
        params = [p[1:] if p[0].upper() in ("IN", "OUT", "INOUT") else p for p in params]
        if not params:
            probes.append(Probe(n, f"CALL `{n}`()", "ORDER BY" in text.upper()))
            continue
        if len(params) == 1 and "year" in params[0][0].lower():
            values = [year, year - 1, year - 2, 1999]
        elif len(params) == 1 and params[0][1].upper().startswith("INT"):
            values = [1, 0, 2]
        else:
            notes.append(f"{n}: parameters {pm.group(2).strip()} not probed (no value rule)")
            continue
        for v in values:
            probes.append(Probe(f"{n}({v})", f"CALL `{n}`({v})", "ORDER BY" in text.upper()))
    return probes, notes


def parity_gate(m: Manifest, chain: list[dict[str, Any]]) -> tuple[bool, str, str | None]:
    """Optimize only after parity: the report's entry code must be migrated and verified.
    Returns (ok, detail, database)."""
    entry = next((c["to"] for c in chain if c["from"].startswith("Report:")), None)
    if entry is None or not entry.startswith("Function:"):
        return False, "no entry code found for the report in the graph", None
    _, repo, rest = entry.split(":", 2)
    path = rest.split("#")[0]
    ev_dir = (m.workspace_root / m.project / "modeb" / "evidence").resolve()
    for p in sorted(ev_dir.glob("*.json")):
        ev = json.loads(p.read_text())
        u = ev.get("unit", {})
        if u.get("repo") == repo and u.get("path") == path:
            if ev.get("status") != "verified":
                return False, f"{repo}/{path} is {ev.get('status')}, not verified", None
            g, _ = build_project(m)
            spec_r = next(r for r in m.repos if r.name == repo)
            db = next(
                (
                    build_spec(m.project, repo, m.repo_root(spec_r), g, r, s, pt).database
                    for r, s, pt in endpoints(g, repo)
                    if s == path
                ),
                "app",
            )
            return True, f"{repo}/{path} verified ({p.name})", db
    return False, f"{repo}/{path} has not been migrated with evidence yet", None


def index_candidate(analysis: dict[str, Any]) -> Candidate | None:
    ddl = [
        a["proposed_ddl"]
        for s in analysis.get("suggestions", [])
        if s.get("step") == "index"
        for a in s.get("actions", [])
        if a.get("proposed_ddl")
    ]
    if not ddl:
        return None
    return Candidate(
        "index",
        "index",
        "Indexes for the join and date-range columns",
        "\n".join(ddl) + "\n",
        "analysis",
        "index",
    )


async def agent_rewrite(
    worker: FixWorker,
    m: Manifest,
    report: str,
    names: list[str],
    objects: dict[str, tuple[str, str]],
    analysis: dict[str, Any],
    probes: list[Probe],
    *,
    database: str,
    work: Path,
    cfg: OptConfig,
    log: Log,
) -> tuple[Candidate | None, list[dict[str, Any]], float]:
    def check(sql: str) -> dict[str, Any]:
        c = Candidate("check", "rewrite", "agent check", sql, "agent", "rewrite")
        v = evaluate(m, c, probes, database=database, work=work, scale=cfg.check_scale, runs=1)
        return {
            "status": v.status,
            "problems": v.why,
            "parity": v.parity,
            "speedup": v.speedup,
            "totals": v.timings.get("total"),
        }

    facts = {
        k: analysis.get(k) for k in ("dependency_chain", "sql_smells", "query_stats", "tables")
    }
    facts["suggestions"] = [
        s for s in analysis.get("suggestions", []) if s.get("step") == "rewrite"
    ]
    facts["probes"] = [p.__dict__ for p in probes]
    facts["sandbox"] = {"check_scale": asdict(cfg.check_scale), "frozen_now": FROZEN_NOW}
    tools = OptTools(
        {n: objects[n][1] for n in names},
        facts,
        check,
        on_call=lambda c: log("tool", {"unit": report, **c}),
    )
    attempts, cost, prev = [], 0.0, None
    for n in range(1, cfg.max_attempts + 1):
        ctx: dict[str, Any] = {}
        if prev is not None:
            ctx["previous"] = prev.error or prev.summary
            if tools.candidate:
                ctx["failures"] = check(tools.candidate)["problems"]
        task = FixTask(
            project=m.project,
            unit_name=report,
            unit_path=", ".join(names),
            kind="sql",
            goal="rewrite",
            attempt=n,
            context=ctx,
            max_turns=cfg.max_turns,
            budget_usd=round(cfg.budget_usd - cost, 2),
        )
        log("attempt_start", {"unit": report, "n": n})
        prev = await worker.fix(task, tools)
        cost += prev.cost_usd
        attempts.append(
            {
                "n": n,
                "cost_usd": prev.cost_usd,
                "turns": prev.turns,
                "tool_calls": prev.tool_calls,
                "model": prev.model,
                "error": prev.error,
                "summary": prev.summary,
            }
        )
        log("attempt_end", {"unit": report, "n": n, "cost_usd": prev.cost_usd})
        if tools.candidate and check(tools.candidate)["status"] == "accepted":
            break
        if cost >= cfg.budget_usd - 0.05:
            break
    if not tools.candidate:
        return None, attempts, cost
    return (
        Candidate(
            "rewrite",
            "rewrite",
            f"Set-based rewrite of {', '.join(names)}",
            tools.candidate,
            "agent",
            "rewrite",
        ),
        attempts,
        cost,
    )


async def optimize_report(
    m: Manifest,
    report: str,
    analysis: dict[str, Any],
    *,
    worker: FixWorker | None,
    rewrite_files: list[Path],
    cfg: OptConfig,
    log: Log,
) -> dict[str, Any]:
    out_dir = (m.workspace_root / m.project / "optimize" / report).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    chain = analysis.get("dependency_chain", [])
    res: dict[str, Any] = {
        "kind": "optimization",
        "project": m.project,
        "report": report,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "prompt_version": OPT_VERSION,
        "frozen_now": FROZEN_NOW,
        "scale": asdict(cfg.scale),
        "candidates": [],
        "verdicts": [],
        "cost_usd": 0.0,
    }
    ok, detail, database = parity_gate(m, chain)
    res["gate"] = {"ok": ok, "detail": detail}
    if not ok or database is None:
        res["status"] = "blocked: optimize after parity"
        _write(out_dir, res)
        return res
    objects = sql_objects(m)
    names = [c["to"].split(":")[-1] for c in chain if c.get("to_kind") in ("StoredProc", "DbView")]
    names = [n for n in dict.fromkeys(names) if n in objects]
    probes, notes = probes_for(names, objects)
    res["objects"] = {n: objects[n][0] for n in names}
    res["probes"] = [p.__dict__ for p in probes]
    res["notes"] = notes
    work = out_dir / "sandbox"
    cands: list[Candidate] = []
    for i, f in enumerate(rewrite_files, 1):
        cands.append(
            Candidate(
                f"rewrite-file-{i}",
                "rewrite",
                f"Rewrite from {f.name}",
                f.read_text(encoding="utf-8"),
                "file",
                "rewrite",
            )
        )
    if worker is not None and names:
        c, attempts, cost = await agent_rewrite(
            worker,
            m,
            report,
            [n for n in names if n in objects],
            objects,
            analysis,
            probes,
            database=database,
            work=work,
            cfg=cfg,
            log=log,
        )
        res["agent"] = {
            "attempts": attempts,
            "backend": getattr(worker, "backend", None),
            "model": getattr(worker, "model", None),
        }
        res["cost_usd"] = round(cost, 4)
        if c is not None:
            cands.append(c)
    ic = index_candidate(analysis)
    if ic is not None:
        cands.append(ic)
    verdicts: dict[str, Verdict] = {}
    for c in cands:
        log("candidate_start", {"unit": report, "candidate": c.id, "kind": c.kind})
        v = evaluate(m, c, probes, database=database, work=work, scale=cfg.scale, runs=cfg.runs)
        verdicts[c.id] = v
        log(
            "candidate_end",
            {
                "unit": report,
                "candidate": c.id,
                "status": v.status,
                "speedup": v.speedup,
                "why": v.why[:2],
            },
        )
    best_rw = max(
        (c for c in cands if c.kind == "rewrite" and verdicts[c.id].status == "accepted"),
        key=lambda c: verdicts[c.id].speedup or 0,
        default=None,
    )
    if best_rw is not None and ic is not None and verdicts[ic.id].status == "accepted":
        both = Candidate(
            "combined",
            "combined",
            f"{best_rw.title} + indexes",
            best_rw.sql.rstrip() + "\n\n" + ic.sql,
            best_rw.source,
            "rewrite+index",
        )
        cands.append(both)
        log("candidate_start", {"unit": report, "candidate": both.id, "kind": both.kind})
        v = evaluate(m, both, probes, database=database, work=work, scale=cfg.scale, runs=cfg.runs)
        verdicts[both.id] = v
        log(
            "candidate_end",
            {
                "unit": report,
                "candidate": both.id,
                "status": v.status,
                "speedup": v.speedup,
                "why": v.why[:2],
            },
        )
    res["candidates"] = [asdict(c) for c in cands]
    res["verdicts"] = [verdicts[c.id].as_dict() for c in cands]
    accepted = [c for c in cands if verdicts[c.id].status == "accepted"]
    res["status"] = "accepted candidates" if accepted else "no candidate accepted"
    res["scripts"] = []
    for i, c in enumerate(accepted, 1):
        p = out_dir / f"{i:02d}-{c.id}.sql"
        v = verdicts[c.id]
        p.write_text(
            f"-- lma optimization candidate `{c.id}` for report {report} ({c.ladder_step}).\n"
            f"-- REVIEWED MIGRATION SCRIPT: benchmarked on a sandbox copy only (synthetic data, "
            f"{cfg.scale.orders} orders, NOW() frozen at {FROZEN_NOW}). Results identical for "
            f"{len(probes)} probes; {v.speedup}x faster in the sandbox.\n"
            "-- Never applied to a client database by the agent: a person applies it.\n\n" + c.sql
        )
        res["scripts"].append(str(p))
    if cfg.ladder:
        from lma.optimize.ladder import run_ladder
        from lma.optimize.policy import load_policy

        res["ladder"] = run_ladder(
            m,
            report,
            names=names,
            objects=objects,
            probes=probes,
            earlier=[(c, verdicts[c.id]) for c in cands],
            index_sql=ic.sql if ic is not None and verdicts[ic.id].status == "accepted" else "",
            policy=load_policy(
                cfg.policy_path, report, project=m.project, signers=m.freshness_signers
            ),
            database=database,
            work=work,
            out_dir=out_dir,
            scale=cfg.scale,
            runs=cfg.runs,
            hit_runs=cfg.hit_runs,
            log=log,
        )
        res["scripts"] += res["ladder"]["scripts"]
    else:
        res["remaining_ladder"] = [
            {
                "step": s["step"],
                "title": s.get("title"),
                "why_not_executed": "not run (`lma optimize --ladder` runs steps c-f on "
                "the sandbox); delivery needs the client's freshness sign-off",
            }
            for s in analysis.get("suggestions", [])
            if s.get("step") not in ("rewrite", "index")
        ]
    _write(out_dir, res)
    return res


def _write(out: Path, r: dict[str, Any]) -> None:
    (out / "optimization.json").write_text(json.dumps(r, indent=1, default=str))
    (out / "README.md").write_text(render_optimization(r))


def render_optimization(r: dict[str, Any]) -> str:
    out = [f"# Optimization: report {r['report']} ({r['project']})", ""]
    g = r.get("gate", {})
    out.append(f"Parity gate: {'passed' if g.get('ok') else 'BLOCKED'}: {g.get('detail')}.")
    if not g.get("ok"):
        return "\n".join(out) + "\n"
    sc = r["scale"]
    out += [
        "",
        f"Sandbox: MariaDB 11.4 in Docker, offline; synthetic data ({sc['orders']} orders, "
        f"{sc['users']} users, {sc['months']} months); NOW() frozen at {r['frozen_now']}. "
        f"Probes: {', '.join(p['id'] for p in r['probes'])}. Agent cost ${r['cost_usd']:.2f}.",
        "",
        "| candidate | source | ladder step | result | speed-up | legacy ms | candidate ms | why |",
        "|---|---|---|---|---:|---:|---:|---|",
    ]
    for c, v in zip(r["candidates"], r["verdicts"], strict=True):
        t = v["timings"].get("total", {})
        out.append(
            f"| {c['title']} | {c['source']} | {c['ladder_step']} | **{v['status']}** | "
            f"{v['speedup'] or '-'}x | {t.get('legacy_median_ms', '-')} | "
            f"{t.get('candidate_median_ms', '-')} | {'; '.join(v['why'])[:200]} |"
        )
    if r.get("scripts"):
        out += ["", "Reviewed scripts (a person applies them; never the agent):", ""]
        out += [f"- `{s}`" for s in r["scripts"]]
    if r.get("remaining_ladder"):
        out += ["", "Not executed (recommendations only):", ""]
        out += [f"- {s['step']}: {s['title']}" for s in r["remaining_ladder"]]
    if r.get("ladder"):
        from lma.optimize.ladder import render_ladder

        out += ["", *render_ladder(r["ladder"])]
    if r.get("notes"):
        out += ["", *[f"- note: {n}" for n in r["notes"]]]
    return "\n".join(out) + "\n"
