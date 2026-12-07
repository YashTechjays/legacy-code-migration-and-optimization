"""Optimization ladder steps (c)-(f) after (a) rewrite and (b) index, cheapest safe first:

    (c) summary table with incremental refresh   DB change, exact, never stale
    (d) result cache (Redis)                     serving, stale up to the signed-off policy
    (e) pre-generated reports in blob storage    serving, as of the policy bucket
    (f) async report job                         UX change, does not reduce DB time

Each step is a candidate with proof on a sandbox (synthetic data, NOW() frozen): results
identical to the legacy SQL (for (d)-(f): at the same pinned as-of instant) and a measured
before/after. Steps (d) and (e) are recommended only when the client signed off the
report's freshness policy. The output is reviewed scripts and generated code; nothing is
applied to a client database."""

from __future__ import annotations

import re
import statistics
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from lma.ingest.manifest import Manifest
from lma.ir.models import EdgeKind, IRGraph, NodeKind
from lma.modeb.spec import table_columns
from lma.optimize.evaluate import Candidate, Verdict, compare
from lma.optimize.policy import FreshnessPolicy
from lma.optimize.sandbox import FROZEN_EPOCH, OptSandbox, Probe, Scale
from lma.optimize.summary import (
    BucketView,
    NotCovered,
    ProcRewrite,
    candidate_sql,
    parse_bucket_view,
    parse_cursor_proc,
    restore_sql,
    write_workload,
)

LADDER = [
    "rewrite",
    "index",
    "rewrite+index",
    "summary_table",
    "cache",
    "pre_generate",
    "async_job",
]
WHAT = {
    "rewrite": "(a) set-based rewrite of the report SQL",
    "index": "(b) indexes from the analysis",
    "rewrite+index": "(a)+(b) together",
    "summary_table": "(c) summary table, incremental refresh by triggers",
    "cache": "(d) Redis result cache, keyed by report + params + tenant/role/user + as-of",
    "pre_generate": "(e) pre-generated, encrypted report blobs",
    "async_job": "(f) async report job (submit, poll / notify)",
}


def schema_cols(m: Manifest) -> dict[str, list[tuple[str, str]]]:
    schema = "\n".join(
        m.resolve(f).read_text(encoding="utf-8") for db in m.databases for f in db.schema_files
    )
    return table_columns(schema)


def report_tables(g: IRGraph) -> dict[str, list[str]]:
    """report name -> base tables it reads, following the graph from the Report node over
    DEPENDS_ON / CALLS / READS / INCLUDES edges (the same chain analyze_report walks)."""
    follow = {EdgeKind.DEPENDS_ON, EdgeKind.CALLS, EdgeKind.READS, EdgeKind.INCLUDES}
    out_edges: dict[str, list[str]] = {}
    for e in g.edges.values():
        if e.kind in follow:
            out_edges.setdefault(e.src, []).append(e.dst)
    res: dict[str, list[str]] = {}
    for n in g.nodes.values():
        if n.kind != NodeKind.REPORT:
            continue
        seen, stack, tables = {n.uid}, [n.uid], set()
        while stack:
            for d in out_edges.get(stack.pop(), []):
                if d in seen:
                    continue
                seen.add(d)
                node = g.nodes.get(d)
                if node is None:
                    continue
                if node.kind == NodeKind.DB_TABLE:
                    tables.add(node.name)
                elif node.kind in (
                    NodeKind.FUNCTION,
                    NodeKind.STORED_PROC,
                    NodeKind.DB_VIEW,
                    NodeKind.FILE,
                ):
                    stack.append(d)
        res[n.name] = sorted(tables)
    return res


