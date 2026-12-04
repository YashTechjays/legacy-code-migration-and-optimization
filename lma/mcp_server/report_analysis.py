"""Deterministic optimization advice for one report (optimization track, demo slice).

Pure functions over facts already in the graph: the report's dependency chain, the SQL
smells the SQL adapter found, the indexes in the schema and the query stats. No database is
touched and nothing is applied. Every suggestion is a *proposal* that must pass parity tests
and a before/after benchmark on a sandbox copy before anyone accepts it (CLAUDE.md,
"Optimization track").

Ladder order (cheapest safe option first): rewrite -> index -> materialized view / summary
table -> result cache -> pre-generated blob -> async job. Expected gains are heuristic
estimates from the recorded avg_ms, labelled as such; the benchmark decides.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

STATUS = (
    "proposal only, not applied: needs parity tests (identical results) and a before/after "
    "benchmark on a sandbox copy; DB changes ship as reviewed migration scripts"
)
LADDER = ("rewrite", "index", "materialized_view", "cache", "pre_generate", "async_job")

# Share of the statement's time each smell is assumed to cost (heuristic, for ranking only).
SMELL_COST = {
    "cursor_loop": 0.25,
    "query_in_loop": 0.30,
    "correlated_subquery": 0.25,
    "non_sargable": 0.10,
    "select_star": 0.02,
    "temp_table": 0.03,
}
REWRITE_HOW = {
    "cursor_loop": "replace the cursor with one set-based SELECT (GROUP BY month)",
    "query_in_loop": "move the per-row query out of the loop: join it once, grouped by month",
    "correlated_subquery": "replace the correlated subquery with a grouped LEFT JOIN or "
    "conditional aggregation (SUM(CASE WHEN ...))",
    "non_sargable": "compare the raw column to a range (created_at >= :start AND created_at "
    "< :end) instead of wrapping it in a function, so an index can be used",
    "select_star": "list the columns explicitly",
    "temp_table": "drop the temporary table once the loop is gone; return the SELECT directly",
}
CACHE_MIN_CALLS = 100  # calls per stats window before a result cache is worth it
SLOW_MS = 1000.0  # avg_ms above which pre-generation is worth it
ASYNC_P95_MS = 10_000.0  # p95 above which a synchronous request risks timeouts
AGGREGATE_RATIO = 1000  # rows examined per row sent that marks a heavy aggregate


@dataclass
class SqlObjectFacts:
    id: str
    kind: str  # DbView | StoredProc
    name: str
    cite: str | None
    repo: str | None
    path: str | None
    smells: list[dict[str, Any]] = field(default_factory=list)  # kind, line, detail
    join_columns: list[str] = field(default_factory=list)
    filter_columns: list[str] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)
    stats_cite: str | None = None


@dataclass
class ReportFacts:
    name: str
    title: str | None
    cite: str | None
    stats: dict[str, Any]
    stats_cite: str | None
    objects: list[SqlObjectFacts]
    table_indexes: dict[str, list[str]]  # base table -> leading indexed columns
    table_cites: dict[str, list[str]]  # base table -> DEPENDS_ON evidence cites
    writers: dict[str, list[dict[str, Any]]]  # base table -> [{function, repo, cite}]


def smells_from_props(props: dict[str, Any]) -> list[dict[str, Any]]:
    raw = props.get("smells_json")
    if not raw:
        return []
    loaded = json.loads(raw)
    return [s for s in loaded if isinstance(s, dict)]


def smell_cite(obj: SqlObjectFacts, line: int) -> str | None:
    if not obj.repo or not obj.path:
        return None
    return f"[{obj.repo}/{obj.path}:L{line}-L{line}]"


def _estimate(avg_ms: float | None, remaining_share: float, basis: str) -> dict[str, Any]:
    out: dict[str, Any] = {"basis": basis, "label": "estimate, needs benchmark"}
    if avg_ms:
        after = max(1.0, avg_ms * remaining_share)
        out.update(
            avg_ms_before=round(avg_ms),
            avg_ms_after_estimate=round(after),
            reduction_pct_estimate=round(100 * (1 - after / avg_ms)),
        )
    return out


def missing_indexes(facts: ReportFacts) -> list[dict[str, Any]]:
    """One composite index per base table over its join/filter columns that no existing
    index leads with: join columns first (lookups), then filter columns."""
    wanted: dict[str, dict[str, set[str]]] = {}
    for obj in facts.objects:
        for role, cols in (("join", obj.join_columns), ("filter", obj.filter_columns)):
            for qualified in cols:
                table, _, col = qualified.partition(".")
                if table in facts.table_indexes and col:
                    wanted.setdefault(table, {}).setdefault(col, set()).add(role)
    out = []
    for table, by_col in sorted(wanted.items()):
        existing = facts.table_indexes.get(table, [])
        missing = {c: r for c, r in by_col.items() if c not in existing}
        if not missing:
            continue
        ordered = sorted(missing, key=lambda c: ("join" not in missing[c], c))
        out.append({
            "table": table,
            "columns": ordered,
            "used_for": {c: sorted(missing[c]) for c in ordered},
        })  # fmt: skip
    return out


def _dedupe(cites: list[str]) -> list[str]:
    return list(dict.fromkeys(c for c in cites if c))


def suggest(facts: ReportFacts) -> list[dict[str, Any]]:
    """Ranked ladder of proposals. Each item: step, title, actions, evidence, expected_gain,
    risk, status."""
    avg = facts.stats.get("avg_ms")
    calls = facts.stats.get("calls")
    p95 = facts.stats.get("p95_ms")
    examined = facts.stats.get("rows_examined_avg")
    sent = facts.stats.get("rows_sent_avg")
    stats_ev = [facts.stats_cite] if facts.stats_cite else []
    tables = sorted(facts.table_indexes)
    time_dependent = [
        (o, s) for o in facts.objects for s in o.smells if s.get("kind") == "time_dependent"
    ]
    out: list[dict[str, Any]] = []

    # a. rewrite
    actions, ev, remaining = [], list(stats_ev), 1.0
    for obj in facts.objects:
        kinds = sorted({s["kind"] for s in obj.smells if s.get("kind") in REWRITE_HOW})
        for kind in kinds:
            lines = sorted({int(s["line"]) for s in obj.smells if s.get("kind") == kind})
            actions.append(
                {"object": obj.name, "smell": kind, "lines": lines, "how": REWRITE_HOW[kind]}
            )
            ev += [c for ln in lines if (c := smell_cite(obj, ln))]
            remaining *= 1 - SMELL_COST.get(kind, 0.0)
    if actions:
        out.append({
            "step": "rewrite",
            "title": "Rewrite the SQL set-based (no cursor, no per-row or correlated queries)",
            "actions": actions,
            "evidence": ev,
            "expected_gain": _estimate(
                avg, remaining,
                "each removed smell is assumed to cost a fixed share of the statement time "
                f"({', '.join(f'{k} {int(v * 100)}%' for k, v in SMELL_COST.items())})",
            ),
            "risk": "low: same database, same result set; parity tests compare every month",
        })  # fmt: skip

    # b. index
    missing = missing_indexes(facts)
    if missing:
        ev = list(stats_ev) + [c for m in missing for c in facts.table_cites.get(m["table"], [])]
        ratio = f"{examined:,} rows examined for {sent} sent" if examined and sent else None
        out.append({
            "step": "index",
            "title": "Add indexes for the join and date-range columns",
            "actions": [
                {**m, "proposed_ddl": f"CREATE INDEX ix_{m['table']}_{'_'.join(m['columns'])} "
                                      f"ON {m['table']} ({', '.join(m['columns'])});",
                 "current_indexes": facts.table_indexes.get(m["table"], [])}
                for m in missing
            ],
            "evidence": ev,
            "expected_gain": _estimate(
                avg, 0.4,
                "turns full scans into index lookups/range scans"
                + (f" ({ratio})" if ratio else "")
                + "; a date index only helps once the predicate is sargable (rewrite first)",
            ),
            "risk": "low-medium: extra write cost on every insert into "
            + ", ".join(sorted({m["table"] for m in missing}))
            + "; build online on large tables",
        })  # fmt: skip

    # c. materialized view / summary table
    views = [o for o in facts.objects if o.kind == "DbView"]
    heavy = bool(examined and sent and examined / max(sent, 1) >= AGGREGATE_RATIO)
    if views or heavy:
        target = views[0] if views else facts.objects[0] if facts.objects else None
        ev = list(stats_ev) + ([target.cite] if target and target.cite else [])
        out.append({
            "step": "materialized_view",
            "title": "Summary table per month with incremental refresh",
            "actions": [{
                "what": f"materialize {target.name if target else 'the report query'} into a "
                        "summary table (MySQL has no materialized views; on SQL Server an "
                        "indexed view, on Postgres a materialized view)",
                "refresh": "closed months are immutable: compute once; refresh the current "
                           "month incrementally on writes to " + ", ".join(tables),
            }],
            "evidence": ev,
            "expected_gain": _estimate(
                avg, 0.01,
                "reads ~one row per month instead of aggregating every order"
                + (f" ({examined:,} rows examined per call)" if examined else ""),
            ),
            "risk": "medium: refresh logic must match the view exactly; parity test on every "
                    "month, including the current one",
        })  # fmt: skip

    # d. result cache
    if calls and calls >= CACHE_MIN_CALLS:
        writer_list = [w for t in tables for w in facts.writers.get(t, [])]
        ev = list(stats_ev) + [w["cite"] for w in writer_list if w.get("cite")]
        out.append({
            "step": "cache",
            "title": "Redis result cache keyed by report + params + user/role/tenant",
            "actions": [{
                "key": f"report:{facts.name}:{{params}}:{{tenant}}:{{role}}"
                       + (":{as_of_date}" if time_dependent else ""),
                "invalidate_on_writes_to": tables,
                "writers_to_hook": [
                    {"function": w["function"], "repo": w["repo"], "cite": w.get("cite")}
                    for w in writer_list
                ],
                "ttl": "bounded by the report's freshness policy (client sign-off)",
            }],
            "evidence": ev,
            "expected_gain": {
                "basis": f"{calls} calls in the stats window return the same small result; "
                         "a hit costs ~5 ms instead of the query",
                "label": "estimate, needs benchmark",
                "avg_ms_hit_estimate": 5,
                "db_time_saved_per_window_s_at_90pct_hits": round(0.9 * calls * avg / 1000)
                if avg else None,
            },
            "risk": "medium: stale data if a writer is missed; the key must include "
                    "user/role/tenant (row-level security)",
        })  # fmt: skip

    # e. pre-generated blob
    if avg and avg >= SLOW_MS:
        out.append({
            "step": "pre_generate",
            "title": "Pre-generate closed periods to blob storage (CSV/Parquet/PDF)",
            "actions": [{
                "what": "render closed months/years once (nightly or on period close) and "
                        "store them encrypted in S3 / Azure Blob; serve the open period live",
                "download": "signed, short-lived URL per user; same access rules as the screen",
            }],
            "evidence": list(stats_ev),
            "expected_gain": _estimate(
                avg, min(1.0, 100 / avg),
                "closed periods become a stored-file download (~100 ms); the open period "
                "still runs live",
            ),
            "risk": "low-medium: only for periods that can no longer change; blobs encrypted",
        })  # fmt: skip

    # f. async job (only when requests risk timing out)
    if p95 and p95 >= ASYNC_P95_MS:
        out.append({
            "step": "async_job",
            "title": "Run the remaining live part as an async job with progress + notify",
            "actions": [{"what": f"p95 is {p95:,.0f} ms: return a job id, poll or notify "
                                 "instead of holding the request open"}],
            "evidence": list(stats_ev),
            "expected_gain": {"basis": "removes request timeouts; does not reduce DB time",
                              "label": "estimate, needs benchmark"},
            "risk": "low: UX change, needs product sign-off",
        })  # fmt: skip

    for rank, item in enumerate(out, start=1):
        item["evidence"] = _dedupe(item["evidence"])
        item["cite"] = " ".join(item["evidence"][:2])  # copy this onto the proposal's line
        item["rank"] = rank
        item["ladder_position"] = LADDER.index(item["step"]) + 1
        item["status"] = STATUS
    return out


def notes_for(facts: ReportFacts) -> list[str]:
    notes = [
        "Recommendations only: nothing was run against or changed in any database.",
        "Migrate like-for-like first, optimize second; each step needs parity + benchmark.",
        "Freshness policy per report (real-time / N minutes / daily) must be signed off by "
        "the client before caching or pre-generating.",
    ]
    for obj in facts.objects:
        for s in obj.smells:
            if s.get("kind") == "time_dependent":
                notes.append(
                    f"{obj.name} is time-dependent {smell_cite(obj, int(s['line'])) or ''}: "
                    f"{s.get('detail') or 'it reads the clock'}. Parity tests need a frozen "
                    "clock and cache keys need the as-of date."
                )
    return notes
