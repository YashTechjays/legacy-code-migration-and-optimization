"""Export a run trace (runs/<id>.jsonl) as OpenTelemetry spans, in OTLP/JSON.

The JSONL trace stays the source of truth (append-only, local, readable with jq). This
module turns one into the standard trace format, so a run can be opened in any tool that
takes OTLP over HTTP (Jaeger, Tempo, an OpenTelemetry Collector, a vendor backend):

    run                                  one trace per run
      question 1                         question -> answer
        planner / cartographer / ...     node_start -> node_end
          tool search_code               one span per tool call (end = event time,
                                         start = end - latency)
        (events on the spans: route, citation_check, approval, memory_recall,
         memory_saved, worker_stopped)

No OpenTelemetry SDK is needed: the payload is built by hand and posted with httpx. Ids are
derived from the run id, so exporting a trace twice gives the same spans. What leaves the
machine: names, timings, counts, costs, tool arguments and the question, all redacted
again here. Answer text and tool results are NOT exported (they can hold client code).
Framework-free.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from lma.gateway.redact import redact

SCOPE = "lma.agents.trace"
INTERNAL, CLIENT = 1, 3
OK, ERROR = 1, 2
MAX_ATTR_CHARS = 2000
# events that become span events on the innermost open span
POINT_EVENTS = (
    "route", "citation_check", "approval_requested", "approval", "memory_recall",
    "memory_saved", "worker_stopped", "skipped", "error",
)  # fmt: skip


def _nanos(ts: str) -> int:
    return int(datetime.fromisoformat(ts).timestamp() * 1_000_000_000)


def _id(seed: str, n: int) -> str:
    return hashlib.sha256(seed.encode()).hexdigest()[:n]


def _value(v: Any) -> dict[str, Any]:
    if isinstance(v, bool):
        return {"boolValue": v}
    if isinstance(v, int):
        return {"intValue": str(v)}
    if isinstance(v, float):
        return {"doubleValue": v}
    text = v if isinstance(v, str) else json.dumps(v, default=str, ensure_ascii=False)
    return {"stringValue": redact(text).text[:MAX_ATTR_CHARS]}


def _attrs(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"key": k, "value": _value(v)} for k, v in data.items() if v is not None]


class _Builder:
    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self.trace_id = _id(f"trace|{run_id}", 32)
        self.spans: list[dict[str, Any]] = []
        self.n = 0

    def open(
        self, name: str, start: int, parent: dict[str, Any] | None,
        attrs: dict[str, Any], kind: int = INTERNAL,
    ) -> dict[str, Any]:  # fmt: skip
        self.n += 1
        span: dict[str, Any] = {
            "traceId": self.trace_id,
            "spanId": _id(f"span|{self.run_id}|{self.n}|{name}", 16),
            "name": name,
            "kind": kind,
            "startTimeUnixNano": str(start),
            "endTimeUnixNano": str(start),
            "attributes": _attrs(attrs),
            "events": [],
            "status": {"code": OK},
        }
        if parent is not None:
            span["parentSpanId"] = parent["spanId"]
        self.spans.append(span)
        return span

    @staticmethod
    def close(span: dict[str, Any], end: int, attrs: dict[str, Any] | None = None) -> None:
        span["endTimeUnixNano"] = str(max(end, int(span["startTimeUnixNano"])))
        span["attributes"] += _attrs(attrs or {})

    @staticmethod
    def event(span: dict[str, Any], name: str, at: int, attrs: dict[str, Any]) -> None:
        span["events"].append({"name": name, "timeUnixNano": str(at), "attributes": _attrs(attrs)})


def to_otlp(events: list[dict[str, Any]], run_id: str, service: str = "lma") -> dict[str, Any]:
    """An OTLP ExportTraceServiceRequest (JSON form) for one run's events."""
    if not events:
        raise ValueError("empty trace")
    b = _Builder(run_id)
    first, last = _nanos(events[0]["ts"]), _nanos(events[-1]["ts"])
    start = next((e for e in events if e["event"] == "run_start"), {})
    run = b.open("lma run", first, None, {
        "lma.run_id": run_id, "lma.project": start.get("project"),
        "lma.checkpointer": start.get("checkpointer"),
        "lma.max_cost_usd_per_question": start.get("max_cost_usd_per_question"),
        "lma.nodes": start.get("nodes"),
    })  # fmt: skip
    question: dict[str, Any] | None = None
    node: dict[str, Any] | None = None
    for e in events:
        at, kind = _nanos(e["ts"]), e["event"]
        body = {k: v for k, v in e.items() if k not in ("ts", "event")}
        if kind == "question":
            question = b.open(f"question {e.get('index')}", at, run, {
                "lma.question.index": e.get("index"),
                "lma.question": e.get("question")})  # fmt: skip
        elif kind == "node_start":
            node = b.open(str(e.get("node")), at, question or run, {
                "lma.node": e.get("node"), "lma.worker": e.get("worker"),
                "lma.attempt": e.get("attempt")})  # fmt: skip
        elif kind == "node_end" and node is not None:
            b.close(node, at, {"lma.summary": e.get("summary")})
            node = None
        elif kind == "tool_call":
            ms = float(e.get("latency_ms") or 0.0)
            parent = node or question or run
            span = b.open(f"tool {e.get('tool')}", at - int(ms * 1_000_000), parent,
                          {
                "gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": e.get("tool"),
                "lma.tool.args": e.get("args"), "lma.tool.result_chars": e.get("result_chars"),
                "lma.tool.evidence_spans": e.get("evidence"),
                "lma.tool.redactions": e.get("redactions"), "lma.worker": e.get("worker")},
                          CLIENT)  # fmt: skip
            b.close(span, at)
            if e.get("error"):
                span["status"] = {"code": ERROR, "message": str(e["error"])}
        elif kind == "answer" and question is not None:
            cites = e.get("citations") or {}
            b.close(question, at, {
                "lma.accepted": e.get("accepted"), "lma.attempts": e.get("attempts"),
                "lma.path": e.get("path"), "lma.answer.chars": len(str(e.get("answer") or "")),
                "lma.citations.total": cites.get("total"),
                "lma.citations.valid": cites.get("valid"),
                "lma.prompt_version": cites.get("prompt_version"),
                "gen_ai.usage.input_tokens": e.get("input_tokens"),
                "gen_ai.usage.output_tokens": e.get("output_tokens"),
                "lma.usage.cache_read_tokens": e.get("cache_read_tokens"),
                "lma.usage.cache_write_tokens": e.get("cache_write_tokens"),
                "lma.cost_usd": e.get("cost_usd"), "lma.tool_calls": e.get("tool_calls"),
                "lma.turns": e.get("turns"), "lma.models": e.get("models"),
                "lma.skills_loaded": e.get("skills_loaded"),
                "lma.memory_lines": e.get("memory_lines"),
                "lma.loops_blocked": e.get("loops_blocked"),
                "lma.stopped": e.get("stopped")})  # fmt: skip
            if e.get("accepted") is False:
                question["status"] = {"code": ERROR, "message": "answer not accepted"}
            question = None
        elif kind in POINT_EVENTS:
            b.event(node or question or run, kind, at,
                    {f"lma.{k}": v for k, v in body.items()})  # fmt: skip
        elif kind not in ("run_start", "run_end"):
            b.event(run, kind, at, {f"lma.{k}": v for k, v in body.items()
                                      if k not in ("answer",)})  # fmt: skip
    for open_span in (node, question):  # a run that stopped half way
        if open_span is not None:
            b.close(open_span, last)
            open_span["status"] = {"code": ERROR, "message": "run ended before this finished"}
    end = next((e for e in events if e["event"] == "run_end"), {})
    b.close(run, last, {"lma.questions": end.get("questions"),
                          "lma.accepted": end.get("accepted")})  # fmt: skip
    resource = _attrs({"service.name": service, "lma.project": start.get("project")})
    scope_spans = [{"scope": {"name": SCOPE}, "spans": b.spans}]
    return {"resourceSpans": [{"resource": {"attributes": resource}, "scopeSpans": scope_spans}]}


def read_trace(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def export_file(path: Path, service: str = "lma") -> dict[str, Any]:
    return to_otlp(read_trace(path), path.stem, service)


def post(payload: dict[str, Any], endpoint: str, timeout_s: float = 10.0) -> int:
    """POST to an OTLP/HTTP endpoint (`http://host:4318`); returns the HTTP status."""
    import httpx

    url = endpoint.rstrip("/")
    if not url.endswith("/v1/traces"):
        url += "/v1/traces"
    r = httpx.post(url, json=payload, timeout=timeout_s)
    r.raise_for_status()
    return r.status_code
