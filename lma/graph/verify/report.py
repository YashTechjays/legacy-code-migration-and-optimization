"""Graph verification report: Markdown rendered only from the JSON result."""

from __future__ import annotations

from collections import Counter
from typing import Any


def render_verify(r: dict[str, Any], listed: int = 30) -> str:
    out = [
        f"# Graph verification: {r['project']}",
        "",
        f"Generated {r['generated_at']}. Command: `{r['command']}`.",
        "",
    ]
    for c in r["compiler"]:
        share = "n/a" if c["confirmed_share"] is None else f"{c['confirmed_share'] * 100:.1f}%"
        k = c["counts"]
        out += [
            f"## Compiler check: {c['repo']} (commit `{(c.get('commit') or 'local')[:12]}`)",
            "",
            "CALLS edges re-resolved by Roslyn with one compilation per project and real "
            "references (.NET Framework 4.8 reference assemblies, restored NuGet DLLs, "
            "project references). Same compiler as the graph build, better inputs.",
            "",
            "| Checked | Confirmed | Contradicted | Unverifiable | Confirmed share |",
            "|---:|---:|---:|---:|---:|",
            f"| {c['checked']} | {k['confirmed']} | {k['contradicted']} | "
            f"{k['unverifiable']} | {share} |",
            "",
            f"In-source calls the compiler finds that the graph lacks: {len(c['missing'])} "
            f"(plus {c['missing_no_node']} whose caller or callee has no Function node). "
            f"UNRESOLVED edges: {c['unresolved_total']}, of which the compiler resolves "
            f"{len(c['unresolved_resolvable'])} (candidates only; the graph is not changed).",
            "",
        ]
        for binding, v in sorted(c.get("by_binding", {}).items()):
            out += [
                f"Edges the graph build could not bind (`{binding}`: "
                + ("the only overload that takes that many arguments" if binding == "arity"
                   else "one edge per candidate overload, low confidence")
                + f"): confirmed {v['confirmed']}, contradicted {v['contradicted']}, "
                f"unverifiable {v['unverifiable']} (included above).",
                "",
            ]  # fmt: skip
        nc = ", ".join(f"{t} {n}" for t, n in c["not_checked"].items()) or "none"
        out += [f"Not checked by a compiler (structure or SQL/route facts): {nc}.", ""]
        why = Counter(
            e["detail"].split(" (")[0] if e["status"] == "unverifiable" else ""
            for e in c["edges"]
            if e["status"] == "unverifiable"
        )
        if why:
            out += ["Unverifiable, by reason:", ""]
            out += [f"- {reason}: {n}" for reason, n in why.most_common()]
            out.append("")
        bad = [e for e in c["edges"] if e["status"] == "contradicted"]
        if bad:
            out += [
                f"Contradicted edges ({len(bad)}; first {min(listed, len(bad))}):",
                "",
                "| Caller | Graph callee | Call site | Compiler says |",
                "|---|---|---|---|",
            ]
            for e in bad[:listed]:
                out.append(
                    f"| `{e['src'].split(':', 2)[-1]}` | `{e['dst'].split(':', 2)[-1]}` | "
                    f"{e['path']}:L{e['line']} | {e['detail']} |"
                )
            out.append("")
        if c["missing"]:
            out += [f"Missing edges (first {min(listed, len(c['missing']))}):", ""]
            out += [
                f"- `{m['src'].split(':', 2)[-1]}` -> `{m['dst'].split(':', 2)[-1]}` at "
                f"{m['path']}:L{m['line']}"
                for m in c["missing"][:listed]
            ]
            out.append("")
    for d in r["rebuild"]:
        out += [
            f"## {d['label']}",
            "",
            f"Nodes {d['nodes'][0]} / {d['nodes'][1]}, edges {d['edges'][0]} / "
            f"{d['edges'][1]}. Differences: **{d['differences']}**.",
            "",
        ]
        out += [f"- {kind}: {n}" for kind, n in d["counts"].items() if n]
        out += [f"- note: {n}" for n in d["notes"]]
        for kind, ex in d["examples"].items():
            out.append(f"- e.g. {kind}: " + ", ".join(f"`{x}`" for x in ex[:5]))
        out.append("")
    out += [f"- {n}" for n in r.get("notes", [])]
    return "\n".join(out) + "\n"
