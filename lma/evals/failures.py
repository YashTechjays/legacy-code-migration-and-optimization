"""Failure categories for eval trials: why did a failed answer fail? Code only, no model.

Each failed trial gets exactly one category, the first rule below that matches. Five are the
usual agent failure modes (hallucinated, looped, bad arguments, gave up, wrong tool); two
are what this agent's own checks add (uncited_claim, left_out).

| category      | rule (on the saved row of `lma eval`)                                        |
|---------------|------------------------------------------------------------------------------|
| hallucinated  | a forbidden statement, a citation the tools never returned, or a definite     |
|               | answer where the truth is "not statically known"                              |
| uncited_claim | the citation check rejected the answer only because a line had no citation,   |
|               | or because the answer had no citation at all (every citation that was given   |
|               | is backed by a tool result)                                                   |
| looped        | the loop guard blocked a repeated tool call in this trial                     |
| bad_arguments | a tool call was rejected or failed with an error (not the loop guard)         |
| gave_up       | empty answer, the worker was stopped by a cap, or the answer opens with       |
|               | "unknown" for a case that has a definite answer                               |
| wrong_tool    | a fact or citation is missing and the tools never returned the file that      |
|               | holds it (the agent searched in the wrong place, or not at all)               |
| left_out      | a fact or citation is missing although the tools did return the file          |
|               | (the evidence was there; the answer did not state or cite it)                 |

`wrong_tool` and `left_out` need the paths the tools returned (`evidence_paths` on the row,
saved since 14 Dec 2026). A row without them (an older result file) is `unclassified` when
it reaches that rule. The rules are heuristics: each row keeps its `signals` so a reader
can check the call.
"""

from __future__ import annotations

from typing import Any

from lma.evals.golden import UNKNOWN, Case

CATEGORIES = (
    "hallucinated", "uncited_claim", "looped", "bad_arguments", "gave_up", "wrong_tool",
    "left_out", "unclassified",
)  # fmt: skip
LOOP_ERROR_PREFIX = "loop:"
LEAD_CHARS = 200  # "gave up" is read from how the answer opens


def _covered(path: str, evidence_paths: list[str]) -> bool:
    return any(e == path or e.startswith(path) for e in evidence_paths)


def signals(case: Case, row: dict[str, Any]) -> dict[str, Any]:
    """Everything the rules look at, for one trial."""
    fails: list[str] = list(row.get("agent_failures") or [])
    answer = str(row.get("answer") or "")
    cites: dict[str, Any] = dict(row.get("citations") or {})
    tools: list[dict[str, Any]] = list(row.get("tools") or [])
    errors = [str(t.get("error")) for t in tools if t.get("error")]
    evidence_paths = row.get("evidence_paths")
    missing_cites = [f.removeprefix("no citation of ") for f in fails
                     if f.startswith("no citation of ")]  # fmt: skip
    return {
        "forbidden": any(f.startswith("forbidden ") for f in fails),
        "guessed": any(f.startswith("does not say it is unknown") for f in fails),
        "invalid_citations": len(cites.get("invalid") or []),
        "uncited_lines": len(cites.get("uncited") or []),
        "no_citations": bool(answer.strip()) and not cites.get("total")
        and any(f.startswith("citation check rejected") for f in fails),
        "loops_blocked": int(row.get("loops_blocked") or 0)
        + sum(e.startswith(LOOP_ERROR_PREFIX) for e in errors),
        "tool_errors": [e for e in errors if not e.startswith(LOOP_ERROR_PREFIX)],
        "stopped": list(row.get("stopped") or []),
        "empty": not answer.strip(),
        # only the lead counts: nearly every answer ends with an "Unknown / unresolved" list
        "says_unknown": bool(UNKNOWN.search(answer.lstrip()[:LEAD_CHARS]))
        and not case.expect_unknown,
        "missing_facts": sum(f.startswith("missing fact ") for f in fails),
        "missing_citations": missing_cites,
        "never_retrieved": None if evidence_paths is None
        else [p for p in case.must_cite if not _covered(p, list(evidence_paths))],
        "tool_calls": row.get("tool_calls"),
    }  # fmt: skip


