"""Evaluate one candidate on a fresh sandbox: legacy timings, apply, candidate timings.

Accepted only if, for EVERY probe, the result (column names, values as exact strings, row
order where the legacy SQL sorts) is identical, base tables are unchanged by running the
report (checksums), the total time drops by at least `min_speedup`, and no probe gets
slower than `max_regression`."""

from __future__ import annotations

import json
import statistics
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from lma.ingest.manifest import Manifest
from lma.optimize.sandbox import OptSandbox, Probe, Scale


@dataclass
class Candidate:
    id: str
    kind: str  # index | rewrite | combined
    title: str
    sql: str
    source: str  # analysis | agent | file
    ladder_step: str  # rewrite | index (CLAUDE.md optimization ladder)


@dataclass
class Verdict:
    candidate: str
    status: str  # accepted | rejected
    why: list[str] = field(default_factory=list)
    parity: dict[str, Any] = field(default_factory=dict)
    timings: dict[str, Any] = field(default_factory=dict)
    speedup: float | None = None
    scale: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _rows(r: dict[str, Any], ordered: bool) -> Any:
    rows = r["result"]["rows"] if r.get("result") else []
    return rows if ordered else sorted(json.dumps(x) for x in rows)


def compare(
    probes: list[Probe],
    before: dict[str, Any],
    after: dict[str, Any],
    min_speedup: float = 1.2,
    max_regression: float = 1.2,
) -> tuple[list[str], dict[str, Any], dict[str, Any], float | None]:
    why: list[str] = []
    parity: dict[str, Any] = {}
    timings: dict[str, Any] = {}
    for pr in probes:
        b, a = before["probes"].get(pr.id, {}), after["probes"].get(pr.id, {})
        if b.get("error"):
            why.append(f"{pr.id}: the legacy SQL itself fails on the sandbox: {b['error']}")
            parity[pr.id] = False
            continue
        if a.get("error"):
            why.append(f"{pr.id}: candidate fails: {a['error']}")
            parity[pr.id] = False
            continue
        same_cols = (b.get("result") or {}).get("columns") == (a.get("result") or {}).get("columns")
        same = same_cols and _rows(b, pr.ordered) == _rows(a, pr.ordered)
        parity[pr.id] = same
        if not same_cols:
            why.append(f"{pr.id}: columns differ")
        elif not same:
            bn = len((b.get("result") or {}).get("rows", []))
            an = len((a.get("result") or {}).get("rows", []))
            br, ar = _rows(b, pr.ordered), _rows(a, pr.ordered)
            k = next((i for i, (x, y) in enumerate(zip(br, ar, strict=False)) if x != y), None)
            sample = (
                f"; first difference at row {k}: legacy {br[k]} vs candidate {ar[k]}"
                if (k is not None)
                else ""
            )
            why.append(
                f"{pr.id}: results differ ({bn} legacy rows, {an} candidate rows){sample}"[:600]
            )
        if not (b.get("stable") and a.get("stable")):
            why.append(f"{pr.id}: results not stable across runs")
        mb, ma = statistics.median(b["ms"]), statistics.median(a["ms"])
        timings[pr.id] = {"legacy_ms": b["ms"], "candidate_ms": a["ms"],
                          "legacy_median": mb, "candidate_median": ma}  # fmt: skip
        if ma > mb * max_regression and ma - mb > 5:
            why.append(f"{pr.id}: slower ({ma:.0f} ms vs {mb:.0f} ms)")
    if before.get("checksums") != after.get("checksums"):
        why.append("base tables changed while running the report (side effect)")
    tb = sum(t["legacy_median"] for t in timings.values())
    ta = sum(t["candidate_median"] for t in timings.values())
    speedup = round(tb / ta, 2) if ta > 0 and timings else None
    if speedup is not None and speedup < min_speedup:
        why.append(f"not faster enough: {speedup}x (needs {min_speedup}x)")
    timings["total"] = {"legacy_median_ms": round(tb, 1), "candidate_median_ms": round(ta, 1)}
    return why, parity, timings, speedup


def evaluate(
    m: Manifest,
    candidate: Candidate,
    probes: list[Probe],
    *,
    database: str,
    work: Path,
    scale: Scale,
    runs: int = 3,
) -> Verdict:
    v = Verdict(candidate.id, "rejected", scale=asdict(scale))
    with OptSandbox(m, database, work, scale) as sb:
        before = sb.bench(probes, runs)
        err = sb.exec_sql(candidate.sql)
        if err:
            v.why = [f"script failed on the sandbox: {err}"]
            return v
        after = sb.bench(probes, runs)
    v.why, v.parity, v.timings, v.speedup = compare(probes, before, after)
    v.status = "accepted" if not v.why and all(v.parity.values()) else "rejected"
    return v
