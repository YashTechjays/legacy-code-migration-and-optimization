"""Anthropic (Claude) provider: a manual tool-use loop on the Messages API.

A manual loop (not the SDK tool runner) because the gateway must redact every tool
result before it is sent, charge the budget after every call, and stay
provider-swappable. Bedrock / Vertex reuse this class with their own client
(AnthropicBedrockMantle / AnthropicVertex expose the same `beta.messages.create`).
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import anthropic

from lma.gateway.base import (
    Budget,
    GatewayError,
    LoopResult,
    ToolHandler,
    ToolSpec,
    Usage,
)
from lma.gateway.pricing import cost_usd
from lma.gateway.redact import redact
from lma.log import get_logger

log = get_logger(__name__)
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_TOKENS = 16000


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, client: Any, refusal_fallback: str | None = "default") -> None:
        # `client` is AsyncAnthropic (or a compatible client / test double).
        self.client = client
        self.refusal_fallback = refusal_fallback or None

    async def _create(self, **kwargs: Any) -> Any:
        if self.refusal_fallback:
            kwargs["betas"] = [FALLBACK_BETA]
            kwargs["fallbacks"] = self.refusal_fallback
        try:
            return await self.client.beta.messages.create(**kwargs)
        except anthropic.AuthenticationError as e:
            raise GatewayError("Anthropic authentication failed: check ANTHROPIC_API_KEY") from e
        except anthropic.PermissionDeniedError as e:
            raise GatewayError("API key lacks permission for this model/feature") from e
        except anthropic.NotFoundError as e:
            raise GatewayError(f"model not found: {kwargs.get('model')}") from e
        except anthropic.BadRequestError as e:
            raise GatewayError(f"bad request: {e.message}") from e
        except anthropic.RateLimitError as e:
            raise GatewayError("rate limited after retries; try again shortly") from e
        except anthropic.APIStatusError as e:
            raise GatewayError(f"Anthropic API error {e.status_code}") from e
        except anthropic.APIConnectionError as e:
            raise GatewayError("cannot reach the Anthropic API (network)") from e
        except TypeError as e:
            # Raised by the SDK before any request when no credentials can be resolved.
            if "authentication" in str(e).lower():
                raise GatewayError("no Anthropic credentials: set ANTHROPIC_API_KEY in .env") from e
            raise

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
    ) -> LoopResult:
        usage = Usage()
        redactions = 0
        sys_r, prompt_r = redact(system), redact(prompt)
        redactions += sys_r.count + prompt_r.count
        messages: list[dict[str, Any]] = [{"role": "user", "content": prompt_r.text}]
        tool_defs = [
            {"name": t.name, "description": t.description, "input_schema": t.input_schema}
            for t in tools
        ]
        result = LoopResult(text="", stop_reason="max_turns", model=model, turns=0, usage=usage)

        for turn in range(1, max_turns + 2):
            final_turn = turn > max_turns or budget.exceeded
            kwargs: dict[str, Any] = {
                "model": model,
                "max_tokens": MAX_TOKENS,
                "system": sys_r.text,
                "messages": messages,
                "tools": tool_defs,
                "output_config": {"effort": effort},
            }
            if final_turn:
                kwargs["tool_choice"] = {"type": "none"}
            t0 = time.monotonic()
            resp = await self._create(**kwargs)
            latency_ms = round((time.monotonic() - t0) * 1000)
            result.turns = turn
            self._account(resp, model, usage, budget, result, latency_ms, turn)

            if resp.stop_reason == "refusal":
                result.stop_reason = "refusal"
                result.text = _text(resp)
                break
            messages.append({"role": "assistant", "content": resp.content})
            if resp.stop_reason == "pause_turn":
                continue
            tool_uses = [b for b in resp.content if b.type == "tool_use"]
            if resp.stop_reason != "tool_use" or not tool_uses:
                result.text = _text(resp)
                result.stop_reason = (
                    "budget_exceeded" if final_turn and budget.exceeded else str(resp.stop_reason)
                )
                break

            outputs = await asyncio.gather(
                *(self._run_tool(handler, b.name, b.input) for b in tool_uses)
            )
            tool_results: list[dict[str, Any]] = []
            for block, (text, is_error) in zip(tool_uses, outputs, strict=True):
                result.tool_calls.append((block.name, dict(block.input)))
                r = redact(text)
                redactions += r.count
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": r.text,
                        "is_error": is_error,
                    }
                )
            content: list[dict[str, Any]] = list(tool_results)
            if turn >= max_turns or budget.exceeded:
                content.append(
                    {
                        "type": "text",
                        "text": "Tool budget for this question is used up. Answer now from the "
                        "evidence you already have; mark anything else as unknown.",
                    }
                )
            messages.append({"role": "user", "content": content})

        result.redactions = redactions
        log.info(
            "agent_loop_done",
            model=model,
            turns=result.turns,
            stop_reason=result.stop_reason,
            tool_calls=len(result.tool_calls),
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cost_usd=round(usage.cost_usd, 4),
            redactions=redactions,
        )
        return result

    @staticmethod
    async def _run_tool(handler: ToolHandler, name: str, args: Any) -> tuple[str, bool]:
        if not isinstance(args, dict):
            return json.dumps({"error": "tool input must be a JSON object"}), True
        try:
            return await handler(name, args), False
        except Exception as e:  # tool failures go back to the model, never crash the loop
            log.warning("tool_failed", tool=name, error=type(e).__name__)
            return json.dumps({"error": f"{type(e).__name__}: {e}"[:500]}), True

    @staticmethod
    def _account(
        resp: Any,
        model: str,
        usage: Usage,
        budget: Budget,
        result: LoopResult,
        latency_ms: int,
        turn: int,
    ) -> None:
        u = resp.usage
        cache_read = getattr(u, "cache_read_input_tokens", 0) or 0
        cache_write = getattr(u, "cache_creation_input_tokens", 0) or 0
        usage.calls += 1
        usage.input_tokens += u.input_tokens
        usage.output_tokens += u.output_tokens
        usage.cache_read_tokens += cache_read
        usage.cache_write_tokens += cache_write
        served_by = getattr(resp, "model", None) or model
        cost = cost_usd(served_by, u.input_tokens, u.output_tokens, cache_read, cache_write)
        if cost is None:
            log.warning("unpriced_model", model=served_by)
            cost = 0.0
        usage.cost_usd += cost
        budget.charge(cost)
        rid = getattr(resp, "_request_id", None)
        if rid:
            result.request_ids.append(str(rid))
        log.info(
            "llm_call",
            turn=turn,
            latency_ms=latency_ms,
            model=served_by,
            stop_reason=resp.stop_reason,
            input_tokens=u.input_tokens,
            output_tokens=u.output_tokens,
            cost_usd=round(cost, 5),
            request_id=rid,
        )


def _text(resp: Any) -> str:
    return "\n".join(b.text for b in resp.content if b.type == "text").strip()
