"""Gemini through the gateway route + GenericWorker, with a mocked HTTP client (no key,
no network): provider selection, the API-key path whatever the Vertex settings say, the
skip path, thought signatures kept across a tool loop, and cost from the price table."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

from lma.agents.workers import WorkerUnavailable, make_worker
from lma.agents.workers.base import WorkerResult
from lma.agents.workers.gemini_compat import EXTRA_KEY, SKIP_SIGNATURE, GeminiChatOpenAI
from lma.agents.workers.generic import account, build_chat_model, build_react_graph
from lma.agents.workflow.session import SessionOptions, resolve_workers
from lma.config import Settings
from lma.gateway import pricing, routes
from lma.gateway.routes import (
    GEMINI_OPENAI_BASE_URL,
    PINNED_MODELS,
    RouteUnavailable,
    resolve_route,
    split_model_name,
)

KEYS = {"GEMINI_API_KEY": "test-gemini-key"}


def _settings() -> Settings:
    return Settings(_env_file=None)  # type: ignore[call-arg]


@pytest.fixture
def gemini_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(routes, "lookup_secret", KEYS.get)


@pytest.fixture
def no_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(routes, "lookup_secret", lambda name: None)


def test_provider_selection_and_pinned_model() -> None:
    assert (
        split_model_name("gemini")
        == ("gemini", PINNED_MODELS["gemini"])
        == (
            "gemini",
            "gemini-4-neon",
        )
    )
    assert split_model_name("gemini-4-neon") == ("gemini", "gemini-4-neon")
    assert split_model_name("gemini:gemini-3.8-flash") == ("gemini", "gemini-3.8-flash")
    assert split_model_name("claude-sonnet-5-5")[0] == "anthropic"
    assert pricing.PRICES[PINNED_MODELS["gemini"]].input > 0  # the pinned model has a price


def test_api_key_path_ignores_vertex_settings(
    gemini_key: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # what the local .env holds: Vertex switched on with an empty project
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "true")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "")
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "us-central1")
    r = resolve_route("gemini")
    assert (r.provider, r.model, r.api_style) == ("gemini", "gemini-4-neon", "openai")
    assert r.base_url == GEMINI_OPENAI_BASE_URL and "aiplatform" not in r.base_url
    assert r.api_key.get_secret_value() == "test-gemini-key" and "test-gemini" not in repr(r)


def test_google_api_key_is_the_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(routes, "lookup_secret", {"GOOGLE_API_KEY": "g-key"}.get)
    assert resolve_route("gemini").api_key.get_secret_value() == "g-key"
    monkeypatch.setattr(routes, "lookup_secret", {"GEMINI_API_KEY": "a", "GOOGLE_API_KEY": "b"}.get)
    assert resolve_route("gemini").api_key.get_secret_value() == "a"  # GEMINI_API_KEY first


def test_skip_path_without_a_key(no_keys: None) -> None:
    with pytest.raises(RouteUnavailable, match="GEMINI_API_KEY or GOOGLE_API_KEY"):
        resolve_route("gemini")
    with pytest.raises(WorkerUnavailable, match="GEMINI_API_KEY"):
        make_worker("generic", _settings(), model="gemini")
    # the workflow fails fast, before any node, graph or model call
    with pytest.raises(WorkerUnavailable, match="skipping gemini"):
        resolve_workers(_settings(), SessionOptions(worker="generic", model="gemini"))


def test_chat_model_class_per_provider(gemini_key: None, monkeypatch: pytest.MonkeyPatch) -> None:
    g = build_chat_model(resolve_route("gemini"))
    assert isinstance(g, GeminiChatOpenAI) and g.disable_streaming is True
    assert g.openai_api_base == GEMINI_OPENAI_BASE_URL and g.model_name == "gemini-4-neon"
    monkeypatch.setattr(routes, "lookup_secret", lambda name: "k")
    o = build_chat_model(resolve_route("openai:gpt-5.1"))
    assert type(o) is ChatOpenAI


# ---- a ReAct tool loop against a mocked Gemini endpoint ------------------------------------


def _completion(message: dict[str, Any], finish: str) -> dict[str, Any]:
    return {
        "id": "resp", "object": "chat.completion", "created": 0, "model": "gemini-4-neon",
        "choices": [{"index": 0, "finish_reason": finish, "message": message}],
        "usage": {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100},
    }  # fmt: skip


TOOL_TURN = _completion({
    "role": "assistant", "content": None,
    "tool_calls": [{
        "id": "call_1", "type": "function",
        "function": {"name": "lookup", "arguments": json.dumps({"table": "orders"})},
        "extra_content": {"google": {"thought_signature": "sig-1"}},
    }],
}, "tool_calls")  # fmt: skip
FINAL_TURN = _completion(
    {"role": "assistant", "content": "orders is written by place_order [shop-web/a.php:L1-L2]"},
    "stop",
)


@tool
def lookup(table: str) -> str:
    """Who writes a table."""
    return json.dumps({"results": [{"writer": "place_order", "table": table}]})


def _mock_client(requests: list[httpx.Request]) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=TOOL_TURN if len(requests) == 1 else FINAL_TURN)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def _loop(model: Any) -> list[Any]:
    graph = build_react_graph(model, [lookup], "system prompt")
    out = await graph.ainvoke({"messages": [("user", "who writes orders?")]})
    return list(out["messages"])


async def test_tool_loop_keeps_thought_signatures(gemini_key: None) -> None:
    requests: list[httpx.Request] = []
    model = build_chat_model(resolve_route("gemini"), http_async_client=_mock_client(requests))
    messages = await _loop(model)
    assert len(requests) == 2
    first = requests[0]
    assert str(first.url) == GEMINI_OPENAI_BASE_URL + "chat/completions"
    assert first.headers["authorization"] == "Bearer test-gemini-key"
    body = json.loads(requests[1].content)
    assert body["model"] == "gemini-4-neon" and not body.get("stream")
    assistant = next(m for m in body["messages"] if m["role"] == "assistant")
    assert assistant["tool_calls"][0]["extra_content"] == {"google": {"thought_signature": "sig-1"}}
    assert any(m["role"] == "tool" and "place_order" in m["content"] for m in body["messages"])
    # cost and text, as GenericWorker.run reports them
    res = WorkerResult(text="", backend="generic", model="gemini:gemini-4-neon")
    account(messages, res, "gemini-4-neon")
    assert res.turns == 2 and (res.input_tokens, res.output_tokens) == (2000, 200)
    assert res.cost_usd == pytest.approx((2000 * 3.00 + 200 * 15.00) / 1e6)
    assert res.text.endswith("[shop-web/a.php:L1-L2]")


async def test_negative_control_plain_chatopenai_drops_the_signature() -> None:
    """Without the subclass the second request has no signature: the 400 Gemini 3+ gives."""
    requests: list[httpx.Request] = []
    plain = ChatOpenAI(
        model="gemini-4-neon", api_key="k", base_url=GEMINI_OPENAI_BASE_URL,  # type: ignore[arg-type]
        http_async_client=_mock_client(requests),
    )  # fmt: skip
    await _loop(plain)
    body = json.loads(requests[1].content)
    assistant = next(m for m in body["messages"] if m["role"] == "assistant")
    assert "extra_content" not in assistant["tool_calls"][0]


def test_history_without_signature_gets_the_placeholder() -> None:
    model = GeminiChatOpenAI(model="gemini-4-neon", api_key="k", base_url=GEMINI_OPENAI_BASE_URL)  # type: ignore[arg-type]
    calls = [{"name": "lookup", "args": {"table": "t"}, "id": "c1"},
             {"name": "lookup", "args": {"table": "u"}, "id": "c2"}]  # fmt: skip
    msgs = [
        HumanMessage("q"),
        AIMessage("", tool_calls=calls),  # e.g. a turn written by another model
        ToolMessage("r1", tool_call_id="c1"), ToolMessage("r2", tool_call_id="c2"),
        AIMessage("", tool_calls=[{"name": "lookup", "args": {}, "id": "c3"}],
                  additional_kwargs={EXTRA_KEY: {"c3": {"google": {"thought_signature": "s3"}}}}),
        ToolMessage("r3", tool_call_id="c3"),
    ]  # fmt: skip
    payload = model._get_request_payload(msgs)
    ai = [m for m in payload["messages"] if m["role"] == "assistant"]
    assert ai[0]["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == SKIP_SIGNATURE
    assert "extra_content" not in ai[0]["tool_calls"][1]  # only the first call of a step
    assert ai[1]["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "s3"
    assert EXTRA_KEY not in json.dumps(payload)  # the bookkeeping key never goes on the wire


def test_unknown_model_costs_zero_with_a_warning() -> None:
    from structlog.testing import capture_logs

    res = WorkerResult(text="", backend="generic", model="x")
    with capture_logs() as logs:
        account([AIMessage("hi", usage_metadata={"input_tokens": 10, "output_tokens": 5,
                                                 "total_tokens": 15})], res, "mystery")  # fmt: skip
    assert res.cost_usd == 0.0 and res.text == "hi" and res.input_tokens == 10
    assert logs[0]["event"] == "no_price" and logs[0]["model"] == "mystery"


def test_provider_errors_are_retried_and_reported_by_their_root(gemini_key: None) -> None:
    from lma.agents.workers.generic import MODEL_RETRIES
    from lma.cli import _root_error

    assert build_chat_model(routes.resolve_route("gemini")).max_retries == MODEL_RETRIES > 2  # type: ignore[attr-defined]
    nested = ExceptionGroup("tg", [ExceptionGroup("tg", [RuntimeError("Error code: 503\nbody")])])
    assert _root_error(nested) == "RuntimeError: Error code: 503"
