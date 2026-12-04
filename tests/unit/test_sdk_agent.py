"""Demo agent guardrails that need no model: citation judge, evidence harvest, tool
wrapper (redaction, trace), PreToolUse deny hook, provider env."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from lma.agents import sdk_agent
from lma.agents.citations import check_citations
from lma.agents.sdk_agent import TOOL_IDS, DemoAgent, RunTrace, _iter_evidence, judge
from lma.config import Settings
from lma.gateway import claude_code
from lma.gateway.claude_code import AuthError, LoginStatus, agent_env

EV = [{"repo": "shop-web", "path": "checkout.php", "line_start": 12, "line_end": 12}]


def test_judge_rejects_uncited_and_miscited() -> None:
    ok, _ = judge(
        check_citations("- place_order writes orders [shop-web/checkout.php:L12-L12]", EV)
    )
    assert ok
    ok, why = judge(check_citations("place_order writes the orders table in shop-web.", EV))
    assert not ok and "no citations" in why
    ok, why = judge(check_citations("- writes orders [shop-web/checkout.php:L40-L41]", EV))
    assert not ok and "not backed" in why


def test_iter_evidence_finds_nested_spans_and_text_hits() -> None:
    result = {
        "results": {
            "usage": [{"repo": "a", "path": "x.php", "line_start": 3, "line_end": 4}],
            "source_matches": [{"repo": "b", "path": "y.php", "line": 7, "text": "..."}],
        }
    }
    spans = {(e["repo"], e["path"], e["line_start"], e["line_end"]) for e in _iter_evidence(result)}
    assert spans == {("a", "x.php", 3, 4), ("b", "y.php", 7, 7)}


class _FakeTools:
    async def search_code(self, query: str) -> dict[str, Any]:
        line = "$checkout_api_key = 'ck_live_9fQ2mX7pL4vT8rW1zY6nB3hJ';"
        return {"results": [{"repo": "shop-web", "path": "checkout.php", "line": 8, "text": line}]}


def _agent(tmp_path: Path) -> tuple[DemoAgent, RunTrace]:
    trace = RunTrace(tmp_path, printer=None)
    agent = DemoAgent(_FakeTools(), trace, model="m", effort="low", env={})  # type: ignore[arg-type]
    return agent, trace


async def test_tool_wrapper_redacts_records_evidence_and_traces(tmp_path: Path) -> None:
    agent, trace = _agent(tmp_path)
    out = await agent._run_tool("search_code", {"query": "checkout"},
                                lambda: agent.tools.search_code("checkout"))  # fmt: skip
    text = out["content"][0]["text"]
    assert "ck_live_9fQ2" not in text and out["is_error"] is False
    assert agent._evidence == [
        {"repo": "shop-web", "path": "checkout.php", "line_start": 8, "line_end": 8}
    ]
    rec = json.loads(trace.path.read_text().splitlines()[-1])
    assert rec["event"] == "tool_call" and rec["tool"] == "search_code"
    assert rec["redactions"] >= 1 and rec["latency_ms"] >= 0 and rec["result_chars"] == len(text)


async def test_tool_errors_go_back_to_the_model(tmp_path: Path) -> None:
    agent, _ = _agent(tmp_path)

    async def boom() -> dict[str, Any]:
        raise RuntimeError("neo4j down")

    out = await agent._run_tool("find_db_usage", {"table": "x"}, boom)
    assert out["is_error"] is True and "RuntimeError" in out["content"][0]["text"]


async def test_pre_tool_use_hook_denies_everything_but_lma_tools(tmp_path: Path) -> None:
    agent, _ = _agent(tmp_path)
    allowed = await agent._deny_other_tools({"tool_name": TOOL_IDS[0]}, None, {})  # type: ignore[arg-type,typeddict-item]
    assert allowed == {}
    denied = await agent._deny_other_tools({"tool_name": "Bash"}, None, {})  # type: ignore[arg-type,typeddict-item]
    assert denied["hookSpecificOutput"]["permissionDecision"] == "deny"  # type: ignore[typeddict-item]


def test_options_expose_only_the_four_tools(tmp_path: Path) -> None:
    agent, _ = _agent(tmp_path)
    o = agent.options()
    assert o.tools == [] and o.allowed_tools == TOOL_IDS and len(TOOL_IDS) == 4
    assert o.strict_mcp_config is True and o.setting_sources == []
    assert list(o.mcp_servers) == [sdk_agent.SERVER]  # type: ignore[arg-type]


def test_claude_code_provider_strips_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-not-real")
    monkeypatch.setattr(claude_code, "claude_login_status",
                        lambda: LoginStatus(True, "claude.ai", "claude.ai"))  # fmt: skip
    env, warnings = agent_env(Settings(lma_llm_provider="claude_code", _env_file=None))  # type: ignore[call-arg]
    assert env == {} and "ANTHROPIC_API_KEY" not in __import__("os").environ
    assert warnings and "ignored" in warnings[0]


def test_claude_code_provider_not_logged_in(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(claude_code, "claude_login_status",
                        lambda: LoginStatus(False, None, "not logged in"))  # fmt: skip
    with pytest.raises(AuthError, match="run `claude`"):
        agent_env(Settings(lma_llm_provider="claude_code", _env_file=None))  # type: ignore[call-arg]


def test_other_providers_are_config_switches() -> None:
    env, _ = agent_env(Settings(lma_llm_provider="bedrock", _env_file=None))  # type: ignore[call-arg]
    assert env == {"CLAUDE_CODE_USE_BEDROCK": "1"}
    with pytest.raises(AuthError, match="empty"):
        agent_env(Settings(lma_llm_provider="anthropic", anthropic_api_key="", _env_file=None))  # type: ignore[call-arg]
