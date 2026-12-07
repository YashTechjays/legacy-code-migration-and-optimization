"""The one model call summaries and feature naming need: system + prompt in, text out, no tools.

Backends (chosen in the CLI, so this package stays framework-free):
- `ClaudeOneShot` (lma/agents/workers/claude_oneshot.py): Claude Agent SDK, local login.
- `GatewayOneShot` (below): any OpenAI-compatible route through lma.gateway.oneshot.
Both redact secrets themselves; the engine redacts before calling them as well.
"""

from __future__ import annotations

from typing import Protocol

from lma.gateway.oneshot import Completion, complete
from lma.gateway.routes import ModelRoute


class Summariser(Protocol):
    model: str

    async def complete(self, system: str, prompt: str) -> Completion: ...


class GatewayOneShot:
    def __init__(self, route: ModelRoute, max_tokens: int = 1500) -> None:
        self.route = route
        self.model = route.label
        self.max_tokens = max_tokens

    async def complete(self, system: str, prompt: str) -> Completion:
        return await complete(self.route, system, prompt, max_tokens=self.max_tokens)
