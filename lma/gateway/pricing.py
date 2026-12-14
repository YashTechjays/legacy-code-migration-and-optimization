"""Per-model prices in USD per million tokens (first-party API list prices, Nov 2026).

Unknown models are costed at 0 with a warning: keep this table current when pinning a model.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Price:
    input: float
    output: float
    cache_read: float

    @property
    def cache_write(self) -> float:
        return self.input * 1.25


PRICES: dict[str, Price] = {
    "claude-opus-5-5": Price(4.00, 20.00, 0.20),
    "claude-sonnet-5-5": Price(2.00, 10.00, 0.10),
    "claude-haiku-5-5": Price(0.10, 0.50, 0.01),
    # Gemini API paid tier, standard, checked 8 Dec 2026 (cache_read = context caching).
    # 3.1 Pro: prompts up to 200k tokens (twice the input price above that).
    # 3.8 Flash: price until 31 Dec 2026; it doubles on 1 Jan 2027.
    "gemini-4-neon": Price(3.00, 15.00, 0.15),
    "gemini-4-hydrogen": Price(1.50, 7.50, 0.075),
    "gemini-3.1-pro-preview": Price(2.00, 12.00, 0.20),
    "gemini-3.8-flash": Price(0.75, 3.75, 0.075),
    # OpenAI API, standard speed, prompts up to 272k tokens (developers.openai.com/api/docs/
    # pricing, read 14 Dec 2026). No run has been made on these yet: no OPENAI_API_KEY here.
    "gpt-6.2-sol": Price(2.00, 10.00, 0.10),
    "gpt-6.1-terra": Price(1.00, 5.00, 0.05),
    "gpt-6-luna": Price(0.10, 0.50, 0.01),
}


def cost_usd(
    model: str, input_tokens: int, output_tokens: int, cache_read: int = 0, cache_write: int = 0
) -> float | None:
    p = PRICES.get(model)
    if p is None:
        return None
    return (
        input_tokens * p.input
        + output_tokens * p.output
        + cache_read * p.cache_read
        + cache_write * p.cache_write
    ) / 1_000_000
