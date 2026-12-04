"""Worker backends: shared bookkeeping, model routes, Claude SDK options (no model calls)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from lma.agents.workers import WorkerUnavailable, make_worker
from lma.agents.workers.base import ToolRecorder, WorkerTask, tool_result_text
from lma.agents.workers.claude_sdk import DENY_REASON, ClaudeSDKWorker, tool_ids
from lma.config import Settings
from lma.gateway import routes
from lma.gateway.base import GatewayError
from lma.gateway.routes import RouteUnavailable, resolve_route, split_model_name


def _settings(**kw: Any) -> Settings:
    return Settings(_env_file=None, **kw)  # type: ignore[call-arg]


def test_tool_recorder_harvests_evidence_and_counts_redactions() -> None:
    seen: list[dict[str, Any]] = []
    rec = ToolRecorder(seen.append)
    hit = {"repo": "r", "path": "a.php", "line_start": 3, "line_end": 4}
    text = json.dumps({"results": [{**hit, "text": "x = '[REDACTED:secret]'"}]})
    call = rec.record("mcp__lma__search_code", {"query": "x"}, text, 12.5)
    assert call["tool"] == "search_code" and call["redactions"] == 1 and call["evidence"] == 1
    assert rec.evidence == [{"repo": "r", "path": "a.php", "line_start": 3, "line_end": 4}]
    assert seen == [call]
    assert rec.record("t", {}, "not json", None)["evidence"] == 0


def test_tool_result_text_shapes() -> None:
    assert (
        tool_result_text([{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]) == "a\nb"
    )
    assert tool_result_text({"content": [{"type": "text", "text": "c"}]}) == "c"
    assert tool_result_text(None) == ""


def test_model_name_routing(monkeypatch: pytest.MonkeyPatch) -> None:
    assert split_model_name("gpt-5.1") == ("openai", "gpt-5.1")
    assert split_model_name("gemini-3-pro") == ("gemini", "gemini-3-pro")
    assert split_model_name("ollama:qwen3:8b") == ("ollama", "qwen3:8b")
    with pytest.raises(GatewayError):
        split_model_name("mystery-model")
    monkeypatch.setattr(routes, "lookup_secret", lambda name: None)
    with pytest.raises(RouteUnavailable, match="OPENAI_API_KEY"):
        resolve_route("openai:gpt-5.1")
    local = resolve_route("ollama:qwen3")
    assert local.base_url and local.base_url.endswith("/v1") and local.api_style == "openai"
    monkeypatch.setattr(
        routes, "lookup_secret", lambda name: "sekrit-123" if name.endswith("KEY") else None
    )
    r = resolve_route("gemini:gemini-3-pro")
    assert r.api_key.get_secret_value() == "sekrit-123" and "googleapis" in (r.base_url or "")
    assert "sekrit" not in repr(r)  # keys never in reprs/logs


def test_make_worker_generic_needs_model_or_key(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(WorkerUnavailable, match="needs a model"):
        make_worker("generic", _settings())
    monkeypatch.setattr(routes, "lookup_secret", lambda name: None)
    with pytest.raises(WorkerUnavailable, match="not found"):
        make_worker("generic", _settings(), model="openai:gpt-5.1")
    with pytest.raises(WorkerUnavailable, match="unknown worker"):
        make_worker("crewai", _settings())


async def test_claude_sdk_options_only_lma_tools_over_stdio() -> None:
    w = ClaudeSDKWorker(_settings(lma_llm_provider="bedrock"))
    rec = ToolRecorder(None)
    o = w.options(WorkerTask(project="demo", system_prompt="s", prompt="p"), rec)
    assert o.tools == [] and o.allowed_tools == tool_ids() and len(tool_ids()) == 5
    assert o.strict_mcp_config is True and o.setting_sources == []
    server = o.mcp_servers["lma"]  # type: ignore[index]
    assert server["type"] == "stdio" and server["args"][:2] == ["-m", "lma.mcp_server"]
    pre = o.hooks["PreToolUse"][0].hooks[0]  # type: ignore[index]
    assert await pre({"tool_name": tool_ids()[0]}, "id1", {}) == {}  # type: ignore[arg-type,typeddict-item]
    denied = await pre({"tool_name": "Bash", "tool_input": {}}, "id2", {})  # type: ignore[arg-type,typeddict-item]
    assert denied["hookSpecificOutput"]["permissionDecisionReason"] == DENY_REASON  # type: ignore[typeddict-item]
    assert rec.calls[-1]["error"] == "denied"


def test_judge_and_iter_evidence() -> None:
    from lma.agents.citations import check_citations, iter_evidence, judge

    ev = [{"repo": "shop-web", "path": "checkout.php", "line_start": 12, "line_end": 12}]
    assert judge(check_citations("- writes orders [shop-web/checkout.php:L12-L12]", ev))[0]
    ok, why = judge(check_citations("place_order writes the orders table in shop-web.", ev))
    assert not ok and "no citations" in why
    ok, why = judge(check_citations("- writes orders [shop-web/checkout.php:L40-L41]", ev))
    assert not ok and "not backed" in why
    nested = {"a": [{"repo": "b", "path": "y.php", "line": 7}], "c": ev}
    assert len(list(iter_evidence(nested))) == 2