def table_writers(g: IRGraph) -> dict[str, list[dict[str, Any]]]:
    """table -> functions that write it (WRITES edges, with evidence): the writers whose
    commits must reach the cache invalidation."""
    out: dict[str, list[dict[str, Any]]] = {}
    for e in g.edges.values():
        if e.kind != EdgeKind.WRITES:
            continue
        t = g.nodes.get(e.dst)
        if t is None:
            continue
        ev = e.evidence
        out.setdefault(t.name, []).append(
            {"function": e.src, "cite": ev.cite() if ev is not None else None}
        )
    return {t: sorted(ws, key=lambda w: w["function"]) for t, ws in sorted(out.items())}


# --------------------------------------------------------------------------- (c)
def summary_candidate(
    objects: dict[str, tuple[str, str]],
    names: list[str],
    cols: dict[str, list[tuple[str, str]]],
    prerequisite: str,
) -> tuple[Candidate | None, BucketView | None, list[str]]:
    """Generate the (c) candidate for the report's chain. Returns (candidate, view, notes)."""
    notes: list[str] = []
    views = [n for n in names if n in _views(names, objects)]
    procs = [n for n in names if n not in views]
    for v in views:
        try:
            bv = parse_bucket_view(v, objects[v][1], cols)
        except NotCovered as e:
            notes.append(str(e))
            continue
        proc: ProcRewrite | None = None
        for p in procs:
            try:
                proc = parse_cursor_proc(p, objects[p][1], bv, cols)
                break
            except NotCovered as e:
                notes.append(f"{e} (the procedure keeps reading the view)")
        sql = candidate_sql(bv, proc, cols, prerequisite)
        title = f"Summary table for {v}" + (f" + {proc.name} over it" if proc else "")
        cand = Candidate("summary", "summary_table", title, sql, "generated", "summary_table")
        return cand, bv, notes
    return None, None, notes or ["no view in the chain"]


def evaluate_summary(
    m: Manifest,
    cand: Candidate,
    bv: BucketView,
    legacy: dict[str, str],
    probes: list[Probe],
    *,
    database: str,
    work: Path,
    scale: Scale,
    runs: int,
) -> tuple[Verdict, dict[str, Any]]:
    """Same bar as (a)/(b) on a fresh sandbox, plus incremental refresh under writes: after
    a write workload the candidate must still equal the legacy SQL on the same data, and
    the cost the triggers add to each write is measured."""
    cols = schema_cols(m)
    v = Verdict(cand.id, "rejected", scale=asdict(scale))
    extra: dict[str, Any] = {}
    with OptSandbox(m, database, work, scale) as sb:
        before = sb.bench(probes, runs)
        err = sb.exec_sql(cand.sql)
        if err:
            v.why = [f"script failed on the sandbox: {err}"]
            return v, extra
        after = sb.bench(probes, runs)
        v.why, v.parity, v.timings, v.speedup = compare(probes, before, after)
        w1 = write_workload(bv, cols, scale.orders, 0)
        with_trg = sb.run_writes(w1, "w-triggers")
        cand_after = sb.bench(probes, 1)
        err = sb.exec_sql(restore_sql(bv, legacy))
        if err:
            v.why.append(f"could not restore the legacy objects: {err}")
            return v, extra
        legacy_after = sb.bench(probes, 1)
        w2 = write_workload(bv, cols, scale.orders, 1)
        no_trg = sb.run_writes(w2, "w-plain")
    why2, parity2, _, _ = compare(
        probes, legacy_after, cand_after, min_speedup=0.0, max_regression=float("inf")
    )
    failed = [w for w in with_trg + no_trg if w.get("error")]
    v.why += [f"after writes: {w}" for w in why2]
    v.why += [f"write {w['id']} failed: {w['error']}" for w in failed]
    ms_t = [w["ms"] for w in with_trg if "ms" in w]
    ms_p = [w["ms"] for w in no_trg if "ms" in w]
    extra = {
        "incremental_refresh": {
            "writes": [{**w, **r} for w, r in zip(w1, with_trg, strict=True)],
            "parity_after_writes": parity2,
            "identical_after_writes": bool(parity2) and all(parity2.values()),
            # the writes must actually move the results, or the check proves nothing
            "results_changed_by_writes": sorted(
                p.id
                for p in probes
                if before["probes"].get(p.id, {}).get("result")
                != legacy_after["probes"].get(p.id, {}).get("result")
            ),
        },
        "write_cost": {
            "with_triggers_median_ms": statistics.median(ms_t) if ms_t else None,
            "without_triggers_median_ms": statistics.median(ms_p) if ms_p else None,
            "with_triggers_total_ms": round(sum(ms_t), 1),
            "without_triggers_total_ms": round(sum(ms_p), 1),
            "note": "same workload shape, different rows; indexes present in both runs",
        },
    }
    v.parity = {**v.parity, **{f"after-writes:{k}": x for k, x in parity2.items()}}
    v.status = "accepted" if not v.why and all(v.parity.values()) else "rejected"
    return v, extra


