"""One interface for every worker backend (Claude Agent SDK, LangGraph ReAct, ...).

A worker gets a system prompt + task prompt, talks to the lma MCP server (the same tools
for every backend), and returns text plus what it did: tool calls, evidence spans the
tools returned, token usage, time.
"""

from __future__ import annotations

import contextlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from lma.agents.citations import iter_evidence

ToolCallback = Callable[[dict[str, Any]], object]
REDACTION_MARK = "[REDACTED:"
# Loop detection: the same tool with the same arguments may run this often in one worker
# run (one repeat is allowed: a result can be worth a second look). The next identical call
# is not executed; the model gets LOOP_NOTICE instead and the trace records the event.
MAX_IDENTICAL_CALLS = 2
LOOP_ERROR = "loop: identical call blocked"
LOOP_NOTICE = (
    "[LMA notice: this exact tool call was already made {n} times in this run and returned "
    "the same result. It was not run again. Use the earlier result, try a different tool or "
    "different arguments, or write the answer and mark what you could not establish as "
    '"unknown".]'
)
# Below this much budget left, a worker run is not started (it could not finish a turn).
MIN_BUDGET_USD = 0.02


class WorkerUnavailable(Exception):
    """This backend cannot run here (missing key, model server down): skip, don't crash."""


@dataclass
class WorkerTask:
    project: str
    system_prompt: str
    prompt: str
    max_turns: int = 12
    node: str = ""
    budget_usd: float | None = None  # USD cap for this worker run; None = no cap


@dataclass
class WorkerResult:
    text: str
    backend: str
    model: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: float = 0.0
    turns: int = 0
    seconds: float = 0.0
    stop_reason: str = "end_turn"  # end_turn | budget_exceeded | max_turns

    @property
    def total_tokens(self) -> int:
        return (self.input_tokens + self.output_tokens + self.cache_read_tokens
                + self.cache_write_tokens)  # fmt: skip


class Worker(Protocol):
    backend: str
    model: str

    async def run(self, task: WorkerTask, on_tool: ToolCallback | None = None) -> WorkerResult: ...


def tool_result_text(content: Any) -> str:
    """Text of an MCP tool result in any of the shapes clients hand back."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        if "content" in content:
            return tool_result_text(content["content"])
        if content.get("type") == "text":
            return str(content.get("text", ""))
        return json.dumps(content, default=str)
    if isinstance(content, list | tuple):
        return "\n".join(tool_result_text(c) for c in content)
    text = getattr(content, "text", None)
    return str(text) if text is not None else str(content)


class ToolRecorder:
    """Shared bookkeeping: one record per tool call, evidence harvested from the result."""

    def __init__(self, on_tool: ToolCallback | None) -> None:
        self.on_tool = on_tool
        self.calls: list[dict[str, Any]] = []
        self.evidence: list[dict[str, Any]] = []
        self.started: dict[str, float] = {}
        self.seen: dict[str, int] = {}

    def is_loop(self, tool: str, args: dict[str, Any]) -> int:
        """Count this call; returns how often it was already made when it is over the limit
        (the caller then blocks it), else 0."""
        key = tool.removeprefix("mcp__lma__") + "|" + json.dumps(args, sort_keys=True, default=str)
        before = self.seen.get(key, 0)
        self.seen[key] = before + 1
        return before if before >= MAX_IDENTICAL_CALLS else 0

    def start(self, call_id: str) -> None:
        self.started[call_id] = time.perf_counter()

    def elapsed_ms(self, call_id: str) -> float | None:
        t0 = self.started.pop(call_id, None)
        return None if t0 is None else round((time.perf_counter() - t0) * 1000, 1)

    def record(
        self, tool: str, args: dict[str, Any], text: str, latency_ms: float | None,
        error: str | None = None,
    ) -> dict[str, Any]:  # fmt: skip
        spans: list[dict[str, Any]] = []
        with contextlib.suppress(json.JSONDecodeError, TypeError):
            spans = list(iter_evidence(json.loads(text)))
        self.evidence.extend(spans)
        call = {
            "tool": tool.removeprefix("mcp__lma__"), "args": args, "result_chars": len(text),
            "latency_ms": latency_ms, "evidence": len(spans),
            "redactions": text.count(REDACTION_MARK), "error": error,
        }  # fmt: skip
        self.calls.append(call)
        if self.on_tool is not None:
            self.on_tool(call)
        return call
