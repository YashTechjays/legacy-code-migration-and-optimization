"""Report registry (.ini) and query statistics (.json) adapters: optimization-track inputs.

- report_registry.ini / reports.ini: one [section] per report with `entry` = the script
  that serves it (repo-relative) and an optional title/audience.
- *query_stats*.json: per-statement stats shaped like MySQL performance_schema digests
  (also fits SQL Server Query Store / pg_stat_statements exports after mapping):
  {"source", "window", "statements": [{object, report?, digest_text, calls, avg_ms,
  p95_ms, rows_examined_avg, rows_sent_avg}]}.
"""

from __future__ import annotations

import configparser
import json
import re
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ReportDef:
    name: str
    title: str
    entry: str
    line: int
    extra: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class QueryStat:
    object: str
    report: str | None
    calls: int
    avg_ms: float
    p95_ms: float | None
    rows_examined_avg: int | None
    rows_sent_avg: int | None
    digest_text: str
    line: int


def parse_report_registry(text: str) -> list[ReportDef]:
    cp = configparser.ConfigParser(interpolation=None)
    cp.read_string(text)
    lines = {m.group(1): text.count("\n", 0, m.start()) + 1
             for m in re.finditer(r"^[ \t]*\[([^\]]+)\]", text, re.MULTILINE)}  # fmt: skip
    out = []
    for name in cp.sections():
        sec = {k: v.strip().strip('"') for k, v in cp.items(name)}
        if "entry" not in sec:
            continue
        out.append(ReportDef(name=name, title=sec.pop("title", name), entry=sec.pop("entry"),
                             line=lines.get(name, 1), extra=sec))  # fmt: skip
    return out


def parse_query_stats(text: str) -> tuple[dict[str, Any], list[QueryStat]]:
    data = json.loads(text)
    meta = {k: data.get(k) for k in ("source", "window")}
    out = []
    for st in data.get("statements", []):
        obj = str(st["object"])
        m = re.search(rf'"object"\s*:\s*"{re.escape(obj)}"', text)
        line = text.count("\n", 0, m.start()) + 1 if m else 1
        out.append(QueryStat(
            object=obj, report=st.get("report"), calls=int(st.get("calls", 0)),
            avg_ms=float(st.get("avg_ms", 0.0)),
            p95_ms=float(st["p95_ms"]) if st.get("p95_ms") is not None else None,
            rows_examined_avg=st.get("rows_examined_avg"), rows_sent_avg=st.get("rows_sent_avg"),
            digest_text=str(st.get("digest_text", "")), line=line,
        ))  # fmt: skip
    return meta, out
