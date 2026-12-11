"""Run trace -> OpenTelemetry spans (OTLP/JSON). No network."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from lma.agents.otlp import ERROR, OK, export_file, read_trace, to_otlp

EVIDENCE = Path(__file__).parents[2] / "docs" / "evidence"


def _spans(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return list(payload["resourceSpans"][0]["scopeSpans"][0]["spans"])


def _attr(span: dict[str, Any], key: str) -> Any:
    for a in span["attributes"]:
        if a["key"] == key:
            return next(iter(a["value"].values()))
    return None


def test_demo_run_becomes_one_well_formed_trace() -> None:
    path = EVIDENCE / "make-demo-run.jsonl"
    events = read_trace(path)
    spans = _spans(export_file(path))
    by_id = {s["spanId"]: s for s in spans}
    assert len(by_id) == len(spans) and len({s["traceId"] for s in spans}) == 1
    assert all(len(s["traceId"]) == 32 and len(s["spanId"]) == 16 for s in spans)
    roots = [s for s in spans if "parentSpanId" not in s]
    assert len(roots) == 1 and roots[0]["name"] == "lma run"
    count = lambda kind: sum(1 for e in events if e["event"] == kind)  # noqa: E731
    assert sum(s["name"].startswith("question ") for s in spans) == count("question")
    assert sum(s["name"].startswith("tool ") for s in spans) == count("tool_call")
    assert len(spans) == 1 + count("question") + count("node_start") + count("tool_call")
    for s in spans:
        assert int(s["endTimeUnixNano"]) >= int(s["startTimeUnixNano"])
        if "parentSpanId" in s:
            parent = by_id[s["parentSpanId"]]  # every parent exists
            if s["name"].startswith("tool "):
                assert _attr(parent, "lma.node") == "answerer"
    tool = next(s for s in spans if s["name"].startswith("tool "))
    assert _attr(tool, "gen_ai.tool.name") and tool["kind"] == 3
    checks = [e for s in spans for e in s["events"] if e["name"] == "citation_check"]
    assert len(checks) == count("citation_check")
    q = next(s for s in spans if s["name"] == "question 1")
    assert _attr(q, "lma.accepted") is True and _attr(q, "lma.answer.chars") not in (None, "0")
    assert export_file(path) == export_file(path)  # ids are derived, not random


def test_failures_caps_and_secrets() -> None:
    path = EVIDENCE / "harness" / "ask-cost-cap-0.03.jsonl"
    spans = _spans(export_file(path))
    q = next(s for s in spans if s["name"].startswith("question"))
    assert q["status"]["code"] == ERROR and _attr(q, "lma.accepted") is False
    answerer = next(s for s in spans if s["name"] == "answerer")
    assert "worker_stopped" in [e["name"] for e in answerer["events"]]
    assert all(a["key"] != "answer" for s in spans for a in s["attributes"])

    events = [
        {"ts": "2026-12-11T10:00:00.000+00:00", "event": "run_start", "project": "p"},
        {"ts": "2026-12-11T10:00:00.100+00:00", "event": "question", "index": 1,
         "question": "is password = 'hunter2secret' used?"},
        {"ts": "2026-12-11T10:00:00.200+00:00", "event": "node_start", "node": "answerer"},
        {"ts": "2026-12-11T10:00:01.200+00:00", "event": "tool_call", "tool": "search_code",
         "args": {"query": "x"}, "latency_ms": 250.0, "error": "loop: identical call blocked"},
    ]  # fmt: skip
    spans = _spans(to_otlp(events, "run-1"))
    assert "hunter2secret" not in json.dumps(spans) and "[REDACTED:" in json.dumps(spans)
    tool = next(s for s in spans if s["name"] == "tool search_code")
    assert tool["status"]["code"] == ERROR
    assert int(tool["endTimeUnixNano"]) - int(tool["startTimeUnixNano"]) == 250_000_000
    unfinished = next(s for s in spans if s["name"] == "answerer")  # the run stopped half way
    assert unfinished["status"]["code"] == ERROR
    assert next(s for s in spans if s["name"] == "lma run")["status"]["code"] == OK
