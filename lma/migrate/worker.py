"""The fix-worker interface: one agent session that edits a unit until it builds / passes.

Backends: ClaudeFixWorker (Claude Agent SDK, lma/agents/workers/claude_fix.py) and
ScriptedFixWorker (deterministic edits, for tests and replay). Both get the same
UnitTools; the loop (lma/migrate/loop.py) owns retries, caps and the final verdict.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from lma.migrate.tools import UnitTools


@dataclass
class FixTask:
    project: str
    unit_name: str
    unit_path: str
    kind: str
    goal: str  # "build" | "tests"
    attempt: int
    context: dict[str, Any] = field(default_factory=dict)  # errors, failures, rules, memory
    max_turns: int = 60
    budget_usd: float = 3.0


@dataclass
class FixResult:
    summary: str = ""
    turns: int = 0
    tool_calls: int = 0
    cost_usd: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    error: str | None = None
    model: str = ""
    skills: list[str] = field(default_factory=list)  # skills the agent loaded (lma/skills)


class FixWorker(Protocol):
    backend: str
    model: str

    async def fix(self, task: FixTask, tools: Any) -> FixResult: ...


Edit = Callable[[UnitTools, FixTask], Awaitable[None] | None]


class ScriptedFixWorker:
    """Applies given edits through the same tools (no model). For tests and replays."""

    backend = "scripted"
    model = "none"

    def __init__(self, edits: dict[str, list[tuple[str, dict[str, Any]]]]) -> None:
        # unit name -> [(tool, args), ...]; applied on the first attempt only
        self.edits = edits
        self.calls: list[FixTask] = []

    async def fix(self, task: FixTask, tools: UnitTools) -> FixResult:
        self.calls.append(task)
        steps = self.edits.get(task.unit_name, []) if task.attempt == 1 else []
        errors = []
        for tool, args in steps:
            res = tools.call(tool, args)
            if res.get("error"):
                errors.append(res["error"])
        return FixResult(
            summary=f"scripted: {len(steps)} edit(s)",
            tool_calls=len(steps),
            error="; ".join(errors) or None,
            model=self.model,
        )