def classify(case: Case, row: dict[str, Any]) -> tuple[str | None, dict[str, Any]]:
    """Category of one trial (None when it passed) and the signals behind it."""
    if row.get("agent_pass"):
        return None, {}
    s = signals(case, row)
    if s["forbidden"] or s["guessed"] or s["invalid_citations"]:
        return "hallucinated", s
    if s["uncited_lines"] or s["no_citations"]:
        return "uncited_claim", s
    if s["loops_blocked"]:
        return "looped", s
    if s["tool_errors"]:
        return "bad_arguments", s
    missing = bool(s["missing_facts"] or s["missing_citations"])
    if s["empty"] or s["stopped"] or (s["says_unknown"] and missing):
        return "gave_up", s
    if missing:
        if s["never_retrieved"] is None:
            return "unclassified", s
        if s["never_retrieved"] or not s["tool_calls"]:
            return "wrong_tool", s
        return "left_out", s
    return "unclassified", s


def failure_report(runs: list[dict[str, Any]], cases: dict[str, Case]) -> dict[str, Any]:
    """Per run label: trials, failures and the count per category, plus one line per failed
    trial. `runs` are `{"label", "cases": [rows]}` as in lma/evals/repeats.py."""
    out: dict[str, Any] = {}
    for run in runs:
        rows = [r for r in run["cases"] if r["id"] in cases]
        counts = dict.fromkeys(CATEGORIES, 0)
        failed = []
        for r in rows:
            cat, sig = classify(cases[r["id"]], r)
            if cat is None:
                continue
            counts[cat] += 1
            checks = list(r.get("agent_failures") or [])
            failed.append({"id": r["id"], "repeat": r.get("repeat", 1), "category": cat,
                           "failures": checks, "signals": sig})  # fmt: skip
        m = out.setdefault(run["label"], {"trials": 0, "failed": 0, "failures": [],
                                          "counts": dict.fromkeys(CATEGORIES, 0)})  # fmt: skip
        m["trials"] += len(rows)
        m["failed"] += len(failed)
        m["failures"] += failed
        for k, v in counts.items():
            m["counts"][k] += v
    return out


def markdown(report: dict[str, Any]) -> str:
    """Counts per category and model, then the failed trials."""
    labels = list(report)
    if not labels:
        return ""
    head = "| Category | " + " | ".join(labels) + " |"
    lines = [head, "|---|" + "---|" * len(labels)]
    lines.append("| trials | " + " | ".join(str(report[m]["trials"]) for m in labels) + " |")
    lines.append("| failed trials | " + " | ".join(
        f"{report[m]['failed']} ({_share(report[m]['failed'], report[m]['trials'])})"
        for m in labels) + " |")  # fmt: skip
    for cat in CATEGORIES:
        if not any(report[m]["counts"][cat] for m in labels):
            continue
        cells = []
        for m in labels:
            k, failed_n = report[m]["counts"][cat], report[m]["failed"]
            cells.append(f"{k} ({_share(k, failed_n)} of failures)" if k else "0")
        lines.append(f"| {cat} | " + " | ".join(cells) + " |")
    out = ["### Failure categories (failed trials)", "", *lines, ""]
    for m in labels:
        rows = report[m]["failures"]
        out += [f"### Failed trials: {m}", ""]
        if not rows:
            out += ["_no failures_", ""]
            continue
        out += ["| Case | Trial | Category | Failed checks |", "|---|---|---|---|"]
        for f in rows:
            checks = "; ".join(x.replace("|", "\\|") for x in f["failures"])
            out.append(f"| {f['id']} | {f['repeat']} | {f['category']} | {checks} |")
        out.append("")
    return "\n".join(out)


def _share(k: int, n: int) -> str:
    return f"{k / n * 100:.0f}%" if n else "n/a"
