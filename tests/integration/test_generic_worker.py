"""GenericWorker end to end against the real lma MCP server (stdio) and Neo4j, with a
scripted chat model so no provider key is needed. Needs `make up` + demo ingested."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage

from lma.agents.workers import generic as generic_mod
from lma.agents.workers import make_worker
from lma.agents.workers.base import WorkerTask
from lma.agents.workers.generic import GenericWorker
from lma.config import Settings
from lma.gateway import routes
from lma.gateway.routes import ModelRoute

pytestmark = pytest.mark.integration


class ScriptedModel(FakeMessagesListChatModel):
    def bind_tools(self, tools: Any, **kwargs: Any) -> ScriptedModel:  # type: ignore[override]
        return self


async def test_generic_worker_uses_the_same_mcp_tools() -> None:
    model = ScriptedModel(responses=[
        AIMessage(content="", tool_calls=[
            {"name": "find_db_usage", "args": {"table": "orders"}, "id": "c1"}]),
        AIMessage(content="place_order writes orders [shop-web/checkout.php:L12-L12]"),
    ])  # fmt: skip
    seen: list[dict[str, Any]] = []
    w = GenericWorker("fake:scripted", chat_model=model)
    res = await w.run(WorkerTask(project="demo", system_prompt="s", prompt="q"), seen.append)
    assert res.text.endswith("[shop-web/checkout.php:L12-L12]")
    assert [c["tool"] for c in res.tool_calls] == ["find_db_usage"] and seen == res.tool_calls
    assert res.tool_calls[0]["latency_ms"] is not None and res.tool_calls[0]["error"] is None
    assert {"repo": "shop-web", "path": "checkout.php", "line_start": 12, "line_end": 12} in (
        res.evidence
    )


def _turn(message: dict[str, Any], finish: str) -> dict[str, Any]:
    usage = {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100}
    return {"id": "r", "object": "chat.completion", "created": 0, "model": "gemini-4-neon",
            "choices": [{"index": 0, "finish_reason": finish, "message": message}],
            "usage": usage}  # fmt: skip


async def test_gemini_route_end_to_end_with_a_mocked_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`--worker generic --model gemini`: route -> GeminiChatOpenAI -> real MCP tools, with
    Google's endpoint replaced by a mock (no key, no network). The second model call must
    carry the thought signature of the first, and the run must be costed."""
    replies = [
        _turn({"role": "assistant", "content": None, "tool_calls": [{
            "id": "c1", "type": "function",
            "function": {"name": "find_db_usage", "arguments": json.dumps({"table": "orders"})},
            "extra_content": {"google": {"thought_signature": "sig-xyz"}}}]}, "tool_calls"),
        _turn({"role": "assistant",
               "content": "place_order writes orders [shop-web/checkout.php:L12-L12]"}, "stop"),
    ]  # fmt: skip
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=replies[len(seen) - 1])

    real_build = generic_mod.build_chat_model

    def build(route: ModelRoute) -> BaseChatModel:
        mock = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        return real_build(route, http_async_client=mock)

    monkeypatch.setattr(routes, "lookup_secret", {"GEMINI_API_KEY": "test-key"}.get)
    monkeypatch.setattr(generic_mod, "build_chat_model", build)
    w = make_worker("generic", Settings(_env_file=None), model="gemini")  # type: ignore[call-arg]
    res = await w.run(WorkerTask(project="demo", system_prompt="s", prompt="q"))
    assert res.model == "gemini:gemini-4-neon" and len(seen) == 2
    assert seen[0].url.host == "generativelanguage.googleapis.com"
    assert [c["tool"] for c in res.tool_calls] == ["find_db_usage"] and res.evidence
    body = json.loads(seen[1].content)
    ai = next(m for m in body["messages"] if m["role"] == "assistant")
    assert ai["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "sig-xyz"
    assert res.cost_usd > 0 and res.text.endswith("[shop-web/checkout.php:L12-L12]")
