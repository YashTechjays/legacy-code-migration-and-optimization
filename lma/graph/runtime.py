"""Runtime calls (from traces) checked against the graph's CALLS and UNRESOLVED edges.

Only observed facts are used:
- a static CALLS edge seen at runtime is marked `runtime-confirmed`, with the run id,
  trace file, trace line and the cases that triggered it;
- an UNRESOLVED (dynamic) call site seen at runtime is settled: each observed target gets
  a CALLS edge with confidence `runtime-confirmed` and the case(s); the UNRESOLVED edge
  stays and records its observed targets;
- an edge that was not observed is never removed: it is reported "not observed in N cases";
- a call the graph does not explain (no edge, or a callee the graph does not have) is
  reported as a missing edge, never written as static.

Caller = the innermost graph Function whose lines contain the call site (else the file's
`#main`). Callee = graph Function with the same name in the repo; several candidates are
narrowed by the file the callee's code ran in. Language-specific parsing stays in the
adapters (lma/adapters/php/xdebug.py); this module sees only observed calls.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from lma.adapters.php.xdebug import ObservedCall
from lma.graph.store import GraphStore, edge_row, node_row
from lma.ir import Confidence, EdgeKind, IRGraph

RT = Confidence.RUNTIME.value


@dataclass
class Fn:
    id: str
    name: str
    path: str
    line_start: int
    line_end: int
    is_main: bool


@dataclass
class GraphView:
    """The parts of one repo's graph that runtime calls are checked against."""

    repo: str
    fns: dict[str, Fn] = field(default_factory=dict)
    by_name: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    by_path: dict[str, list[Fn]] = field(default_factory=lambda: defaultdict(list))
    calls: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)
    unresolved: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_rows(
        cls, repo: str, nodes: list[dict[str, Any]], edges: list[dict[str, Any]]
    ) -> GraphView:
        """Rows as GraphStore.export_project returns them (node / edge properties)."""
        v = cls(repo)
        for n in nodes:
            if n.get("kind") != "Function" or n.get("repo") != repo or not n.get("path"):
                continue
            if n.get("resolved") is False:
                continue  # placeholder target of an UNRESOLVED edge
            fn = Fn(
                str(n["id"]),
                str(n["name"]),
                str(n["path"]),
                int(n.get("line_start") or 0),
                int(n.get("line_end") or 0),
                bool(n.get("is_file_main")),
            )
            v.fns[fn.id] = fn
            v.by_path[fn.path].append(fn)
            if not fn.is_main:
                v.by_name[fn.name.lower()].append(fn.id)
                short = fn.name.rsplit("\\", 1)[-1].lower()
                if short != fn.name.lower():
                    v.by_name[short].append(fn.id)
        for e in edges:
            if e["src"] not in v.fns:
                continue
            if e["type"] == "CALLS":
                v.calls[(e["src"], e["dst"])] = e
            elif e["type"] == "UNRESOLVED" and e.get("target_kind") == "Function":
                v.unresolved.append(e)
        return v

    @classmethod
    def from_ir(cls, repo: str, g: IRGraph, project: str = "") -> GraphView:
        nodes = [node_row(project, n) for n in g.nodes.values()]
        edges = []
        for e in g.edges.values():
            r = edge_row(project, e)
            edges.append({**r["props"], "type": e.kind.value, "src": e.src, "dst": e.dst})
        return cls.from_rows(repo, nodes, edges)

    def caller_at(self, path: str, line: int) -> Fn | None:
        inner = [
            f
            for f in self.by_path.get(path, [])
            if not f.is_main and f.line_start <= line <= f.line_end
        ]
        if inner:
            return min(inner, key=lambda f: f.line_end - f.line_start)
        return next((f for f in self.by_path.get(path, []) if f.is_main), None)

    def callee(self, c: ObservedCall) -> tuple[Fn | None, str]:
        """(function, "") or (None, why not)."""
        name = c.normal_name.lower()
        ids = self.by_name.get(name) or self.by_name.get(name.rsplit("\\", 1)[-1], [])
        if not ids:
            return None, "callee not in the graph"
        if len(ids) > 1 and c.def_file:
            ids = [i for i in ids if self.fns[i].path == c.def_file] or ids
        if len(set(ids)) > 1:
            return None, f"{len(set(ids))} graph functions named {c.name}"
        return self.fns[ids[0]], ""