# --------------------------------------------------------------------------- ladder
def requests_for(report: str, probes: list[Probe], procs: list[str]) -> list[dict[str, Any]]:
    """The report's own requests: one per procedure probe, `name(value)` -> params."""
    out = []
    for p in probes:
        m = re.fullmatch(r"(\w+)\((-?\d+)\)", p.id)
        if m and m.group(1) in procs:
            out.append(
                {"id": p.id, "report": report, "params": {"arg1": int(m.group(2))}, "sql": p.sql}
            )
    return out


def invalidation_writes(
    cols: dict[str, list[tuple[str, str]]], read: list[str]
) -> list[dict[str, Any]]:
    """One INSERT per table: first a table no cached report reads (must invalidate
    nothing), then each table the report reads (must invalidate exactly its readers)."""
    unrelated = [t for t in sorted(cols) if t not in read][:1]
    out = []
    for k, t in enumerate([*unrelated, *sorted(read)]):
        names, vals = [], []
        for c, ty in cols.get(t, []):
            u, low = ty.upper(), c.lower()
            if low == "id":
                continue
            names.append(c)
            if low.endswith("_id"):
                vals.append("1")
            elif u.startswith(("DATETIME", "TIMESTAMP", "DATE")):
                vals.append("NOW()")
            elif u.startswith(("DECIMAL", "NUMERIC", "FLOAT", "DOUBLE")):
                vals.append("10.00")
            elif u.startswith(("INT", "BIGINT", "SMALLINT", "TINYINT")):
                vals.append("1")
            elif "status" in low:
                vals.append("'paid'")
            else:
                vals.append(f"'lma-{k}'")
        what = "unrelated table" if t in unrelated else "table the report reads"
        sql = f"INSERT INTO {t} ({', '.join(names)}) VALUES ({', '.join(vals)})"  # noqa: S608
        out.append({"what": f"insert into {t} ({what})", "table": t, "sql": sql})
    return out


def recommend(
    steps: list[dict[str, Any]], policy: FreshnessPolicy, live_ms: float | None
) -> list[dict[str, Any]]:
    """Walk the ladder cheapest-safe-first. The first accepted step whose per-request
    median meets the policy's target is recommended; accepted steps above it are 'not
    needed'. Serving steps need the policy to allow them AND a sign-off. The async job is
    judged on request time-outs, not on speed."""
    target = policy.target_ms
    met = False
    for s in sorted(steps, key=lambda x: LADDER.index(x["step"])):
        st = s.get("status")
        if st != "accepted":
            s["recommendation"] = "no: rejected" if st == "rejected" else "not run"
            continue
        if s["step"] in ("cache", "pre_generate"):
            ok, why = policy.allows(s["step"])
            if not ok:
                s["recommendation"] = f"not allowed by the freshness policy: {why}"
                continue
            if not policy.approved:
                st = policy.status
                why = f"{st.state}: {st.detail}" if st else "not verified"
                s["recommendation"] = f"awaiting the client's signed sign-off ({why})"
                continue
        if s["step"] == "async_job":
            if live_ms is not None and live_ms >= policy.async_over_ms:
                s["recommendation"] = (
                    f"recommended: live requests take {live_ms:g} ms >= {policy.async_over_ms:g}"
                )
            else:
                s["recommendation"] = (
                    f"not needed: live requests take {live_ms} ms < async_over_ms "
                    f"{policy.async_over_ms:g}"
                )
            continue
        if met:
            s["recommendation"] = "not needed: a cheaper step already meets the target"
            continue
        ms = s.get("per_request_ms")
        if target is None:
            s["recommendation"] = "accepted; the policy has no target_ms to choose against"
        elif ms is not None and ms <= target:
            s["recommendation"] = f"recommended: cheapest accepted step meeting {target:g} ms"
            met = True
        else:
            s["recommendation"] = f"accepted, but {ms} ms > target {target:g} ms: climb"
    return steps


