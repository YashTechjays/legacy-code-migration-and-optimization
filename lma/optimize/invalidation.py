"""Event-based invalidation check, from the graph, without Docker.

For every table a cached report reads (graph READS chain, ladder.report_tables) and one
table no report reads: fill the generated cache (lma/optimize/runtime/report_cache.py, the
same code the migrated app gets) with an entry per report and scope, apply a write to the
table, and compare the entries that became unreachable with what the graph says. A write to
T must drop exactly the entries of the reports that read T and keep every other entry.

The live proof through the outbox triggers on the sandbox is in lma/optimize/serving.py;
this check covers every report of the project, including reports that read different
tables (the demo's two reports share theirs)."""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping
from functools import partial
from typing import Any

from lma.optimize.runtime.report_cache import ReportCache, Scope, Sealer

SCOPES = (Scope("tenant-a", "finance", "alice"), Scope("tenant-b", "finance", "alice"))
AS_OF = 1_796_040_000


class _KV:
    """In-memory stand-in for Redis (get / set / incr / delete / rpush / lpop)."""

    def __init__(self) -> None:
        self.d: dict[str, Any] = {}

    def get(self, name: str) -> Any:
        return self.d.get(name)

    def set(self, name: str, value: Any, ex: int | None = None) -> None:
        self.d[name] = value

    def incr(self, name: str) -> int:
        self.d[name] = int(self.d.get(name) or 0) + 1
        return int(self.d[name])

    def delete(self, *names: str) -> int:
        return sum(self.d.pop(n, None) is not None for n in names)

    def rpush(self, name: str, *values: Any) -> int:
        self.d.setdefault(name, []).extend(values)
        return len(self.d[name])

    def lpop(self, name: str) -> Any:
        q = self.d.get(name) or []
        return q.pop(0) if q else None


def invalidation_matrix(
    graph_reads: Mapping[str, Iterable[str]],
    all_tables: Iterable[str] = (),
    *,
    cache_reads: Mapping[str, Iterable[str]] | None = None,
) -> dict[str, Any]:
    """`graph_reads` is the truth (report -> tables, from the graph). `cache_reads` is the
    map the cache is built with (default: the same; a different map is the negative
    control). Returns one row per table written and `ok`."""
    truth = {r: sorted(set(ts)) for r, ts in graph_reads.items()}
    built = truth if cache_reads is None else {r: sorted(set(ts)) for r, ts in cache_reads.items()}
    read_any = sorted({t for ts in truth.values() for t in ts})
    unrelated = [t for t in sorted(set(all_tables)) if t not in read_any][:1]
    kv = _KV()
    cache = ReportCache(kv, Sealer(os.urandom(32)), os.urandom(32), built, ttl_s=300)
    entries = [(rep, s) for rep in sorted(built) for s in SCOPES]

    def fill() -> None:
        for rep, s in entries:
            cache.get_or_compute(rep, {}, s, AS_OF, partial(dict, report=rep))

    def present() -> dict[tuple[str, str], bool]:
        return {
            (rep, s.tenant): kv.get(cache.key(rep, {}, s, AS_OF, cache.generation(rep))) is not None
            for rep, s in entries
        }

    rows = []
    for t in [*unrelated, *read_any]:
        fill()
        before = present()
        hit = cache.on_write(t)
        after = present()
        dropped = sorted({k[0] for k, v in before.items() if v and not after[k]})
        kept = sorted({k[0] for k, v in before.items() if v and after[k]})
        expected = sorted(r for r, ts in truth.items() if t in ts)
        split = sorted(set(dropped) & set(kept))  # one scope dropped, another kept
        ok = dropped == expected and not split and set(kept) == set(built) - set(expected)
        rows.append(
            {
                "table": t,
                "kind": "unrelated table" if t in unrelated else "table a report reads",
                "expected_reports": expected,
                "invalidated_reports": sorted(hit),
                "entries_dropped_for": dropped,
                "entries_kept_for": kept,
                "ok": ok,
            }
        )
    missing = sorted(set(truth) - set(built))
    return {
        "reports": truth,
        "rows": rows,
        "reports_without_cache_map": missing,
        "ok": bool(rows) and all(r["ok"] for r in rows) and not missing,
    }
