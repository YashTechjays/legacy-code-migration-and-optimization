"""Repeated eval runs: how stable is each model's score? (`lma eval --repeats N`).

A model answers the same case k times. Each answer is one trial. Per model we report:
- accuracy: mean over trials, each pass's accuracy (min / max), and two 95% intervals:
  a percentile bootstrap over cases (resample whole cases, so the k trials of a case stay
  together; this is the honest one) and a Wilson score interval on the pooled trials
  (treats trials as independent, so it is narrower than the truth when trials of one case
  agree; shown for reference);
- pass^k: share of cases right in all their trials; pass@k: right in at least one;
- flaky cases: right in some trials and wrong in others;
- citation precision and cross-repo link recall: pooled (micro) rate, per pass min / max,
  bootstrap interval over cases;
- cost and latency per trial: mean, per pass min / max, bootstrap interval of the mean.

Trials are grouped by run label (the model) and case id, in the order the result files
are given and, inside a file, by the row's `repeat` number. "Pass j" is the j-th trial of
every case that has one; a pass is complete when every case of the model has it.
Pure functions, fixed seed: the same inputs give the same numbers.
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

Row = dict[str, Any]
Z95 = 1.959964
BOOT = 2000
SEED = 20261208


@dataclass(frozen=True)
class Interval:
    low: float
    high: float

    def as_dict(self) -> dict[str, float]:
        return {"low": round(self.low, 4), "high": round(self.high, 4)}


def wilson(k: int, n: int, z: float = Z95) -> Interval | None:
    """Wilson score interval for k successes in n Bernoulli trials (None when n == 0)."""
    if n <= 0:
        return None
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return Interval(max(0.0, centre - half), min(1.0, centre + half))


def bootstrap(
    groups: Sequence[Sequence[Row]], stat: Callable[[list[Row]], float | None],
    n_boot: int = BOOT, seed: int = SEED,
) -> Interval | None:  # fmt: skip
    """Percentile 95% interval of `stat` over the trials of resampled cases. `groups` holds
    the trials of each case; a resample draws len(groups) cases with replacement."""
    if not groups:
        return None
    rng = random.Random(seed)  # noqa: S311 - reproducible resampling, not security
    n = len(groups)
    values: list[float] = []
    for _ in range(n_boot):
        rows = [r for _ in range(n) for r in groups[rng.randrange(n)]]
        v = stat(rows)
        if v is not None:
            values.append(v)
    if not values:
        return None
    values.sort()
    lo = values[int(0.025 * (len(values) - 1))]
    hi = values[math.ceil(0.975 * (len(values) - 1))]
    return Interval(lo, hi)


# ---- grouping ------------------------------------------------------------------------------


def trials_by_case(runs: Sequence[dict[str, Any]]) -> dict[str, dict[str, list[Row]]]:
    """label -> case id -> trials, in file order then `repeat` order. A run is an `lma eval`
    result JSON with a `label`; rows without `repeat` count as repeat 1. Skipped runs (no
    cases) add nothing."""
    out: dict[str, dict[str, list[Row]]] = {}
    for run in runs:
        per = out.setdefault(str(run["label"]), {})
        rows = sorted(run.get("cases", []), key=lambda r: int(r.get("repeat") or 1))
        for row in rows:
            per.setdefault(str(row["id"]), []).append(row)
    return {k: v for k, v in out.items() if v}


def restrict(trials: dict[str, list[Row]], ids: set[str]) -> dict[str, list[Row]]:
    return {cid: t for cid, t in trials.items() if cid in ids}


# ---- statistics of one model ---------------------------------------------------------------


def _acc(rows: list[Row], side: str) -> float | None:
    return sum(bool(r[side]["pass"]) for r in rows) / len(rows) if rows else None


def _micro(rows: list[Row], side: str, key: str) -> float | None:
    parts = [r[side][key] for r in rows if r[side].get(key)]
    total = sum(int(p["total"]) for p in parts)
    return sum(int(p["hit"]) for p in parts) / total if total else None


def _mean(rows: list[Row], key: str) -> float | None:
    vals = [float(r[key]) for r in rows if r.get(key) is not None]
    return statistics.mean(vals) if vals else None


def _ratio_stats(groups: list[list[Row]], passes: list[list[Row]], side: str, key: str) -> Any:
    rows = [r for g in groups for r in g]
    parts = [r[side][key] for r in rows if r[side].get(key)]
    if not parts:
        return None
    per_pass = [v for p in passes if (v := _micro(p, side, key)) is not None]
    ci = bootstrap(groups, lambda rs: _micro(rs, side, key))
    return {
        "hit": sum(int(p["hit"]) for p in parts), "total": sum(int(p["total"]) for p in parts),
        "rate": _round(_micro(rows, side, key)),
        "per_pass_min": _round(min(per_pass)) if per_pass else None,
        "per_pass_max": _round(max(per_pass)) if per_pass else None,
        "ci95_bootstrap": ci.as_dict() if ci else None,
    }  # fmt: skip


def _num_stats(groups: list[list[Row]], passes: list[list[Row]], key: str, total: bool) -> Any:
    rows = [r for g in groups for r in g]
    vals = [float(r[key]) for r in rows if r.get(key) is not None]
    if not vals:
        return None
    ci = bootstrap(groups, lambda rs: _mean(rs, key))
    out: dict[str, Any] = {
        "mean": _round(statistics.mean(vals)), "median": _round(statistics.median(vals)),
        "max": _round(max(vals)), "ci95_bootstrap_mean": ci.as_dict() if ci else None,
    }  # fmt: skip
    if total:
        sums = [sum(float(r.get(key) or 0.0) for r in p) for p in passes]
        out["total"] = _round(sum(vals))
        out["per_pass_total_min"] = _round(min(sums)) if sums else None
        out["per_pass_total_max"] = _round(max(sums)) if sums else None
    else:
        meds = [statistics.median(v) for p in passes
                if (v := [float(r[key]) for r in p if r.get(key) is not None])]  # fmt: skip
        out["per_pass_median_min"] = _round(min(meds)) if meds else None
        out["per_pass_median_max"] = _round(max(meds)) if meds else None
    return out


def _round(x: float | None) -> float | None:
    return None if x is None else round(x, 4)


def passes_of(trials: dict[str, list[Row]]) -> list[list[Row]]:
    """Pass j = the j-th trial of every case that has one."""
    k_max = max((len(t) for t in trials.values()), default=0)
    return [[t[j] for t in trials.values() if len(t) > j] for j in range(k_max)]


def model_stats(trials: dict[str, list[Row]], side: str = "agent") -> dict[str, Any]:
    """Every repeat statistic of one model (or of the no-agent baseline, side="baseline")."""
    ids = list(trials)
    groups = [trials[c] for c in ids]
    ks = [len(g) for g in groups]
    passes = passes_of(trials)
    n_cases = len(ids)
    complete = [j for j, p in enumerate(passes) if len(p) == n_cases]
    trials_n = sum(ks)
    wins = sum(bool(r[side]["pass"]) for g in groups for r in g)
    per_case = {c: sum(bool(r[side]["pass"]) for r in trials[c]) for c in ids}
    per_pass = [{"pass": j + 1, "cases": len(p), "passed": sum(bool(r[side]["pass"]) for r in p),
                 "accuracy": _round(_acc(p, side)), "complete": j in complete}
                for j, p in enumerate(passes)]  # fmt: skip
    full = [float(p["accuracy"]) for p in per_pass if p["complete"] and p["accuracy"] is not None]
    boot = bootstrap(groups, lambda rs: _acc(rs, side))
    wil = wilson(wins, trials_n)
    out: dict[str, Any] = {
        "cases": n_cases, "trials": trials_n,
        "k_min": min(ks) if ks else 0, "k_max": max(ks) if ks else 0,
        "accuracy": {
            "mean": _round(wins / trials_n) if trials_n else None,
            "passed_trials": wins,
            "per_pass": per_pass,
            "min": min(full) if full else None, "max": max(full) if full else None,
            "ci95_bootstrap": boot.as_dict() if boot else None,
            "ci95_wilson_pooled": wil.as_dict() if wil else None,
        },
        "pass_hat_k": _round(sum(per_case[c] == len(trials[c]) for c in ids) / n_cases)
        if n_cases else None,
        "pass_at_k": _round(sum(per_case[c] > 0 for c in ids) / n_cases) if n_cases else None,
        "always": sorted(c for c in ids if per_case[c] == len(trials[c])),
        "never": sorted(c for c in ids if per_case[c] == 0),
        "flaky": sorted(f"{c} ({per_case[c]}/{len(trials[c])})" for c in ids
                        if 0 < per_case[c] < len(trials[c])),
        "citation_precision": _ratio_stats(groups, passes, side, "precision"),
        "link_recall": _ratio_stats(groups, passes, side, "links"),
    }  # fmt: skip
    if side == "agent":
        out["cost_usd"] = _num_stats(groups, passes, "cost_usd", total=True)
        out["latency_s"] = _num_stats(groups, passes, "seconds", total=False)
    return out


def repeat_report(runs: Sequence[dict[str, Any]], ids: set[str] | None = None) -> dict[str, Any]:
    """Per model: agent statistics and the baseline's, optionally on a fixed case set."""
    out: dict[str, Any] = {}
    for label, trials in trials_by_case(runs).items():
        t = restrict(trials, ids) if ids is not None else trials
        if t:
            out[label] = {"agent": model_stats(t), "baseline": model_stats(t, "baseline")}
    return out


