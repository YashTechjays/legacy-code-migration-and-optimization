"""Regression gate: a result file must stay above its floors, or the gate fails.

Floors per result file (lma/evals/gate.yaml):
- `min_pass_rate`: share of trials that pass.
- `min_all_passes`: share of cases that pass in every trial (pass^k), the number that
  matters when the same question must be answered right every time.
- `max_cost_per_trial`: mean USD per trial.

The gate scores the saved answers with the checks as they are now (lma/evals/replay.py), so
it also fails when a changed check breaks answers that used to pass. It makes no model call,
which is why it can run inside `make verify`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from lma.evals.golden import Case
from lma.evals.replay import rescore_rows


@dataclass(frozen=True)
class Floor:
    result: str  # path of the result JSON, relative to the repo root
    min_pass_rate: float | None = None
    min_all_passes: float | None = None
    max_cost_per_trial: float | None = None
    min_trials: int = 1


def load_floors(path: Path) -> list[Floor]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out = []
    for raw in data.get("gates", ()):
        unknown = set(raw) - set(Floor.__dataclass_fields__)
        if unknown:
            raise ValueError(f"gate {raw.get('result')}: unknown keys {sorted(unknown)}")
        out.append(Floor(**raw))
    return out


def measure(rows: list[dict[str, Any]], cases: dict[str, Case]) -> dict[str, Any]:
    """Pass rate, pass^k and mean cost of a result file, with the current checks."""
    now = rescore_rows(rows, cases)
    by_case: dict[str, list[bool]] = {}
    for r in now:
        by_case.setdefault(r["id"], []).append(bool(r["agent_pass"]))
    n = len(now)
    return {
        "trials": n,
        "cases": len(by_case),
        "passed": sum(bool(r["agent_pass"]) for r in now),
        "pass_rate": sum(bool(r["agent_pass"]) for r in now) / n if n else 0.0,
        "all_passes": sum(all(v) for v in by_case.values()) / len(by_case) if by_case else 0.0,
        "cost_per_trial": sum(float(r.get("cost_usd") or 0) for r in now) / n if n else 0.0,
    }


def violations(floor: Floor, m: dict[str, Any]) -> list[str]:
    """Every floor this measurement breaks, as a sentence. Empty means the gate holds."""
    out = []
    if m["trials"] < floor.min_trials:
        out.append(f"{m['trials']} trials, needs at least {floor.min_trials}")
    if floor.min_pass_rate is not None and m["pass_rate"] < floor.min_pass_rate:
        out.append(f"pass rate {m['pass_rate']:.1%} ({m['passed']}/{m['trials']}) is below "
                   f"{floor.min_pass_rate:.0%}")  # fmt: skip
    if floor.min_all_passes is not None and m["all_passes"] < floor.min_all_passes:
        out.append(f"cases right in every pass {m['all_passes']:.1%} is below "
                   f"{floor.min_all_passes:.0%}")  # fmt: skip
    if floor.max_cost_per_trial is not None and m["cost_per_trial"] > floor.max_cost_per_trial:
        out.append(f"cost per trial ${m['cost_per_trial']:.3f} is above "
                   f"${floor.max_cost_per_trial:.3f}")  # fmt: skip
    return out
