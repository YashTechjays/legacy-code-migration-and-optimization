"""One request, one answer, no tools: used by the second-model review (rung 5).

OpenAI-compatible routes only (Gemini, OpenRouter, Ollama, self-hosted), over httpx. The
system prompt and the prompt are redacted here, so no caller can skip it. Cost comes from
the pricing table; a model that is not priced reports cost None (never a made-up number).
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import httpx

from lma.gateway.base import GatewayError
from lma.gateway.pricing import cost_usd
from lma.gateway.redact import redact
from lma.gateway.routes import ModelRoute


@dataclass
class Completion:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None
    redactions: int = 0
    seconds: float = 0.0


async def complete(
    route: ModelRoute,
    system: str,
    prompt: str,
    *,
    max_tokens: int = 4000,
    timeout_s: float = 300.0,
    transport: httpx.AsyncBaseTransport | None = None,
) -> Completion:
    if route.api_style != "openai":
        raise GatewayError(
            f"one-shot completion supports OpenAI-compatible routes, not {route.label}"
        )
    sys_r, prompt_r = redact(system), redact(prompt)
    base = (route.base_url or "https://api.openai.com/v1/").rstrip("/") + "/"
    body = {
        "model": route.model,
        "messages": [
            {"role": "system", "content": sys_r.text},
            {"role": "user", "content": prompt_r.text},
        ],
        "max_tokens": max_tokens,
        "temperature": 0,
    }
    headers = {"Authorization": f"Bearer {route.api_key.get_secret_value()}"}
    t0 = time.perf_counter()
    async with httpx.AsyncClient(timeout=timeout_s, transport=transport) as client:
        resp = await client.post(base + "chat/completions", json=body, headers=headers)
    if resp.status_code != 200:
        # The body may echo the request; keep only the status and a short, redacted excerpt.
        raise GatewayError(
            f"{route.label} returned HTTP {resp.status_code}: {redact(resp.text[:300]).text}"
        )
    data = resp.json()
    choices = data.get("choices") or []
    text = (choices[0].get("message") or {}).get("content") or "" if choices else ""
    usage = data.get("usage") or {}
    tin, tout = int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
    return Completion(
        text=text,
        model=route.label,
        input_tokens=tin,
        output_tokens=tout,
        cost_usd=cost_usd(route.model, tin, tout),
        redactions=sys_r.count + prompt_r.count,
        seconds=round(time.perf_counter() - t0, 1),
    )
