"""ClaudeOneShot: one prompt, one answer, no tools, on the Claude Agent SDK.

Used by `lma summarise` and `lma features` (lma/summarise stays framework-free and talks to
it through the `Summariser` protocol). No built-in tools, no MCP servers, no user settings,
one turn, a USD cap per call. Auth as ClaudeSDKWorker (local Claude Code login by default).
The system prompt and the prompt are redacted here too, so no caller can skip it.
"""

from __future__ import annotations

import time
from typing import Any

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKError,
    ResultMessage,
    TextBlock,
    query,
)

from lma.config import Settings
from lma.gateway.base import GatewayError
from lma.gateway.claude_code import LOGIN_HINT, AuthError, agent_env
from lma.gateway.oneshot import Completion
from lma.gateway.redact import redact


class ClaudeOneShot:
    def __init__(
        self,
        settings: Settings,
        *,
        model: str | None = None,
        effort: str = "low",
        budget_usd: float = 0.5,
    ) -> None:
        self.settings = settings
        self.model = model or settings.lma_default_model
        self.effort = effort
        self.budget_usd = budget_usd
        self._env: dict[str, str] | None = None
        self.warnings: list[str] = []

    def prepare(self) -> list[str]:
        """Check auth up front (raises AuthError); returns warnings to show the user."""
        if self._env is None:
            self._env, self.warnings = agent_env(self.settings)
        return self.warnings

    def options(self, system: str) -> ClaudeAgentOptions:
        self.prepare()
        return ClaudeAgentOptions(
            model=self.model,
            effort=self.effort,  # type: ignore[arg-type]
            system_prompt=system,
            tools=[],
            allowed_tools=[],
            mcp_servers={},
            strict_mcp_config=True,
            setting_sources=[],
            max_turns=1,
            max_budget_usd=self.budget_usd,
            env=self._env or {},
        )

    async def complete(self, system: str, prompt: str) -> Completion:
        sys_r, prompt_r = redact(system), redact(prompt)
        res = Completion(text="", model=self.model, redactions=sys_r.count + prompt_r.count)
        texts: list[str] = []
        t0 = time.perf_counter()
        try:
            async for msg in query(prompt=prompt_r.text, options=self.options(sys_r.text)):
                if isinstance(msg, AssistantMessage):
                    if msg.error == "authentication_failed":
                        raise AuthError(f"Claude authentication failed. {LOGIN_HINT}")
                    if msg.error is not None:
                        raise GatewayError(f"model error: {msg.error}")
                    res.model = msg.model or res.model
                    texts = [b.text for b in msg.content if isinstance(b, TextBlock)] or texts
                elif isinstance(msg, ResultMessage):
                    u: dict[str, Any] = msg.usage or {}
                    res.input_tokens += (
                        int(u.get("input_tokens") or 0)
                        + int(u.get("cache_read_input_tokens") or 0)
                        + int(u.get("cache_creation_input_tokens") or 0)
                    )
                    res.output_tokens += int(u.get("output_tokens") or 0)
                    if msg.total_cost_usd is not None:
                        res.cost_usd = (res.cost_usd or 0.0) + float(msg.total_cost_usd)
                    if msg.is_error:
                        detail = (msg.result or msg.subtype or "").strip()
                        if "login" in detail.lower() or "api key" in detail.lower():
                            raise AuthError(f"{detail[:200]}. {LOGIN_HINT}")
                        raise GatewayError(f"one-shot failed: {msg.subtype}: {detail[:200]}")
                    if msg.result:
                        texts = [msg.result]
        except (AuthError, GatewayError):
            raise
        except (ClaudeSDKError, OSError) as e:
            raise GatewayError(f"{type(e).__name__}: {str(e)[:300]}") from e
        res.text = "\n".join(texts).strip()
        res.seconds = round(time.perf_counter() - t0, 1)
        return res
