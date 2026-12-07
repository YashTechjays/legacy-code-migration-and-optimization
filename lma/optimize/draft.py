"""`lma policy draft`: a freshness policy draft and a one-page sign-off sheet per project.

Facts come from the graph (which tables each report reads = the events that clear a saved
copy; who writes them, with file:line) and from the ladder results on disk (measured
latency on the sandbox). The draft's values are the safe default (always live) or the
values already in the current policy; the client chooses and signs. The draft never holds
a signature or an approval."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from lma.ingest.manifest import Manifest
from lma.ir.models import IRGraph, NodeKind
from lma.optimize.invalidation import invalidation_matrix
from lma.optimize.ladder import report_tables, table_writers
from lma.optimize.policy import SCOPE_DIMS, parse_entry, read_entries

# The menu on the sign-off sheet: (label, freshness, max_staleness_s)
OPTIONS = [
    ("A. Always live", "real_time", 0),
    ("B. Up to 5 minutes", "max_staleness", 300),
    ("C. Up to 1 hour", "max_staleness", 3600),
    ("D. Once a day (00:00 UTC)", "daily", 0),
]
STEP_NAMES = {
    "rewrite": "faster query",
    "index": "database indexes",
    "rewrite+index": "faster query + indexes",
    "summary_table": "summary table kept up to date",
}


def _ms(x: float | None) -> str:
    if x is None:
        return "not measured"
    if x >= 1000:
        return f"{x / 1000:,.1f} s"
    return f"{x:,.2f} ms" if x < 10 else f"{x:,.0f} ms"


def report_facts(g: IRGraph) -> dict[str, dict[str, Any]]:
    """report -> where it lives, the tables it reads, the writers of those tables."""
    reads = report_tables(g)
    writers = table_writers(g)
    out: dict[str, dict[str, Any]] = {}
    for n in g.nodes.values():
        if n.kind != NodeKind.REPORT:
            continue
        ts = reads.get(n.name, [])
        out[n.name] = {
            "where": f"{n.repo}/{n.path}:L{n.line_start}" if n.path else None,
            "reads": ts,
            "writers": {t: [w["cite"] or w["function"] for w in writers.get(t, [])] for t in ts},
        }
    return out


def ladder_facts(results: Path) -> dict[str, Any] | None:
    """The measured ladder for one report (optimization.json of `lma optimize --ladder`)."""
    f = results / "optimization.json"
    if not f.is_file():
        return None
    r = json.loads(f.read_text(encoding="utf-8"))
    lad = r.get("ladder") or {}
    steps = {s["step"]: s for s in lad.get("steps", [])}
    live = [
        (s["per_request_ms"], k)
        for k, s in steps.items()
        if k in STEP_NAMES and s.get("status") == "accepted" and s.get("per_request_ms") is not None
    ]
    cache = steps.get("cache") or {}
    pre = steps.get("pre_generate") or {}
    td = lad.get("time_dependence") or {}
    legacy = [s.get("legacy_per_request_ms") for s in steps.values()]
    legacy_ms = [x for x in legacy if x is not None]
    fastest = None
    if live:
        ms, step = min(live)
        fastest = {"step": step, "ms_per_request": ms}
        wc = steps[step].get("write_cost") or {}
        if wc.get("with_triggers_median_ms") and wc.get("without_triggers_median_ms"):
            fastest["write_ms_with_without"] = [
                wc["with_triggers_median_ms"],
                wc["without_triggers_median_ms"],
            ]
    return {
        "measured_at": r.get("generated_at"),
        "data": f"synthetic, {r.get('scale', {}).get('orders')} orders, sandbox only",
        "legacy_ms_per_request": (
            {"min": min(legacy_ms), "max": max(legacy_ms)} if legacy_ms else None
        ),
        "fastest_live": fastest,
        "cache": {
            "status": cache.get("status"),
            "hit_ms": cache.get("per_request_ms"),
            "miss_ms": cache.get("miss_per_request_ms"),
        }
        if cache
        else None,
        "pre_generated": {"status": pre.get("status"), "serve_ms": pre.get("per_request_ms")}
        if pre
        else None,
        "clock_dependent": td.get("time_dependent"),
        "closed_periods_change_with_the_clock": (
            None
            if td.get("closed_periods_immutable") is None
            else not td["closed_periods_immutable"]
        ),
    }


def draft_policy(
    m: Manifest,
    g: IRGraph,
    reports: list[str],
    results_root: Path,
    current: Path | None = None,
) -> tuple[str, str, dict[str, Any]]:
    """(policy YAML, sign-off sheet Markdown, data). Unknown reports raise ValueError."""
    facts = report_facts(g)
    unknown = [r for r in reports if r not in facts]
    if unknown:
        raise ValueError(f"no Report node for {unknown}; reports in the graph: {sorted(facts)}")
    existing = read_entries(current) if current is not None and current.is_file() else {}
    cols = sorted({n.name for n in g.nodes.values() if n.kind == NodeKind.DB_TABLE})
    matrix = invalidation_matrix({r: f["reads"] for r, f in facts.items()}, cols)
    rows_by_table = {row["table"]: row for row in matrix["rows"]}
    data: dict[str, Any] = {"project": m.project, "reports": {}}
    entries: dict[str, Any] = {}
    for rep in reports:
        f = facts[rep]
        lad = ladder_facts(results_root / rep)
        base: dict[str, Any] = {
            "freshness": "real_time",
            "max_staleness_s": 0,
            "vary_by": list(SCOPE_DIMS),
            "target_ms": None,
            "async_over_ms": 10000,
        }
        if isinstance(existing.get(rep), dict):
            cur = parse_entry(rep, existing[rep], str(current))
            base.update(cur.fields())
        checks = [rows_by_table[t] for t in f["reads"] if t in rows_by_table]
        info = {
            "report": f["where"],
            "invalidated_by_writes_to": f["reads"],
            "writers": f["writers"],
            "invalidation_check": {
                "ok": bool(checks) and all(c["ok"] for c in checks),
                "per_table": {
                    c["table"]: {"drops": c["entries_dropped_for"], "keeps": c["entries_kept_for"]}
                    for c in checks
                },
            },
            "measured": lad,
            "options": [
                f"{label}: freshness={fr}" + (f", max_staleness_s={s}" if s else "")
                for label, fr, s in OPTIONS
            ],
        }
        entries[rep] = base | {"info": info}
        data["reports"][rep] = {"policy": base, "info": info}
    header = (
        "# Freshness policy DRAFT (lma policy draft). Not signed, approves nothing.\n"
        f"# Project {m.project}; written {datetime.now(UTC).date().isoformat()}.\n"
        "# The values are the safe default (always live) or the current policy's values.\n"
        "# The client picks an option per report on the sign-off sheet, a person on the client\n"
        "# side edits freshness / max_staleness_s / vary_by / target_ms / async_over_ms here,\n"
        "# then signs with `lma policy sign` and the client's private key. `info` is for\n"
        "# reading only: it is not signed and the ladder recomputes it from the graph.\n"
        "# approved_by / approved_on (free text) approve nothing.\n"
    )
    body = yaml.dump(
        {"reports": entries}, Dumper=_NoAliases, sort_keys=False, allow_unicode=True, width=100
    )
    return header + body, render_sheet(m.project, reports, data), data


class _NoAliases(yaml.SafeDumper):
    def ignore_aliases(self, data: Any) -> bool:
        return True


def _option_rows(rep: str, info: dict[str, Any]) -> list[str]:
    lad = info.get("measured") or {}
    tables = ", ".join(info["invalidated_by_writes_to"]) or "(no tables found in the graph)"
    fast = lad.get("fastest_live") or {}
    cache = lad.get("cache") or {}
    pre = lad.get("pre_generated") or {}
    live = (
        f"{_ms(fast.get('ms_per_request'))} ({STEP_NAMES.get(fast.get('step', ''), '')})"
        if fast
        else "not measured"
    )
    if fast.get("write_ms_with_without"):
        w, wo = fast["write_ms_with_without"]
        live += f"; but each write to {tables} takes {_ms(w)} instead of {_ms(wo)}"
    hit = (
        f"{_ms(cache.get('hit_ms'))} from a saved copy; {_ms(cache.get('miss_ms'))} for the "
        "first request after a change"
        if cache.get("status") == "accepted"
        else "not measured"
    )
    blob = (
        f"{_ms(pre.get('serve_ms'))} from a pre-built copy"
        if pre.get("status") == "accepted"
        else "not measured"
    )
    clock = (
        " Figures that depend on today's date (for example a rolling window) can lag by "
        "up to the same time."
        if lad.get("clock_dependent")
        else ""
    )
    return [
        "| Tick | Option | What people see | Speed (test copy) |",
        "|---|---|---|---|",
        f"| [ ] | A. Always live | Figures are always current. Nothing is served from a saved "
        f"copy. | {live} |",
        f"| [ ] | B. Up to 5 minutes | A saved copy is used. Any change to {tables} clears it "
        f"as soon as the change log is read.{clock} | {hit} |",
        f"| [ ] | C. Up to 1 hour | As B, with up to 1 hour. Also allows copies built ahead of "
        f"time each hour; a pre-built copy does NOT show changes made after it was built. "
        f"| {hit}; {blob} |",
        "| [ ] | D. Once a day | Figures as of 00:00 UTC. Copies may be built each night; a "
        "pre-built copy shows changes the next day. | " + f"{hit}; {blob} |",
    ]


def render_sheet(project: str, reports: list[str], data: dict[str, Any]) -> str:
    today = datetime.now(UTC).date().isoformat()
    out = [
        f"# Report freshness sign-off: {project}",
        "",
        f"Prepared {today} by the migration tool from the code and from tests on a copy "
        "with made-up data. Nothing changes until you sign.",
        "",
        "**What you decide.** For each report: how old the figures on screen may be. Older "
        "allowed = faster pages. You can always choose *Always live*.",
        "",
    ]
    for rep in reports:
        info = data["reports"][rep]["info"]
        lad = info.get("measured") or {}
        leg = lad.get("legacy_ms_per_request")
        others = sorted(
            {
                r
                for c in info["invalidation_check"]["per_table"].values()
                for r in c["drops"]
                if r != rep
            }
        )
        writers = "; ".join(
            f"{t}: {', '.join(ws) or 'no writer found in the code'}"
            for t, ws in info["writers"].items()
        )
        out += [
            f"## Report `{rep}`",
            "",
            f"- Source: `{info['report']}`. Built from: "
            f"{', '.join(info['invalidated_by_writes_to']) or 'no tables found'}.",
            f"- Written by: {writers or 'none found'}.",
            "- Today it takes "
            + (
                f"{_ms(leg['min'])} to {_ms(leg['max'])} per request on the test copy."
                if leg
                else "an unknown time (not measured yet: run `lma optimize --ladder`)."
            ),
            "- Checked: a change to one of these tables clears this report's saved copies, "
            "and only those of reports built from the same table"
            + (f" (here also: {', '.join(others)})" if others else "")
            + ": "
            + (
                "**yes**." if info["invalidation_check"]["ok"] else "**NO, ask us before signing**."
            ),
        ]
        if lad.get("closed_periods_change_with_the_clock"):
            out.append(
                "- Note: some figures change with the date alone (for example when a month "
                "leaves a rolling window), even with no new data."
            )
        out += ["", *_option_rows(rep, info), ""]
        out += [
            "Who may share a saved copy: [x] each person separately (default) "
            "[ ] same role in the same company [ ] whole company",
            "",
            "Target time per page: ______ ms. Run as a background job (with a notice when "
            "ready) when slower than ______ s.",
            "",
        ]
    out += [
        "## Signature",
        "",
        "Name: ____________________  Role: ____________________  Date: __________",
        "",
        "Your technical contact records these choices in the policy file and signs it with "
        "your organisation's private key (`lma policy sign`). The key stays with you; the "
        "migration team only holds the public key. Any later change to a choice voids the "
        "signature, and the report goes back to *Always live* until it is signed again.",
        "",
    ]
    return "\n".join(out)