@dataclass
class Observed:
    """One distinct call (caller, callee, call site) with where and when it was seen."""

    caller: str
    callee: str | None
    callee_name: str
    path: str
    line: int
    cases: list[str] = field(default_factory=list)
    trace: str = ""
    trace_line: int = 0


def observe(
    view: GraphView, traces: dict[str, list[ObservedCall]]
) -> tuple[list[Observed], list[dict[str, Any]]]:
    """Distinct user-function calls made from the repo's code, per case. Returns (calls,
    unmapped): frames whose caller or callee could not be placed in the graph."""
    seen: dict[tuple[str, str, str, int], Observed] = {}
    unmapped: list[dict[str, Any]] = []
    for case, calls in sorted(traces.items()):
        for c in calls:
            if not c.user or c.is_include or c.name == "{main}" or not c.in_repo:
                continue
            caller = view.caller_at(c.call_file, c.call_line)
            if caller is None:
                unmapped.append(
                    {
                        "case": case,
                        "name": c.name,
                        "site": f"{c.call_file}:{c.call_line}",
                        "why": "call site not in the graph",
                        "trace": f"{c.trace}:{c.trace_line}",
                    }
                )
                continue
            fn, why = (None, "closure") if c.name.startswith("{closure") else view.callee(c)
            key = (caller.id, fn.id if fn else f"?{c.normal_name}", c.call_file, c.call_line)
            o = seen.get(key)
            if o is None:
                o = seen[key] = Observed(
                    caller.id,
                    fn.id if fn else None,
                    c.name,
                    c.call_file,
                    c.call_line,
                    trace=c.trace,
                    trace_line=c.trace_line,
                )
                if fn is None:
                    unmapped.append(
                        {
                            "case": case,
                            "name": c.name,
                            "site": f"{c.call_file}:{c.call_line}",
                            "why": why,
                            "trace": f"{c.trace}:{c.trace_line}",
                        }
                    )
            if case not in o.cases:
                o.cases.append(case)
    return list(seen.values()), unmapped


def _site(e: dict[str, Any]) -> str:
    return f"{e.get('ev_path')}:{e.get('ev_line_start')}"


