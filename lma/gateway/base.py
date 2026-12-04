"""Provider-neutral gateway types."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

ToolHandler = Callable[[str, dict[str, Any]], Awaitable[str]]


class GatewayError(RuntimeError):
    """Configuration or provider failure, with a message safe to show to the user."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class Usage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: float = 0.0


@dataclass
class Budget:
    max_cost_usd: float
    spent_usd: float = 0.0

    def charge(self, usd: float) -> None:
        self.spent_usd += usd

    @property
    def exceeded(self) -> bool:
        return self.spent_usd >= self.max_cost_usd


@dataclass
class LoopResult:
    text: str
    stop_reason: str  # end_turn | refusal | max_turns | budget_exceeded | max_tokens
    model: str
    turns: int
    usage: Usage
    tool_calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    redactions: int = 0
    request_ids: list[str] = field(default_factory=list)


class Provider(Protocol):
    name: str

    async def run_tool_loop(
        self,
        *,
        model: str,
        system: str,
        prompt: str,
        tools: list[ToolSpec],
        handler: ToolHandler,
        max_turns: int,
        effort: str,
        budget: Budget,
    ) -> LoopResult: ...