def per_request_ms(v: dict[str, Any], probe_ids: list[str]) -> float | None:
    """Median candidate time over the report's own requests (procedure probes)."""
    t = v.get("timings", {})
    ms = [t[p]["candidate_median"] for p in probe_ids if p in t]
    return round(statistics.median(ms), 2) if ms else None


def legacy_ms(v: dict[str, Any], probe_ids: list[str]) -> float | None:
    t = v.get("timings", {})
    ms = [t[p]["legacy_median"] for p in probe_ids if p in t]
    return round(statistics.median(ms), 2) if ms else None


def _step(step: str, cand: Candidate | None, v: dict[str, Any], ids: list[str]) -> dict[str, Any]:
    parity = v.get("parity") or {}
    return {
        "step": step,
        "what": WHAT.get(step, step),
        "candidate": cand.id if cand else v.get("candidate"),
        "source": cand.source if cand else "generated",
        "status": v.get("status"),
        "speedup": v.get("speedup"),
        "timings_total": (v.get("timings") or {}).get("total"),
        "per_request_ms": per_request_ms(v, ids),
        "legacy_per_request_ms": legacy_ms(v, ids),
        "parity": bool(parity) and all(parity.values()),
        "why": v.get("why", []),
    }


def run_ladder(
    m: Manifest,
    report: str,
    *,
    names: list[str],
    objects: dict[str, tuple[str, str]],
    probes: list[Probe],
    earlier: list[tuple[Candidate, Verdict]],
    index_sql: str,
    policy: FreshnessPolicy,
    database: str,
    work: Path,
    out_dir: Path,
    scale: Scale,
    runs: int,
    hit_runs: int,
    log: Callable[[str, dict[str, Any]], None],
) -> dict[str, Any]:
    """Steps (c)-(f) after (a)/(b): evaluate, check, recommend. Returns the `ladder` part of
    the optimization report and writes the reviewed scripts / generated code."""
    from lma.graph.build import build_project
    from lma.optimize.invalidation import invalidation_matrix
    from lma.optimize.runtime.report_cache import outbox_ddl
    from lma.optimize.serving import RUNTIME, evaluate_serving, serving_verdicts
    from lma.optimize.timedep import clock_uses, summarize

    cols = schema_cols(m)
    procs = [n for n in names if n not in _views(names, objects)]
    req_ids = [p.id for p in probes if p.id.split("(")[0] in procs]
    uses = [u for n in names for u in clock_uses(n, objects[n][0], objects[n][1])]
    steps = [_step(c.ladder_step, c, v.as_dict(), req_ids) for c, v in earlier]
    res: dict[str, Any] = {"policy": policy.as_dict(), "scripts": [], "generated": []}

    # (c) summary table
    log("ladder_step", {"unit": report, "step": "summary_table"})
    cand, bv, notes = summary_candidate(objects, names, cols, index_sql)
    res["summary_notes"] = notes
    if cand is not None and bv is not None:
        legacy = {n: objects[n][1] for n in names}
        v, extra = evaluate_summary(
            m, cand, bv, legacy, probes, database=database, work=work, scale=scale, runs=runs
        )
        steps.append(_step("summary_table", cand, v.as_dict(), req_ids) | extra)
        ok = v.status == "accepted"
        n_w = len(extra.get("incremental_refresh", {}).get("writes", []))
        p = out_dir / "04-summary-table.sql"
        p.write_text(
            f"-- lma ladder step (c) for report {report}: summary table + refresh triggers.\n"
            f"-- {'ACCEPTED' if ok else 'REJECTED'} on the sandbox ({scale.orders} synthetic "
            f"orders, NOW() frozen): results {'identical' if ok else 'NOT accepted'}, also after "
            f"{n_w} writes; {v.speedup}x.\n"
            "-- REVIEWED MIGRATION SCRIPT: a person applies it, never the agent. It adds\n"
            "-- triggers: measure the write cost on staging before production.\n\n" + cand.sql
        )
        res["scripts"].append(str(p))
    else:
        steps.append(
            {
                "step": "summary_table",
                "what": WHAT["summary_table"],
                "status": "not run",
                "why": notes,
            }
        )

    # (d)-(f) serving layer
    log("ladder_step", {"unit": report, "step": "cache, pre_generate, async_job"})
    g, _ = build_project(m)
    reads = report_tables(g)
    res["invalidation_matrix"] = invalidation_matrix(reads, cols)
    writes = invalidation_writes(cols, reads.get(report, []))
    control = control_reports(writes, reads)
    requests = requests_for(report, probes, procs)
    as_of = policy.as_of(FROZEN_EPOCH)
    ttl = policy.staleness_s or 300
    raw = evaluate_serving(
        m,
        requests,
        reads | control,
        writes,
        as_of=as_of,
        ttl_s=ttl,
        vary_by=policy.vary_by,
        database=database,
        work=work,
        scale=scale,
        runs=runs,
        hit_runs=hit_runs,
    )
    ids = [r["id"] for r in requests]
    for sv in serving_verdicts(raw):
        step = _step(sv["step"], None, sv, ids) | {
            "measure": sv["measure"],
            "checks": sv["checks"],
            "timings": sv["timings"],
        }
        per = [t for k, t in sv["timings"].items() if k != "total"]
        if sv["step"] == "cache":
            step["invalidation"] = raw.get("invalidation", [])
            step["ttl_s"] = ttl
            step["miss_per_request_ms"] = round(statistics.median(t["miss_median"] for t in per), 2)
        if sv["step"] == "async_job":
            step["speedup"] = None  # DB time does not drop; the request no longer waits
            step["result_per_request_ms"] = round(
                statistics.median(t["result_median"] for t in per), 2
            )
        steps.append(step)
    res["serving"] = {
        "as_of": as_of,
        "ttl_s": ttl,
        "reads": reads,
        "control_reports": control,
        "writers": table_writers(g),
        "cache_stats": raw.get("cache_stats"),
        "ttl_note": None
        if policy.staleness_s
        else "policy is real-time: measured with a 300 s stand-in TTL; serving stale "
        "results is not allowed",
    }
    res["time_dependence"] = summarize(uses, raw.get("drift"))
    serving_dir = out_dir / "serving"
    serving_dir.mkdir(exist_ok=True)
    (serving_dir / "report_cache.py").write_text(RUNTIME.read_text(encoding="utf-8"))
    outbox = serving_dir / "05-cache-outbox.sql"
    outbox.write_text(
        f"-- lma ladder step (d) for report {report}: change log + triggers that feed the\n"
        "-- cache invalidation (every writer, legacy apps included). REVIEWED MIGRATION SCRIPT.\n\n"
        + ";\n".join(outbox_ddl(reads.get(report, [])))
        + ";\n"
    )
    res["generated"] += [str(serving_dir / "report_cache.py"), str(outbox)]
    live = next((s.get("legacy_per_request_ms") for s in steps if s["step"] == "cache"), None)
    res["steps"] = recommend(sorted(steps, key=lambda s: LADDER.index(s["step"])), policy, live)
    return res