def stratified_sample(
    cases: Sequence[Any], n: int, seed: int, key: Callable[[Any], str] = lambda c: c.project
) -> list[Any]:
    """n cases drawn without replacement, spread over groups (default: project) in
    proportion to group size (largest remainder), at least one per group when n allows.
    Same inputs + seed -> same sample, in the input order."""
    if n >= len(cases):
        return list(cases)
    groups: dict[str, list[Any]] = {}
    for c in cases:
        groups.setdefault(key(c), []).append(c)
    quota = {g: n * len(v) / len(cases) for g, v in groups.items()}
    take = {g: max(1 if n >= len(groups) else 0, int(q)) for g, q in quota.items()}
    order = sorted(groups, key=lambda g: quota[g] - int(quota[g]), reverse=True)
    i = 0
    while sum(take.values()) < n:
        g = order[i % len(order)]
        if take[g] < len(groups[g]):
            take[g] += 1
        i += 1
    while sum(take.values()) > n:
        g = max(take, key=lambda g: take[g])
        take[g] -= 1
    rng = random.Random(seed)  # noqa: S311 - reproducible sampling, not security
    chosen = {id(c) for g, v in groups.items() for c in rng.sample(v, min(take[g], len(v)))}
    return [c for c in cases if id(c) in chosen]


