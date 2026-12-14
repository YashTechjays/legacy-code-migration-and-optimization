"""Replay: score saved answers again with the checks as they are now. No model, no graph.

`lma eval` saves every answer. Replaying a result file runs the code checks of
lma/evals/golden.py on those saved answers, so anyone can reproduce the pass counts of a
committed run without Neo4j, the checkouts or a model login, and can see what a changed
check does to answers that already exist.

One thing cannot be recomputed offline: the workflow's citation verdict (it needs the line
spans the tools returned, which are not saved). The replay takes that verdict from the
saved row and says so.
"""

from __future__ import annotations

from typing import Any

from lma.evals.golden import Case, score
from lma.evals.metrics import case_metrics

REJECTED = "citation check rejected the answer"


def accepted_then(row: dict[str, Any]) -> bool:
    """The workflow's citation verdict at the time of the run, from the saved row."""
    return REJECTED not in (row.get("agent_failures") or [])


def rescore_row(case: Case, row: dict[str, Any]) -> dict[str, Any]:
    """The row with `agent_pass` / `agent_failures` from the checks as they are now."""
    answer, accepted = str(row.get("answer") or ""), accepted_then(row)
    s = score(case, answer, accepted)
    out = {**row, "agent_pass": s.passed, "agent_failures": s.failures}
    if "agent" in row:  # the per-answer metrics the statistics read (lma/evals/metrics.py)
        out["agent"] = case_metrics(case, answer, accepted)
    return out


def rescore_rows(rows: list[dict[str, Any]], cases: dict[str, Case]) -> list[dict[str, Any]]:
    """Rows of known cases, rescored. Rows of a case that is no longer in the set are dropped."""
    return [rescore_row(cases[r["id"]], r) for r in rows if r["id"] in cases]


def replay(rows: list[dict[str, Any]], cases: dict[str, Case]) -> dict[str, Any]:
    """Saved pass count, pass count with the current checks, and every trial that changed."""
    known = [r for r in rows if r["id"] in cases]
    now = rescore_rows(known, cases)
    changed = [
        {"id": a["id"], "repeat": a.get("repeat", 1), "saved": bool(a["agent_pass"]),
         "now": bool(b["agent_pass"]), "failures": b["agent_failures"]}
        for a, b in zip(known, now, strict=True)
        if bool(a["agent_pass"]) != bool(b["agent_pass"])
    ]  # fmt: skip
    return {
        "trials": len(known),
        "unknown_case": len(rows) - len(known),
        "saved_pass": sum(bool(r["agent_pass"]) for r in known),
        "now_pass": sum(bool(r["agent_pass"]) for r in now),
        "changed": changed,
    }


def markdown(reports: list[tuple[str, str, dict[str, Any]]]) -> str:
    """One line per result file (`(file, model, report)`), then the trials that changed."""
    lines = [
        "| Result file | Model | Trials | Passed when run | Passed with the checks now | Changed |",
        "|---|---|---|---|---|---|",
    ]
    detail: list[str] = []
    for name, label, r in reports:
        lines.append(f"| {name} | {label} | {r['trials']} | {r['saved_pass']} | {r['now_pass']} "
                     f"| {len(r['changed'])} |")  # fmt: skip
        for c in r["changed"]:
            arrow = "pass -> fail" if c["saved"] else "fail -> pass"
            why = "; ".join(x.replace("|", "\\|") for x in c["failures"]) or "-"
            detail.append(f"| {name} | {c['id']} | {c['repeat']} | {arrow} | {why} |")
    out = ["### Replay: saved answers scored with the current checks", "", *lines, ""]
    if detail:
        out += ["### Trials whose result changed", "",
                "| Result file | Case | Trial | Change | Failed checks now |",
                "|---|---|---|---|---|", *detail, ""]  # fmt: skip
    return "\n".join(out)
