"""Result files of `lma eval`, read for the analysis commands (eval-failures, eval-judge,
eval-labels), and the cost-per-step table. No model call."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def read_runs(results: list[Path]) -> tuple[list[dict[str, Any]], list[str]]:
    """Result files as `{"label", "cases", "source"}` runs, plus a line per skipped run."""
    runs, skipped = [], []
    names = [f.name for f in results]
    for f in results:
        data = json.loads(f.read_text(encoding="utf-8"))
        label = data.get("model") or f.stem
        if data.get("skipped"):
            skipped.append(f"- {label}: skipped ({data['skipped']})")
            continue
        # two files with one name (in different folders) keep apart by their folder
        source = f.name if names.count(f.name) == 1 else f"{f.parent.name}/{f.name}"
        runs.append({"label": label, "cases": data.get("cases", []), "source": source})
    return runs, skipped


def pooled_note(runs: list[dict[str, Any]]) -> str:
    """Says which result files were added together under one model name, if any were."""
    by_label: dict[str, list[str]] = {}
    for run in runs:
        by_label.setdefault(run["label"], []).append(run["source"])
    lines = [f"- {label}: {' + '.join(files)}" for label, files in by_label.items()
             if len(files) > 1]  # fmt: skip
    if not lines:
        return ""
    return (
        "\n### Pooled files\n\nThese files have the same model name and are counted "
        "together. Pass them one at a time to compare them.\n\n" + "\n".join(lines) + "\n"
    )


def step_cost_markdown(runs: list[dict[str, Any]]) -> str:
    """Mean cost, seconds and model turns per trial, split by workflow step: the answerer's
    first attempt and its retry after a rejected citation check. Rows without `steps`
    (result files from before 14 Dec 2026) are left out and counted."""
    lines = [
        "| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds "
        "| Mean turns | Share of the model's cost |",
        "|---|---|---|---|---|---|---|---|",
    ]
    by_label: dict[str, list[dict[str, Any]]] = {}
    for run in runs:
        by_label.setdefault(run["label"], []).extend(run["cases"])
    for label, rows in by_label.items():
        with_steps = [r for r in rows if r.get("steps") is not None]
        total = sum(float(s.get("cost_usd") or 0) for r in with_steps for s in r["steps"])
        groups: dict[str, list[dict[str, Any]]] = {}
        for r in with_steps:
            for i, s in enumerate(r["steps"], start=1):
                name = f"{s.get('node')} attempt {i}" if i == 1 else f"{s.get('node')} retry"
                groups.setdefault(name, []).append(s)
        for name, steps in groups.items():
            n = len(steps)
            cost = sum(float(s.get("cost_usd") or 0) for s in steps)
            secs = sum(float(s.get("seconds") or 0) for s in steps)
            turns = sum(int(s.get("turns") or 0) for s in steps)
            share = f"{cost / total * 100:.0f}%" if total else "n/a"
            lines.append(f"| {label} | {len(with_steps)} | {name} | {n} | {cost / n:.4f} "
                         f"| {secs / n:.1f} | {turns / n:.1f} | {share} |")  # fmt: skip
        if len(with_steps) < len(rows):
            lines.append(f"| {label} | {len(rows) - len(with_steps)} | (no step data) "
                         "| - | - | - | - | - |")  # fmt: skip
    return "\n".join(lines)
