"""Evidence report per unit: what was changed, by whom (rules or agent), which checks ran
and what they showed. JSON is the record; Markdown is for the reviewer and the PR."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def write_evidence(dir_: Path, slug: str, ev: dict[str, Any]) -> tuple[Path, Path]:
    dir_.mkdir(parents=True, exist_ok=True)
    jpath, mpath = dir_ / f"{slug}.json", dir_ / f"{slug}.md"
    jpath.write_text(json.dumps(ev, indent=1, default=str), encoding="utf-8")
    mpath.write_text(render(ev), encoding="utf-8")
    return jpath, mpath


def _mark(r: dict[str, Any]) -> str:
    if not r["ran"]:
        return "not run"
    if r["passed"] is None:
        return "inconclusive"
    return "passed" if r["passed"] else "FAILED"


def render(ev: dict[str, Any]) -> str:
    u = ev["unit"]
    out = [
        f"# Evidence: {u['name']} ({ev['status']})",
        "",
        f"Project `{ev['project']}`, repo `{u['repo']}`, unit `{u['path']}` ({u['kind']}). "
        f"Path {ev.get('path', 'B1')}. Legacy cutoff `{str(ev.get('cutoff', ''))[:12]}`, "
        f"branch `{ev.get('branch', '')}`, commit `{str(ev.get('commit') or '')[:12]}`. "
        f"Generated {ev.get('generated_at', '')}.",
        "",
        "## Verification ladder (only checks that ran count)",
        "",
        "| # | Check | Result | Detail |",
        "|---:|---|---|---|",
    ]
    for r in ev["ladder"]:
        detail = r["detail"] if r["ran"] else r["reason"]
        out.append(f"| {r['n']} | {r['what']} | {_mark(r)} | {detail} |")
    g = ev.get("guards", {})
    out += ["", "## Guards", ""]
    if g.get("fired"):
        out += [f"- **{x}**" for x in g["fired"]]
    else:
        out.append("- none fired")
    out.append(
        f"- methods: {g.get('methods_legacy', 0)} legacy, {g.get('methods_migrated', 0)} migrated"
    )
    for k, label in (
        ("missing_methods", "missing"),
        ("arity_changed", "signature changed"),
        ("compile_dropped", "no longer compiled"),
        ("tests_weakened", "tests weakened"),
        ("test_files_changed", "test files changed"),
        ("code_switched_off", "code switched off"),
        ("allowed_missing", "missing but excused by a rule"),
        ("policy", "rule-pack policy"),
    ):
        if g.get(k):
            out.append(f"- {label}: " + ", ".join(f"`{x}`" for x in g[k][:20]))
    up = ev.get("ui_parity") or {}
    if up.get("cases"):  # F1 pages: one row per browser case (rung 6)
        out += ["", "## UI parity cases (rung 6)", "", "| Case | Hidden | Result | Screenshot "
                "diff | Problems |", "|---|---|---|---:|---|"]  # fmt: skip
        for c in up["cases"]:
            ratio = "-" if c.get("shot_ratio") is None else f"{c['shot_ratio']:.2%}"
            probs = "; ".join(c.get("problems", [])).replace("|", "/")[:240]
            out.append(
                f"| {c['id']} | {'yes' if c['hidden'] else 'no'} | "
                f"{'passed' if c['ok'] else 'FAILED'} | {ratio} | {probs} |"
            )
    if ev.get("untrusted_text"):
        out += ["", "## Text addressed to an AI model in the legacy files (client data)", ""]
        out += [f"- `{x}`" for x in ev["untrusted_text"]]
    rv = ev.get("review") or {}
    if rv.get("ran"):
        out += ["", f"## Second-model review ({rv.get('model')}, {rv.get('prompt_version')})", ""]
        out.append(f"- verdict: {rv.get('verdict')}. {rv.get('notes', '')}")
        out += [
            f"- `{f.get('file')}:{f.get('line')}` ({f.get('severity')}): legacy "
            f"{f.get('legacy')}; migrated {f.get('migrated')}"
            for f in rv.get("findings", [])[:20]
        ]
    det = ev.get("deterministic", {})
    out += ["", "## Deterministic changes (rule pack)", ""]
    out += [f"- `{c['path']}` ({c['kind']}): {c['detail']}" for c in det.get("changes", [])] or [
        "- none"
    ]
    for n in det.get("notes", []):
        out.append(f"- note: {n}")
    for n in det.get("missing", []):
        out.append(f"- left for the agent: {n}")
    out += ["", "## Agent", ""]
    attempts = ev.get("attempts", [])
    if not attempts:
        out.append("- no agent attempt (the deterministic upgrade was enough, or no worker)")
    for a in attempts:
        out.append(
            f"- attempt {a['n']}: errors before {a['errors_before']}, after {a['errors_after']}; "
            f"{a.get('turns', 0)} turns, {a.get('tool_calls', 0)} tool calls, "
            f"${a.get('cost_usd', 0):.3f}, {a.get('seconds', 0)} s. {a.get('summary', '')[:300]}"
        )
    if ev.get("stop_reason"):
        out.append(f"- stopped: {ev['stop_reason']}")
    b = ev.get("build", {})
    out += [
        "",
        "## Build",
        "",
        f"- final build: {'ok' if b.get('ok') else 'FAILED'}, "
        f"{len(b.get('errors', []))} error(s), {len(b.get('warnings', []))} warning(s)",
    ]
    for e in b.get("errors", [])[:20]:
        out.append(f"  - `{e['file']}({e['line']})` {e['code']}: {e['message']}")
    t = ev.get("tests")
    if t:
        out += [
            "",
            "## Tests",
            "",
            f"- {t['passed']} passed, {t['failed']} failed, "
            f"{t['skipped']} skipped of {t['total']} (from {', '.join(t.get('projects', []))})",
        ]
        out += [
            f"  - FAILED `{c['name']}`: {c['message'][:200]}"
            for c in t.get("cases", [])
            if c["outcome"] == "Failed"
        ][:20]
        if t.get("baseline"):
            out.append(f"- baseline: {t['baseline']}")
    files = ev.get("changed_files", [])
    out += ["", f"## Files changed ({len(files)})", ""] + [f"- `{f}`" for f in files[:60]]
    return "\n".join(out) + "\n"
