"""Gateway tool loop against a scripted fake client: no network, no API key."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

from lma.gateway.anthropic_provider import FALLBACK_BETA, AnthropicProvider
from lma.gateway.base import Budget, ToolSpec


def block(type_: str, **kw: Any) -> SimpleNamespace:
    return SimpleNamespace(type=type_, **kw)


def response(stop: str, content: list[SimpleNamespace], tin: int = 100, tout: int = 50) -> Any:
    usage = SimpleNamespace(
        input_tokens=tin,
        output_tokens=tout,
        cache_read_input_tokens=0,
        cache_creation_input_tokens=0,
    )
    return SimpleNamespace(
        stop_reason=stop, content=content, usage=usage, model="claude-opus-5-5", _request_id="req_1"
    )


@dataclass
class FakeMessages:
    script: list[Any]
    calls: list[dict[str, Any]] = field(default_factory=list)

    async def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self.script.pop(0)


def fake_client(script: list[Any]) -> tuple[Any, FakeMessages]:
    msgs = FakeMessages(script)
    return SimpleNamespace(beta=SimpleNamespace(messages=msgs)), msgs


TOOLS = [ToolSpec("search_code", "search", {"type": "object", "properties": {}})]


async def test_tool_round_trip_redacts_and_costs() -> None:
    client, msgs = fake_client(
        [
            response(
                "tool_use", [block("tool_use", id="t1", name="search_code", input={"query": "x"})]
            ),
            response("end_turn", [block("text", text="Answer [r/a.php:L1-L2]")]),
        ]
    )
    seen: list[tuple[str, dict[str, Any]]] = []

    async def handler(name: str, args: dict[str, Any]) -> str:
        seen.append((name, args))
        return "mysql_connect('h', 'u', 'TopSecret99')"

    provider = AnthropicProvider(client, refusal_fallback="default")
    res = await provider.run_tool_loop(
        model="claude-opus-5-5", system="sys", prompt="q", tools=TOOLS, handler=handler,
        max_turns=5, effort="high", budget=Budget(1.0),
    )  # fmt: skip
    assert res.text == "Answer [r/a.php:L1-L2]"
    assert res.stop_reason == "end_turn"
    assert seen == [("search_code", {"query": "x"})]
    tool_msg = msgs.calls[1]["messages"][2]["content"][0]
    assert "TopSecret99" not in tool_msg["content"] and res.redactions == 1
    assert msgs.calls[0]["betas"] == [FALLBACK_BETA] and msgs.calls[0]["fallbacks"] == "default"
    assert msgs.calls[0]["output_config"] == {"effort": "high"}
    assert res.usage.calls == 2 and res.usage.cost_usd > 0


async def test_tool_errors_go_back_to_model() -> None:
    client, msgs = fake_client(
        [
            response("tool_use", [block("tool_use", id="t1", name="search_code", input={})]),
            response("end_turn", [block("text", text="done")]),
        ]
    )

    async def handler(name: str, args: dict[str, Any]) -> str:
        raise KeyError("query")

    res = await AnthropicProvider(client, None).run_tool_loop(
        model="m", system="s", prompt="q", tools=TOOLS, handler=handler,
        max_turns=5, effort="low", budget=Budget(1.0),
    )  # fmt: skip
    result = msgs.calls[1]["messages"][2]["content"][0]
    assert result["is_error"] is True and "KeyError" in result["content"]
    assert "betas" not in msgs.calls[0]
    assert res.text == "done"


async def test_budget_forces_final_answer_without_tools() -> None:
    use = [block("tool_use", id="t1", name="search_code", input={"query": "x"})]
    client, msgs = fake_client(
        [
            response("tool_use", use, tin=1_000_000, tout=0),  # costs $4 > $0.5 budget
            response("end_turn", [block("text", text="partial")]),
        ]
    )

    async def handler(name: str, args: dict[str, Any]) -> str:
        return "{}"

    res = await AnthropicProvider(client, None).run_tool_loop(
        model="claude-opus-5-5", system="s", prompt="q", tools=TOOLS, handler=handler,
        max_turns=5, effort="high", budget=Budget(0.5),
    )  # fmt: skip
    assert msgs.calls[1]["tool_choice"] == {"type": "none"}
    assert res.stop_reason == "budget_exceeded" and res.text == "partial"


async def test_refusal_is_reported() -> None:
    client, _ = fake_client([response("refusal", [block("text", text="")])])

    async def handler(name: str, args: dict[str, Any]) -> str:
        return "{}"

    res = await AnthropicProvider(client, None).run_tool_loop(
        model="m", system="s", prompt="q", tools=TOOLS, handler=handler,
        max_turns=3, effort="high", budget=Budget(1.0),
    )  # fmt: skip
    assert res.stop_reason == "refusal"
