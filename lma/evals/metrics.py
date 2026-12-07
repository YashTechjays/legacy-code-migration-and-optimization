"""Week 3 eval metrics: per case and aggregated (overall, per tag, per model).

- accuracy: cases passed / cases (the code checks of lma/evals/golden.py)
- citation precision: correct distinct cited paths / distinct cited paths (micro-averaged
  over the cases that list relevant paths)
- cross-repo link recall: expected links stated / expected links (micro-averaged)
- cost: USD per run and per case. Under the Claude Code login this is the API-equivalent
  cost the Agent SDK reports, not money charged.
- latency: wall seconds per case (whole workflow: graph nodes, answer, retry)

The no-agent baseline is scored with the same checks on the deterministic briefing; it
makes no model call, so its cost is 0 and its latency is not reported.
"""

from __future__ import annotations

import statistics
from typing import Any

from lma.evals.golden import Case, citation_precision, link_recall, score

SIDES = ("agent", "baseline")


def case_metrics(case: Case, text: str, accepted: bool | None) -> dict[str, Any]:
    """Pass/fail, failures, citation precision and link recall of one answer."""
    s = score(case, text, accepted)
    prec = citation_precision(case, text)
    links = link_recall(case, text)
    return {
        "pass": s.passed,
        "failures": s.failures,
        "precision": None if prec is None
        else {"hit": prec[0].hit, "total": prec[0].total, "off_list": prec[1]},
        "links": None if links is None
        else {"hit": links[0].hit, "total": links[0].total, "missed": links[1]},
    }  # fmt: skip


def _ratio(hit: int, total: int) -> dict[str, Any]:
    return {"hit": hit, "total": total, "rate": round(hit / total, 3) if total else None}


def aggregate(rows: list[dict[str, Any]], side: str) -> dict[str, Any]:
    """Metrics of one side ("agent" or "baseline") over some case rows."""
    n = len(rows)
    passed = sum(bool(r[side]["pass"]) for r in rows)
    precs = [r[side]["precision"] for r in rows if r[side].get("precision")]
    links = [r[side]["links"] for r in rows if r[side].get("links")]
    out: dict[str, Any] = {
        "cases": n,
        "passed": passed,
        "accuracy": round(passed / n, 3) if n else None,
        "citation_precision": _ratio(sum(p["hit"] for p in precs), sum(p["total"] for p in precs)),
        "link_recall": _ratio(sum(lk["hit"] for lk in links), sum(lk["total"] for lk in links)),
    }
    if side == "agent":
        costs = [float(r.get("cost_usd") or 0.0) for r in rows]
        secs = [float(r["seconds"]) for r in rows if r.get("seconds") is not None]
        out["cost_usd"] = round(sum(costs), 4)
        out["cost_usd_per_case"] = round(sum(costs) / n, 4) if n else None
        out["latency_s"] = {
            "mean": round(statistics.mean(secs), 1) if secs else None,
            "median": round(statistics.median(secs), 1) if secs else None,
            "max": round(max(secs), 1) if secs else None,
        }
        out["tokens"] = sum(int(r.get("tokens") or 0) for r in rows)
    return out


