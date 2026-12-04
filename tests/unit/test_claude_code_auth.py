"""Provider/auth wiring for the Claude SDK worker (no model calls)."""

from __future__ import annotations

import os

import pytest

from lma.config import Settings
from lma.gateway import claude_code
from lma.gateway.claude_code import AuthError, LoginStatus, agent_env


def _settings(**kw: object) -> Settings:
    return Settings(_env_file=None, **kw)  # type: ignore[call-arg,arg-type]


def test_claude_code_provider_strips_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-not-real")
    monkeypatch.setattr(claude_code, "claude_login_status",
                        lambda: LoginStatus(True, "claude.ai", "claude.ai"))  # fmt: skip
    env, warnings = agent_env(_settings(lma_llm_provider="claude_code"))
    assert env == {} and "ANTHROPIC_API_KEY" not in os.environ
    assert warnings and "ignored" in warnings[0]


def test_claude_code_provider_not_logged_in(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(claude_code, "claude_login_status",
                        lambda: LoginStatus(False, None, "not logged in"))  # fmt: skip
    with pytest.raises(AuthError, match="run `claude`"):
        agent_env(_settings(lma_llm_provider="claude_code"))


def test_other_providers_are_config_switches() -> None:
    env, _ = agent_env(_settings(lma_llm_provider="bedrock"))
    assert env == {"CLAUDE_CODE_USE_BEDROCK": "1"}
    with pytest.raises(AuthError, match="empty"):
        agent_env(_settings(lma_llm_provider="anthropic", anthropic_api_key=""))