def control_reports(
    writes: list[dict[str, Any]], reads: dict[str, list[str]]
) -> dict[str, list[str]]:
    """A synthetic cached entry that reads only the unrelated table of the live writes.
    With it the live run shows one cached report dropped and another kept on the same write,
    even when all the graph's reports read the same tables (as in the demo)."""
    return {
        f"lma_control_{w['table']}": [w["table"]]
        for w in writes
        if w["what"].endswith("(unrelated table)") and f"lma_control_{w['table']}" not in reads
    }


def render_matrix(mx: dict[str, Any] | None, serving: dict[str, Any]) -> list[str]:
    out: list[str] = []
    ctl = serving.get("control_reports") or {}
    if ctl:
        out += [
            "",
            "Control entries in the live run (synthetic, not graph reports): "
            + ", ".join(f"{r} reads only {', '.join(ts)}" for r, ts in ctl.items())
            + ".",
        ]
    if not mx:
        return out
    out += [
        "",
        "### Invalidation from the graph, every report (generated cache code, in memory)",
        "",
        "All writes invalidate exactly the reports that read the table: "
        f"**{'yes' if mx['ok'] else 'NO'}**.",
        "",
        "| write to | expected (graph READS) | entries dropped for | entries kept for | ok |",
        "|---|---|---|---|---|",
    ]
    for r in mx["rows"]:
        out.append(
            f"| {r['table']} ({r['kind']}) | {', '.join(r['expected_reports']) or 'none'} | "
            f"{', '.join(r['entries_dropped_for']) or 'none'} | "
            f"{', '.join(r['entries_kept_for']) or 'none'} | {'yes' if r['ok'] else '**NO**'} |"
        )
    return out


