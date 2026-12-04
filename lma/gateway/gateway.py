"""Model gateway: the only way LMA code talks to an LLM.

Pins the model from config, applies redaction (inside the provider loop), enforces a
per-run cost budget, and hides which provider serves the request.
"""

from __future__ import annotations

import anthropic

from lma.config import Settings
from lma.gateway.anthropic_provider import AnthropicProvider
from lma.gateway.base import Budget, GatewayError, LoopResult, Provider, ToolHandler, ToolSpec


def make_provider(s: Settings) -> Provider:
    if s.lma_llm_provider == "anthropic":
        key = s.anthropic_api_key.get_secret_value()
        # No key in .env: the SDK falls back to ANTHROPIC_API_KEY / `ant auth login` profiles.
        client = anthropic.AsyncAnthropic(api_key=key) if key else anthropic.AsyncAnthropic()
        return AnthropicProvider(client, refusal_fallback=s.lma_refusal_fallback)
    if s.lma_llm_provider == "claude_code":
        raise GatewayError(
            "the Messages-API orchestrator needs LMA_LLM_PROVIDER=anthropic; with the "
            "Claude Code login use the Agent SDK engine (`lma ask`, the default)"
        )
    if s.lma_llm_provider in ("bedrock", "vertex"):
        # Planned: AnthropicProvider(AsyncAnthropicBedrock / AsyncAnthropicVertex client),
        # with model ids mapped per platform and client-side refusal fallback middleware.
        raise GatewayError(f"provider {s.lma_llm_provider!r} is not wired up yet")
    raise GatewayError(f"unknown LMA_LLM_PROVIDER: {s.lma_llm_provider!r}")


class ModelGateway:
    def __init__(self, provider: Provider, model: str, effort: str, max_cost_usd: float) -> None:
        self.provider = provider
        self.model = model
        self.effort = effort
        self.max_cost_usd = max_cost_usd

    @classmethod
    def from_settings(cls, s: Settings) -> ModelGateway:
        try:
            provider = make_provider(s)
        except anthropic.AnthropicError as e:
            raise GatewayError("no Anthropic credentials: set ANTHROPIC_API_KEY in .env") from e
        return cls(provider, s.lma_default_model, s.lma_effort, s.lma_max_cost_usd_per_run)

    async def run_agent(
        self,
        *,
        system: str,
        prompt: str,
        tools: list[ToolSpec],
        handler: ToolHandler,
        max_turns: int,
    ) -> LoopResult:
        return await self.provider.run_tool_loop(
            model=self.model,
            system=system,
            prompt=prompt,
            tools=tools,
            handler=handler,
            max_turns=max_turns,
            effort=self.effort,
            budget=Budget(self.max_cost_usd),
        )