# ---- Markdown ------------------------------------------------------------------------------


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x * 100:.0f}%"


def _ci(d: dict[str, float] | None, pct: bool = True, digits: int = 3) -> str:
    if not d:
        return "n/a"
    if pct:
        return f"{d['low'] * 100:.0f}-{d['high'] * 100:.0f}%"
    return f"{d['low']:.{digits}f}-{d['high']:.{digits}f}"


def _range(lo: float | None, hi: float | None, pct: bool = True) -> str:
    if lo is None or hi is None:
        return "n/a"
    return f"{_pct(lo)}-{_pct(hi)}" if pct else f"{lo:.2f}-{hi:.2f}"


def markdown(report: dict[str, Any]) -> str:
    """Accuracy table, other-metrics table and the flaky cases, one row per model."""
    if not report:
        return "_no runs_\n"
    lines = [
        "| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap "
        "over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for label, r in report.items():
        a = r["agent"]
        acc = a["accuracy"]
        k = f"{a['k_min']}" if a["k_min"] == a["k_max"] else f"{a['k_min']}-{a['k_max']}"
        lines.append(
            f"| {label} | {a['cases']} | {a['trials']} ({k}) | {_pct(acc['mean'])} "
            f"({acc['passed_trials']}/{a['trials']}) | {_range(acc['min'], acc['max'])} "
            f"| {_ci(acc['ci95_bootstrap'])} | {_ci(acc['ci95_wilson_pooled'])} "
            f"| {_pct(a['pass_hat_k'])} | {_pct(a['pass_at_k'])} | {len(a['flaky'])} |"
        )
    first = next(iter(report.values()))["baseline"]
    b = first["accuracy"]
    lines.append(
        f"| no-agent baseline (cases of {next(iter(report))}) | {first['cases']} "
        f"| {first['trials']} | {_pct(b['mean'])} | {_range(b['min'], b['max'])} "
        f"| {_ci(b['ci95_bootstrap'])} | - | {_pct(first['pass_hat_k'])} "
        f"| {_pct(first['pass_at_k'])} | {len(first['flaky'])} |"
    )
    out = ["#### Accuracy", "", *lines, ""]
    rows = [
        "| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) "
        "| per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max "
        "| Latency median (s) | Latency mean (95% CI) |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for label, r in report.items():
        a = r["agent"]
        p, lk, c, t = a["citation_precision"], a["link_recall"], a["cost_usd"], a["latency_s"]

        def ratio(x: dict[str, Any] | None) -> str:
            if not x:
                return "n/a | n/a | n/a"
            spread = _range(x["per_pass_min"], x["per_pass_max"])
            return f"{_pct(x['rate'])} ({x['hit']}/{x['total']}) | {spread} | " + _ci(
                x["ci95_bootstrap"]
            )

        cost = (f"{c['total']:.2f} | {c['mean']:.3f} ({_ci(c['ci95_bootstrap_mean'], False)}) | "
                f"{_range(c['per_pass_total_min'], c['per_pass_total_max'], False)}"
                if c else "n/a | n/a | n/a")  # fmt: skip
        lat = (f"{t['median']:.1f} | {t['mean']:.1f} ({_ci(t['ci95_bootstrap_mean'], False, 1)})"
               if t else "n/a | n/a")  # fmt: skip
        rows.append(f"| {label} | {ratio(p)} | {ratio(lk)} | {cost} | {lat} |")
    out += ["#### Citation precision, link recall, cost, latency", "", *rows, ""]
    out += ["#### Flaky cases (right in some trials, wrong in others)", ""]
    for label, r in report.items():
        flaky = r["agent"]["flaky"]
        out.append(f"- {label}: " + (", ".join(flaky) if flaky else "none"))
    base_flaky = [f for r in report.values() for f in r["baseline"]["flaky"]]
    out.append("- no-agent baseline: " + (", ".join(sorted(set(base_flaky))) or "none")
               + " (deterministic, so any entry here is a bug)")  # fmt: skip
    return "\n".join(out) + "\n"
