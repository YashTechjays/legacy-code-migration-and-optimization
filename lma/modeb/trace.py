"""Traced recordings (opt-in): Xdebug function traces of the legacy PHP app while Mode B
records it, turned into runtime-confirmed graph facts (CLAUDE.md layer 2, layer 4
"compare with runtime calls").

The recipes lma-php:5.6 / 8.3 carry Xdebug at /opt/lma/xdebug.so, not loaded. A traced run
loads it with trace mode and the computerized format; the recorder's router starts one trace
per case (the driver names the case in a header), so every observed call has its case.
Argument values are not collected (Xdebug 2) or cut to nothing (Xdebug 3).
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from lma.adapters.php.xdebug import ObservedCall, parse_trace_file
from lma.graph.runtime import GraphView, compare
from lma.modeb.compare import compare_all
from lma.modeb.harness import Harness, PhpRuntime
from lma.modeb.spec import EndpointSpec

if TYPE_CHECKING:
    from lma.graph.store import GraphStore
    from lma.ingest.manifest import Manifest
    from lma.modeb.run import ModeBConfig

Log = Callable[[str, dict[str, Any]], None]
XDEBUG_SO = "/opt/lma/xdebug.so"


def xdebug_args(major: int) -> list[str]:
    """`-d` settings for a traced run: computerized traces, started by the router only."""
    base = [
        "-d",
        f"zend_extension={XDEBUG_SO}",
        "-d",
        "xdebug.trace_format=1",
        "-d",
        "xdebug.max_nesting_level=100000",
    ]
    if major >= 3:
        extra = [
            "xdebug.mode=trace",
            "xdebug.start_with_request=no",
            "xdebug.log_level=0",
            "xdebug.var_display_max_data=0",
            "xdebug.var_display_max_children=0",
            "xdebug.var_display_max_depth=0",
        ]
    else:  # Xdebug 2: nothing but traces; var_dump and error output stay PHP's own
        extra = [
            "xdebug.auto_trace=0",
            "xdebug.default_enable=0",
            "xdebug.overload_var_dump=0",
            "xdebug.collect_params=0",
            "xdebug.collect_return=0",
            "xdebug.remote_enable=0",
            "xdebug.profiler_enable=0",
            "xdebug.coverage_enable=0",
        ]
    return base + [x for e in extra for x in ("-d", e)]


def xdebug_major(image: str) -> int | None:
    """Xdebug's major version in the image (loaded on purpose for this probe), or None."""
    out = subprocess.run(  # noqa: S603
        [  # noqa: S607
            "docker",
            "run",
            "--rm",
            "--pull",
            "never",
            "--network",
            "none",
            image,
            "php",
            "-d",
            f"zend_extension={XDEBUG_SO}",
            "-r",
            "echo phpversion('xdebug');",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    v = out.stdout.strip()
    return int(v.split(".")[0]) if out.returncode == 0 and v[:1].isdigit() else None


def traced_runtime(rt: PhpRuntime) -> PhpRuntime:
    major = xdebug_major(rt.image)
    if major is None:
        raise ValueError(
            f"{rt.image} has no Xdebug at {XDEBUG_SO}: rebuild it (`lma env <target> --build`)"
        )
    return replace(rt, php_args=xdebug_args(major))


def sql_inserts(sql: str) -> list[str]:
    """The INSERT statements of a SQL file (quote-aware split on `;`): an installer's own
    sample rows, used as the base data the way F1 records pages (lma/frontend/run.py)."""
    out, buf, quote, i = [], [], "", 0
    while i < len(sql):
        ch = sql[i]
        buf.append(ch)
        if quote:
            if ch == "\\" and i + 1 < len(sql):
                buf.append(sql[i + 1])
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "'\"":
            quote = ch
        elif ch == ";":
            stmt = "".join(buf[:-1]).strip()
            stmt = re.sub(r"^(\s*(--|#)[^\n]*\n)+", "", stmt + "\n").strip()
            if re.match(r"INSERT\s+INTO", stmt, re.I):
                out.append(stmt)
            buf = []
        i += 1
    return out


def case_file(case_id: str) -> str:
    """Same name the recorder's router gives the trace (stack.ROUTER_PHP)."""
    return f"case-{re.sub(r'[^A-Za-z0-9_.-]', '_', case_id)}.xt"


def load_traces(rec: dict[str, Any]) -> tuple[dict[str, list[ObservedCall]], list[str]]:
    """Traces of one traced recording, per case id; and the cases without a trace."""
    folder = Path(rec["work"]) / "traces"
    out, missing = {}, []
    for r in rec["results"]:
        f = folder / case_file(r["id"])
        if f.is_file():
            out[r["id"]] = parse_trace_file(f)
        else:
            missing.append(r["id"])
        # login-flow steps (stack.DRIVER_PY) are traced as "<case>.step<i>"; their calls
        # count for the case that made them
        for i in range(len(r.get("steps") or [])):
            sf = folder / case_file(f"{r['id']}.step{i}")
            if sf.is_file():
                out.setdefault(r["id"], []).extend(parse_trace_file(sf))
    return out, missing


def analyse(
    view: GraphView, spec: EndpointSpec, rec: dict[str, Any], run_id: str
) -> dict[str, Any]:
    traces, missing = load_traces(rec)
    rep = compare(view, traces, run_id=run_id, scope_files=spec.files)
    rep["endpoint"] = spec.route
    rep["cases_without_trace"] = missing
    rep["trace_files"] = {c: case_file(c) for c in sorted(traces)}
    rep["frames"] = sum(len(v) for v in traces.values())
    return rep


def _same(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Two recordings of the same cases: identical responses, database changes, side effects?"""
    cmp = compare_all(a["results"], b["results"])
    bad = [c for c in cmp["cases"] if not c["ok"]]
    return {
        "cases": cmp["total"],
        "identical": cmp["passed"],
        "differ": [c["id"] for c in bad],
        "problems": {c["id"]: [p[:200] for p in c["problems"][:3]] for c in bad},
    }


async def record_traced(
    m: Manifest,
    repo: str,
    cfg: ModeBConfig,
    *,
    log: Log,
    run_tag: str = "",
    store: GraphStore | None = None,
    check_untraced: bool = True,
    database: str | None = None,
) -> dict[str, Any]:
    """Record the repo's endpoints with tracing on; compare the traces with the graph and
    (with a store) write the observed facts to the graph of project `m.project`.
    `database`: the database name the legacy config uses when the endpoint's own files do
    not name it (e.g. osCommerce's includes/configure.php).
    With `check_untraced`, each endpoint is also recorded without Xdebug first and the two
    recordings must give identical responses and database changes."""
    from lma.graph.build import build_project
    from lma.graph.runtime import write_runtime
    from lma.modeb.sources.php import PhpSource
    from lma.modeb.stack import Stack

    spec_r = next((r for r in m.repos if r.name == repo), None)
    if spec_r is None or spec_r.language != "php":
        raise ValueError(f"no PHP repo {repo!r} in the manifest")
    root = m.repo_root(spec_r)
    g, _ = build_project(m)
    prep = PhpSource().prepare(m, spec_r, root, g, cfg, log)
    if not isinstance(prep.runtime, PhpRuntime):
        raise ValueError(f"{repo}: no PHP runtime to record with")
    plain = prep.runtime
    traced = traced_runtime(plain)
    view = GraphView.from_ir(repo, g, m.project)
    stack = Stack()
    if run_tag:
        stack.run_id = f"{run_tag}{stack.run_id}"
    base = (m.workspace_root / m.project / "modeb").resolve()
    harness = Harness(m, base / f"trace-{stack.run_id}", stack)
    rows = [
        r
        for db in m.databases
        for f in db.schema_files
        for r in sql_inserts(m.resolve(f).read_text(encoding="utf-8"))
    ]
    data = "synthetic seed (Mode B)"
    if rows:  # the schema files' own rows (installer sample data), as F1 records pages
        harness.base_rows = rows
        data = f"the schema files' own rows ({len(rows)} INSERT statements, installer sample data)"
    endpoints: list[dict[str, Any]] = []
    try:
        runnable = [s for s in prep.specs if not s.unsupported]
        for s in runnable if database else []:
            s.database = database or s.database  # the name the legacy config connects to
        if runnable:
            harness.start(runnable[0].database)
        for s in runnable:
            log("trace_start", {"unit": s.name, "cases": len(s.cases)})
            same: dict[str, Any] | None = None
            if check_untraced:
                rec0 = harness.record_runtime(s, plain)
            rec = harness.record_runtime(s, traced)
            if check_untraced:
                same = _same(rec0, rec)
                if same["differ"]:  # baseline: is the page itself non-deterministic?
                    same["untraced_twice"] = _same(rec0, harness.record_runtime(s, plain))
            rep = analyse(view, s, rec, stack.run_id)
            rep["tracing_changed_behaviour"] = same
            rep["php_errors"] = rec.get("php_errors", "")[-1500:]
            endpoints.append(rep)
            log(
                "traced",
                {
                    "unit": s.name,
                    "confirmed": rep["confirmed"],
                    "static": rep["static_edges"],
                    "settled": len(rep["settled"]),
                    "missing": len(rep["missing"]),
                },
            )
        gated = [{"endpoint": s.route, "why": s.unsupported} for s in prep.specs if s.unsupported]
    finally:
        stack.close()
    written = None
    if store is not None:
        written = [await write_runtime(store, m.project, r) for r in endpoints]
    return {
        "kind": "traced-recording",
        "project": m.project,
        "repo": repo,
        "run_id": stack.run_id,
        "image": traced.image,
        "data": data,
        "xdebug_args": traced.php_args,
        "endpoints": endpoints,
        "gated": gated,
        "graph_written": written,
    }


def summary(r: dict[str, Any]) -> dict[str, Any]:
    eps = r["endpoints"]
    static = sum(e["static_edges"] for e in eps)
    conf = sum(e["confirmed"] for e in eps)
    return {
        "endpoints": len(eps),
        "cases": sum(e["cases"] for e in eps),
        "static_edges": static,
        "confirmed": conf,
        "confirmed_share": round(conf / static, 3) if static else None,
        "confirmed_from_dynamic": sum(
            c["prior_confidence"] != "static" for e in eps for c in e["confirmed_edges"]
        ),
        "dynamic_sites": sum(e["dynamic_sites"] for e in eps),
        "settled_sites": sum(len(e["settled"]) for e in eps),
        "settled_targets": sum(len(s["targets"]) for e in eps for s in e["settled"]),
        "not_observed": sum(len(e["not_observed"]) for e in eps),
        "missing": sum(len(e["missing"]) for e in eps),
    }


def render(r: dict[str, Any]) -> str:
    s = summary(r)
    out = [
        f"# Traced recording: {r['project']} / {r['repo']} (run {r['run_id']})",
        "",
        f"Legacy runtime {r['image']} with Xdebug function traces (computerized format), "
        f"one trace per case. Data: {r.get('data')}. Facts below are observed only; nothing "
        "is removed.",
        "",
        f"- static CALLS edges in scope: {s['static_edges']}, runtime-confirmed: "
        f"{s['confirmed']} ({s['confirmed_share']}); of these {s['confirmed_from_dynamic']} were "
        "low-confidence candidates (resolved by method name)",
        f"- dynamic call sites in scope: {s['dynamic_sites']}, settled: {s['settled_sites']} "
        f"({s['settled_targets']} target edge(s) added as runtime-confirmed)",
        f"- static edges not observed: {s['not_observed']}; missing edges (call seen, no graph "
        f"edge): {s['missing']}",
        "",
    ]
    for e in r["endpoints"]:
        same = e.get("tracing_changed_behaviour")
        out += [
            f"## {e['endpoint']}",
            "",
            f"{e['cases']} case(s), {e['frames']} trace frames. Static edges confirmed "
            f"{e['confirmed']}/{e['static_edges']}.",
        ]
        if same:
            out.append(
                f"Untraced vs traced recording: {same['identical']}/{same['cases']} cases "
                "identical" + (f", differ: {same['differ']}" if same["differ"] else "") + "."
            )
            base = same.get("untraced_twice")
            if base:
                out.append(
                    f"Baseline, untraced twice: {base['identical']}/{base['cases']} identical"
                    + (
                        " (the page itself differs between visits: "
                        f"{json.dumps(base['problems'])[:300]})"
                        if base["differ"]
                        else ""
                    )
                    + "."
                )
        for st in e["settled"]:
            u = st["unresolved"]
            tg = "; ".join(
                f"{t['dst']} (cases {', '.join(t['cases'])}, {t['trace']}:{t['trace_line']})"
                for t in st["targets"]
            )
            out.append(f"- settled `{u['raw']}` at {u['site']}: {tg}")
        for x in e["unsettled"]:
            out.append(f"- dynamic `{x['raw']}` at {x['site']}: {x['note']}")
        for x in e["missing"]:
            out.append(
                f"- MISSING edge {x['src']} -> {x['callee'] or x['callee_name']} at "
                f"{x['site']} ({x['reason']}; cases {', '.join(x['cases'])})"
            )
        for x in e["not_observed"]:
            out.append(f"- {x['src']} -> {x['dst']} at {x['site']}: {x['note']}")
        out.append("")
    if r.get("gated"):
        out += [
            "Gated (not recorded): "
            + "; ".join(f"{g['endpoint']} ({', '.join(g['why'])})" for g in r["gated"]),
            "",
        ]
    if r.get("graph_written"):
        out.append(f"Graph writes: {json.dumps(r['graph_written'])}")
    return "\n".join(out) + "\n"