def _views(names: list[str], objects: dict[str, tuple[str, str]]) -> set[str]:
    return {
        n for n in names if re.search(rf"\bVIEW\s+`?{re.escape(n)}`?\s+AS\b", objects[n][1], re.I)
    }


def _ms(x: Any) -> str:
    return "-" if x is None else f"{x:,.2f}" if x < 100 else f"{x:,.0f}"


def render_ladder(lad: dict[str, Any]) -> list[str]:
    """Markdown for the ladder part of the optimization report."""
    pol = lad["policy"]
    st = pol.get("status") or {}
    out = [
        "## Optimization ladder, cheapest safe step first",
        "",
        f"Freshness policy: {pol['freshness']} (staleness {pol['staleness_s']} s, vary by "
        f"{', '.join(pol['vary_by'])}, target {pol['target_ms']} ms, async above "
        f"{pol['async_over_ms']:g} ms), source `{pol['source']}`.",
        "",
        "Client sign-off: "
        + (
            f"**verified** (Ed25519): {st.get('detail')}, registered key {st.get('key_id')}; "
            f"policy sha256 {str(st.get('policy_sha256'))[:16]}."
            if pol["approved"]
            else f"**not approved** ({st.get('state', 'not verified')}: {st.get('detail', '')})"
            ": serving steps are measured, not recommended."
        ),
    ]
    if pol.get("approved_by") or pol.get("approved_on"):
        out.append(
            f"Free-text approved_by / approved_on ({pol.get('approved_by')!r}, "
            f"{pol.get('approved_on')!r}): informational only, they approve nothing."
        )
    out += [
        "",
        "Per request = median over the report's own requests (the procedure probes); "
        "legacy = the legacy SQL on the same sandbox.",
        "",
        "| step | result | identical results | legacy ms / request | after ms / request "
        "| speed-up | recommendation |",
        "|---|---|---|---:|---:|---:|---|",
    ]
    for s in lad["steps"]:
        after = _ms(s.get("per_request_ms"))
        if s["step"] == "cache":
            after = f"{after} hit / {_ms(s.get('miss_per_request_ms'))} miss"
        if s["step"] == "async_job":
            after = f"{after} to answer / {_ms(s.get('result_per_request_ms'))} to result"
        sp = s.get("speedup")
        out.append(
            f"| {s.get('what', s['step'])} | **{s.get('status')}** | "
            f"{'yes' if s.get('parity') else 'no'} | {_ms(s.get('legacy_per_request_ms'))} | "
            f"{after} | {f'{sp}x' if sp else '-'} | {s.get('recommendation', '')} |"
        )
    summ = next((s for s in lad["steps"] if s["step"] == "summary_table"), None)
    if summ and summ.get("incremental_refresh"):
        ir, wc = summ["incremental_refresh"], summ["write_cost"]
        changed = ", ".join(ir["results_changed_by_writes"]) or "none"
        out += [
            "",
            "### (c) Summary table: incremental refresh",
            "",
            f"- {len(ir['writes'])} writes (insert now, backdated, both sides of the window "
            "cutoff, move between months, update, delete, orphan then parent, unrelated "
            f"table); results changed by them: {changed}.",
            f"- After the writes the candidate equals the legacy SQL on the same data: "
            f"**{'yes' if ir['identical_after_writes'] else 'NO'}**.",
            f"- Write cost (median per statement): {_ms(wc['with_triggers_median_ms'])} ms with "
            f"the refresh triggers vs {_ms(wc['without_triggers_median_ms'])} ms without "
            f"({wc['note']}).",
        ]
    if lad.get("summary_notes"):
        out += ["", *[f"- not covered: {n}" for n in lad["summary_notes"]]]
    for step, title in (
        ("cache", "(d) Cache"),
        ("pre_generate", "(e) Pre-generated blobs"),
        ("async_job", "(f) Async job"),
    ):
        s = next((x for x in lad["steps"] if x["step"] == step), None)
        if not s or not s.get("checks"):
            continue
        out += ["", f"### {title}: checks", ""]
        out += [f"- {'pass' if c['ok'] else '**FAIL**'}: {c['check']}" for c in s["checks"]]
        if step == "cache" and s.get("invalidation"):
            out += [
                "",
                "| write | invalidated reports | expected (graph READS) | entries dropped "
                "/ kept | served = live after write |",
                "|---|---|---|---|---|",
            ]
            for i in s["invalidation"]:
                fresh = "yes" if i["served_after_write_identical_to_live"] else "NO"
                out.append(
                    f"| {i['write']} | {', '.join(i['invalidated_reports']) or 'none'} | "
                    f"{', '.join(i['expected_reports']) or 'none'} | {i['entries_dropped']} / "
                    f"{i['entries_kept']} | {fresh} |"
                )
    out += render_matrix(lad.get("invalidation_matrix"), (lad.get("serving") or {}))
    td = lad.get("time_dependence") or {}
    if td:
        out += ["", "### Time-dependent SQL", "", td["rule"] + "."]
        out += [
            f"- {u['function']}() in {u['object']} ({u['path']}:L{u['line']}): {u['handling']}"
            for u in td["uses"]
        ]
        if td.get("drift_measured"):
            out.append(
                "- Measured drift (same request, clock moved, no data change): "
                + ", ".join(
                    f"{k}: +1 day {'changed' if v['plus_1_day'] else 'same'}, +31 days "
                    f"{'changed' if v['plus_31_days'] else 'same'}"
                    for k, v in td["drift"].items()
                )
                + ". Closed periods immutable: "
                + ("yes" if td["closed_periods_immutable"] else "**no**")
                + "."
            )
    sv = lad.get("serving") or {}
    if sv.get("writers"):
        out += ["", "Writers to hook or cover by the outbox triggers (graph WRITES edges):", ""]
        out += [
            f"- {t}: " + ", ".join(f"{w['function']} {w['cite'] or ''}".strip() for w in ws)
            for t, ws in sv["writers"].items()
        ]
    if sv.get("ttl_note"):
        out += ["", f"Note: {sv['ttl_note']}."]
    files = lad.get("scripts", []) + lad.get("generated", [])
    if files:
        out += ["", "Reviewed scripts and generated code (a person applies them):", ""]
        out += [f"- `{f}`" for f in files]
    return out
