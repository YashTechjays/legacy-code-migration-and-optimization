"""Triage report: Markdown rendered only from the JSON result (no number is typed twice)."""

from __future__ import annotations

from typing import Any


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.1f}%"


def render_triage(r: dict[str, Any], top: int = 25) -> str:
    s, th = r["summary"], r["thresholds"]
    out = [
        f"# Triage: {r['project']} / {r['repo']}"
        + (f" / {r['solution']}" if r["solution"] else ""),
        "",
        f"Commit `{(r['commit'] or 'local tree')[:12]}`, generated {r['generated_at']}, "
        f"rule pack B1 v{r['rules_version']}. Command: `{r['command']}`.",
        "",
        f"Thresholds: rewrite if rewrite >= {th['rewrite_pct']}% of lines; reuse if "
        f"refactor + rewrite < {th['reuse_max_pct']}%; otherwise refactor. Low confidence "
        f"if bind coverage < {th['min_bind'] * 100:.0f}% or packages are missing.",
        "",
    ]
    out += [f"> {n}" for n in r.get("notes", [])]
    out += ["", "## Summary", "", "| Bucket | Projects | Share of projects |", "|---|---:|---:|"]
    for b, n in s["buckets"].items():
        out.append(f"| {b} | {n} | {_pct(s['buckets_pct'][b])} |")
    out += ["", "| Lines | Count | Share |", "|---|---:|---:|"]
    for c in ("rewrite", "refactor", "reuse"):
        out.append(f"| {c} | {s['lines'][c]} | {_pct(s['lines_pct'][c])} |")
    out += [
        "",
        f"Projects needing human review: {s['needs_human']} of {s['projects']}. "
        f"Low-confidence projects: {s['low_confidence']}.",
        "",
        "## Projects",
        "",
        "| Project | Type | TFM | Lines | Rewrite | Refactor | Reuse | Bucket | Human review "
        "| Bind coverage | Confidence |",
        "|---|---|---|---:|---:|---:|---:|---|---|---:|---|",
    ]
    for p in r["projects"]:
        cov = "n/a" if p["bind_coverage"] is None else f"{p['bind_coverage'] * 100:.1f}%"
        total = sum(p["lines"].values())
        out.append(
            f"| {p['name']} | {p['project_type']} | {p['tfm'] or '?'} | {total} | "
            f"{_pct(p['pct']['rewrite'])} | {_pct(p['pct']['refactor'])} | "
            f"{_pct(p['pct']['reuse'])} | **{p['bucket']}** | "
            f"{', '.join(p['human_reasons']) or 'no'} | {cov} | {p['confidence']} |"
        )
    out += ["", "## Why each project landed where it did", ""]
    for p in r["projects"]:
        out.append(f"### {p['name']} ({p['bucket']})")
        out.append("")
        for x in p["reasons"][:8]:
            rep = f" Replacement: {x['replacement']}." if x["replacement"] else ""
            out.append(
                f"- `{x['tag']}` ({x['cls']}): {x['lines']} lines in {x['units']} units, "
                f"e.g. {', '.join(x['examples'])}.{rep}"
            )
        if not p["reasons"]:
            out.append("- no refactor or rewrite tags: every bound API exists in .NET 10")
        out += [f"- human review: {n}" for n in p["human_notes"]]
        out += [f"- confidence: {n}" for n in p["confidence_notes"]]
        out += [f"- project file problem: {e}" for e in p["errors"]]
        out.append("")
    h = r["hotspots"]
    out += [
        "## Coupling hotspots",
        "",
        f"Unit: class. Metrics: {', '.join(h['metrics'])}. Score = mean percentile rank "
        f"(0-1). Top {h['review_share'] * 100:.0f}% marked for human review. "
        f"Churn: {h['churn_note']}.",
        "",
        "| # | Class | Project | Fan-in | Fan-out | Cycle size | Churn commits | "
        "Churn lines | Score | Review |",
        "|---:|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for i, c in enumerate(h["classes"][:top], 1):
        churn = (
            ("n/a", "n/a") if c["churn_commits"] is None else (c["churn_commits"], c["churn_lines"])
        )
        out.append(
            f"| {i} | `{c['name']}` ({c['path']}:L{c['line']}) | {c['module'] or '?'} | "
            f"{c['fan_in']} | {c['fan_out']} | {c['scc_size']} | {churn[0]} | {churn[1]} | "
            f"{c['score']:.3f} | {'yes' if c['review'] else ''} |"
        )
    out += ["", f"Dependency cycles between classes: {len(h['cycles'])}.", ""]
    for cy in h["cycles"][:10]:
        shown = ", ".join(f"`{x}`" for x in cy[:8]) + (" ..." if len(cy) > 8 else "")
        out.append(f"- {len(cy)} classes: {shown}")
    return "\n".join(out) + "\n"
