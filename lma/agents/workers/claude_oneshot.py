"""One request, one answer, no tools, through the Claude Agent SDK (local Claude Code
login by default). Used where a Completer is needed and no approved OpenAI-style second
model is available, e.g. the graph spot-check. Same contract as lma.gateway.oneshot:
the prompt is redacted here too, so no caller can skip it."""

from __future__ import annotations

import time

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    TextBlock,
)

from lma.config import Settings
from lma.gateway.base import GatewayError
from lma.gateway.claude_code import LOGIN_HINT, AuthError, agent_env
from lma.gateway.oneshot import Completion
from lma.gateway.redact import redact


class ClaudeCompleter:
    def __init__(self, settings: Settings, model: str | None = None, effort: str | None = None):
        self.settings = settings
        self.model = model or settings.lma_default_model
        self.effort = effort or settings.lma_effort
        self._env: dict[str, str] | None = None
        self.warnings: list[str] = []

    def prepare(self) -> list[str]:
        """Check auth once up front (raises AuthError)."""
        self._env, self.warnings = agent_env(self.settings)
        return self.warnings

    async def __call__(self, system: str, prompt: str) -> Completion:
        if self._env is None:
            self.prepare()
        sys_r, prompt_r = redact(system), redact(prompt)
        options = ClaudeAgentOptions(
            model=self.model,
            effort=self.effort,  # type: ignore[arg-type]
            system_prompt=sys_r.text,
            tools=[],  # no built-in tools
            allowed_tools=[],
            mcp_servers={},
            strict_mcp_config=True,
            setting_sources=[],  # no user/project settings, CLAUDE.md or hooks
            max_turns=1,
            env=self._env or {},
        )
        out = Completion(text="", model=self.model, redactions=sys_r.count + prompt_r.count)
        texts: list[str] = []
        t0 = time.perf_counter()
        async with ClaudeSDKClient(options) as client:
            await client.query(prompt_r.text)
            async for msg in client.receive_response():
                if isinstance(msg, AssistantMessage):
                    if msg.error == "authentication_failed":
                        raise AuthError(f"Claude authentication failed. {LOGIN_HINT}")
                    if msg.error is not None:
                        raise GatewayError(f"model error: {msg.error}")
                    out.model = msg.model or out.model
                    texts = [b.text for b in msg.content if isinstance(b, TextBlock)] or texts
                elif isinstance(msg, ResultMessage):
                    u = msg.usage or {}
                    out.input_tokens += (
                        int(u.get("input_tokens") or 0)
                        + int(u.get("cache_read_input_tokens") or 0)
                        + int(u.get("cache_creation_input_tokens") or 0)
                    )
                    out.output_tokens += int(u.get("output_tokens") or 0)
                    out.cost_usd = (out.cost_usd or 0.0) + float(msg.total_cost_usd or 0.0)
                    if msg.is_error:
                        raise GatewayError(f"{msg.subtype}: {(msg.result or '')[:200]}")
                    if msg.result:
                        texts = [msg.result]
        out.text = "\n".join(texts).strip()
        out.seconds = round(time.perf_counter() - t0, 1)
        return out