def compare(
    view: GraphView,
    traces: dict[str, list[ObservedCall]],
    *,
    run_id: str,
    scope_files: list[str] | None = None,
) -> dict[str, Any]:
    """What the traces confirm, settle and miss. Pure: writes nothing."""
    obs, unmapped = observe(view, traces)
    n_cases = len(traces)
    files = set(scope_files or []) | {o.path for o in obs}  # declared files + files that ran
    in_scope = {k: e for k, e in view.calls.items() if view.fns[k[0]].path in files}
    confirmed: dict[tuple[str, str], Observed] = {}
    settled: dict[int, list[Observed]] = defaultdict(list)
    missing: list[Observed] = []
    for o in obs:
        if o.callee is not None and (o.caller, o.callee) in view.calls:
            prev = confirmed.get((o.caller, o.callee))
            if prev is None:
                confirmed[(o.caller, o.callee)] = o
            else:
                prev.cases = sorted(set(prev.cases) | set(o.cases))
            continue
        site = next(
            (
                i
                for i, u in enumerate(view.unresolved)
                if u["src"] == o.caller
                and u.get("ev_path") == o.path
                and int(u.get("ev_line_start") or 0) <= o.line <= int(u.get("ev_line_end") or 0)
            ),
            None,
        )
        if site is not None and o.callee is not None:
            settled[site].append(o)
        else:
            missing.append(o)
    dyn_scope = [i for i, u in enumerate(view.unresolved) if view.fns[u["src"]].path in files]

    def ev(o: Observed) -> dict[str, Any]:
        return {
            "cases": sorted(o.cases),
            "trace": o.trace,
            "trace_line": o.trace_line,
            "site": f"{o.path}:{o.line}",
        }

    return {
        "run_id": run_id,
        "repo": view.repo,
        "cases": n_cases,
        "scope_files": sorted(files),
        "static_edges": len(in_scope),
        "confirmed": len([k for k in confirmed if k in in_scope]),
        "confirmed_share": round(len([k for k in confirmed if k in in_scope]) / len(in_scope), 3)
        if in_scope
        else None,
        "confirmed_edges": [
            {"src": k[0], "dst": k[1], "prior_confidence": view.calls[k].get("confidence"), **ev(o)}
            for k, o in sorted(confirmed.items())
        ],
        "not_observed": [
            {
                "src": k[0],
                "dst": k[1],
                "site": _site(e),
                "note": f"not observed in {n_cases} case(s)",
            }
            for k, e in sorted(in_scope.items())
            if k not in confirmed
        ],
        "dynamic_sites": len(dyn_scope),
        "settled": [
            {
                "unresolved": {
                    "src": view.unresolved[i]["src"],
                    "dst": view.unresolved[i]["dst"],
                    "site": _site(view.unresolved[i]),
                    "raw": view.unresolved[i].get("raw"),
                },
                "targets": [{"dst": o.callee, **ev(o)} for o in obs_list],
            }
            for i, obs_list in sorted(settled.items())
        ],
        "unsettled": [
            {
                "src": view.unresolved[i]["src"],
                "site": _site(view.unresolved[i]),
                "raw": view.unresolved[i].get("raw"),
                "note": f"not observed in {n_cases} case(s)",
            }
            for i in dyn_scope
            if i not in settled
        ],
        "missing": [
            {
                "src": o.caller,
                "callee": o.callee,
                "callee_name": o.callee_name,
                "reason": "no edge in the graph" if o.callee else "callee not in the graph",
                **ev(o),
            }
            for o in missing
        ],
        "unmapped": unmapped[:200],
    }


async def write_runtime(store: GraphStore, project: str, report: dict[str, Any]) -> dict[str, int]:
    """Write what was observed: confirmed CALLS edges get `runtime-confirmed`; settled dynamic
    sites get CALLS edges to the observed targets (and the UNRESOLVED edge records them).
    Missing and not-observed edges are reported only: nothing is removed or added as static."""
    run = report["run_id"]
    rows = [
        {
            "src": c["src"],
            "dst": c["dst"],
            "props": {
                "confidence": RT,
                "rt_prior_confidence": c["prior_confidence"],
                "rt_run": run,
                "rt_trace": c["trace"],
                "rt_trace_line": c["trace_line"],
                "rt_cases": c["cases"],
            },
        }
        for c in report["confirmed_edges"]
    ]
    confirmed = await store.set_edge_props(project, EdgeKind.CALLS, rows)
    new_edges, marks = [], []
    for s in report["settled"]:
        u = s["unresolved"]
        path, _, line = u["site"].rpartition(":")
        for t in s["targets"]:
            new_edges.append(
                {
                    "src": u["src"],
                    "dst": t["dst"],
                    "props": {
                        "project_id": project,
                        "confidence": RT,
                        "settles": u["dst"],
                        "rt_run": run,
                        "rt_trace": t["trace"],
                        "rt_trace_line": t["trace_line"],
                        "rt_cases": t["cases"],
                        "ev_repo": report["repo"],
                        "ev_path": path,
                        "ev_line_start": int(line),
                        "ev_line_end": int(line),
                        "count": 1,
                    },
                }
            )
        marks.append(
            {
                "src": u["src"],
                "dst": u["dst"],
                "props": {
                    "rt_targets": sorted({t["dst"] for t in s["targets"]}),
                    "rt_run": run,
                    "rt_cases": sorted({c for t in s["targets"] for c in t["cases"]}),
                },
            }
        )
    added = await store.merge_edges(project, EdgeKind.CALLS, new_edges)
    marked = await store.set_edge_props(project, EdgeKind.UNRESOLVED, marks)
    return {"confirmed": confirmed, "settled_edges": added, "unresolved_marked": marked}