def summarise_run(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Overall and per-tag (and per-project) metrics for both sides."""
    tags = sorted({t for r in rows for t in r["tags"]})
    projects = list(dict.fromkeys(r["project"] for r in rows))
    return {
        "overall": {s: aggregate(rows, s) for s in SIDES},
        "by_tag": {t: {s: aggregate([r for r in rows if t in r["tags"]], s) for s in SIDES}
                   for t in tags},
        "by_project": {p: {s: aggregate([r for r in rows if r["project"] == p], s)
                           for s in SIDES} for p in projects},
    }  # fmt: skip


def merge_runs(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Combine result files that share a label (one model run split over several
    invocations, e.g. after a --max-cost stop). Cases are concatenated (a case id seen
    twice for one label is an error) and the metrics recomputed. Order of first label kept."""
    merged: dict[str, dict[str, Any]] = {}
    for run in runs:
        m = merged.setdefault(run["label"], {"label": run["label"], "cases": [], "parts": []})
        seen = {c["id"] for c in m["cases"]}
        dup = seen & {c["id"] for c in run["cases"]}
        if dup:
            raise ValueError(f"{run['label']}: cases in more than one file: {sorted(dup)}")
        m["cases"] += run["cases"]
        m["parts"].append({k: run.get(k) for k in ("source", "seconds", "stopped", "trace")})
    for m in merged.values():
        m["metrics"] = summarise_run(m["cases"])
    return list(merged.values())


def common_subset(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The same runs restricted to the case ids every run has (a like-for-like comparison)."""
    ids = set.intersection(*({c["id"] for c in r["cases"]} for r in runs)) if runs else set()
    out = []
    for r in runs:
        cases = [c for c in r["cases"] if c["id"] in ids]
        out.append({**r, "cases": cases, "metrics": summarise_run(cases)})
    return out


# ---- Markdown ------------------------------------------------------------------------------


def _pct(x: dict[str, Any]) -> str:
    return "n/a" if x["rate"] is None else f"{x['rate'] * 100:.0f}% ({x['hit']}/{x['total']})"


def _acc(a: dict[str, Any]) -> str:
    return f"{a['passed']}/{a['cases']}" + (
        f" ({a['accuracy'] * 100:.0f}%)" if a["accuracy"] is not None else ""
    )


def markdown_tables(runs: list[dict[str, Any]]) -> str:
    """Overall, per-tag and per-project tables for one or more run results (`lma eval`
    JSON files), one column group per model; the baseline is the same for every model."""
    if not runs:
        return ""
    lines = [
        "| Run | Accuracy | Citation precision | Cross-repo link recall | Cost (USD, API-eq.) "
        "| Cost / case | Latency median (s) | Latency mean (s) | Latency max (s) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for run in runs:
        a = run["metrics"]["overall"]["agent"]
        lat = a["latency_s"]
        lines.append(
            f"| {run['label']} | {_acc(a)} | {_pct(a['citation_precision'])} "
            f"| {_pct(a['link_recall'])} | {a['cost_usd']:.2f} | {a['cost_usd_per_case']:.3f} "
            f"| {lat['median']} | {lat['mean']} | {lat['max']} |"
        )
    b = runs[0]["metrics"]["overall"]["baseline"]
    lines.append(
        f"| no-agent baseline | {_acc(b)} | {_pct(b['citation_precision'])} "
        f"| {_pct(b['link_recall'])} | 0 | 0 | - | - | - |"
    )
    out = ["### Overall", "", *lines, ""]
    for key, title in (("by_tag", "By tag"), ("by_project", "By project")):
        groups = list(runs[0]["metrics"][key])
        head = (
            "| "
            + title.split()[-1].capitalize()
            + " | cases | "
            + " | ".join(
                f"{r['label']} acc. | {r['label']} prec. | {r['label']} links" for r in runs
            )
            + " | baseline acc. |"
        )
        sep = "|---|---|" + "---|---|---|" * len(runs) + "---|"
        rows = [head, sep]
        for g in groups:
            cells = []
            for r in runs:
                a = r["metrics"][key].get(g, {}).get("agent")
                if a is None:
                    cells.append("- | - | -")
                    continue
                cells.append(f"{a['passed']}/{a['cases']} | {_pct(a['citation_precision'])} | "
                             f"{_pct(a['link_recall'])}")  # fmt: skip
            base = runs[0]["metrics"][key][g]["baseline"]
            rows.append(f"| {g} | {base['cases']} | " + " | ".join(cells)
                        + f" | {base['passed']}/{base['cases']} |")  # fmt: skip
        out += [f"### {title}", "", *rows, ""]
    return "\n".join(out)


def failure_table(run: dict[str, Any]) -> str:
    """One row per failed agent case: what the code checks said."""
    rows = ["| Case | Tags | Failed checks |", "|---|---|---|"]
    for c in run["cases"]:
        if not c["agent"]["pass"]:
            fails = "; ".join(f.replace("|", "\\|") for f in c["agent"]["failures"])
            rows.append(f"| {c['id']} | {', '.join(c['tags'])} | {fails} |")
    return "\n".join(rows) if len(rows) > 2 else "_no failures_"
