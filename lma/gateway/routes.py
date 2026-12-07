"""Model routes: which provider/endpoint/key serves a model name. Framework-free.

Names are `provider:model`; a bare name is mapped by prefix (claude-* -> anthropic,
gpt-*/o<digit>* -> openai, gemini-* -> gemini). Every non-Anthropic route speaks the
OpenAI-compatible chat API, which also covers self-hosted servers (Ollama, vLLM, LM Studio).

| provider      | api style | base URL                                   | key (.env / shell)      |
|---------------|-----------|--------------------------------------------|-------------------------|
| anthropic     | anthropic | default                                    | ANTHROPIC_API_KEY       |
| openai        | openai    | default                                    | OPENAI_API_KEY          |
| gemini        | openai    | Google's OpenAI-compatible endpoint        | GEMINI_API_KEY [1]      |
| openrouter    | openai    | https://openrouter.ai/api/v1               | OPENROUTER_API_KEY      |
| ollama        | openai    | $OLLAMA_BASE_URL or localhost:11434/v1     | none                    |
| openai_compat | openai    | $LMA_OPENAI_COMPAT_BASE_URL (self-hosted) | optional *_API_KEY |
[1] or GOOGLE_API_KEY when GEMINI_API_KEY is absent.

Gemini uses the plain Gemini API key (Google AI Studio) only. The Vertex AI settings
(GOOGLE_GENAI_USE_VERTEXAI, GOOGLE_CLOUD_PROJECT, GOOGLE_CLOUD_LOCATION) are never read for
this route, so a .env that sets them (even with an empty project) does not change it.
A bare provider name (`gemini`) means the pinned model in PINNED_MODELS.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from pydantic import SecretStr

from lma.config import lookup_secret
from lma.gateway.base import GatewayError


class RouteUnavailable(GatewayError):
    """The route is known but cannot be used here (e.g. no key in .env): skip, don't fail."""


@dataclass(frozen=True)
class ModelRoute:
    provider: str
    model: str
    api_style: str  # "anthropic" | "openai"
    base_url: str | None = None
    key_name: str | None = None
    api_key: SecretStr = field(default_factory=lambda: SecretStr(""), repr=False)

    @property
    def label(self) -> str:
        return f"{self.provider}:{self.model}"


@dataclass(frozen=True)
class _Provider:
    api_style: str
    base_url: str | None
    key_name: str | None
    key_required: bool = True
    alt_key_names: tuple[str, ...] = ()  # read in order when key_name is absent


GEMINI_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
# The model a bare provider name means. Gemini: Gemini 4 Neon, Google's stable frontier
# model (function calling, thinking; model list checked 8 Dec 2026). Change it here.
PINNED_MODELS: dict[str, str] = {"gemini": "gemini-4-neon"}

PROVIDERS: dict[str, _Provider] = {
    "anthropic": _Provider("anthropic", None, "ANTHROPIC_API_KEY"),
    "openai": _Provider("openai", None, "OPENAI_API_KEY"),
    "gemini": _Provider(
        "openai", GEMINI_OPENAI_BASE_URL, "GEMINI_API_KEY", alt_key_names=("GOOGLE_API_KEY",)
    ),
    "openrouter": _Provider("openai", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "ollama": _Provider("openai", None, None, key_required=False),
    "openai_compat": _Provider("openai", None, "LMA_OPENAI_COMPAT_API_KEY", key_required=False),
}

_PREFIXES = [
    (re.compile(r"^claude-"), "anthropic"),
    (re.compile(r"^(gpt-|o\d)"), "openai"),
    (re.compile(r"^gemini-"), "gemini"),
]


def split_model_name(name: str) -> tuple[str, str]:
    name = name.strip()
    if name in PINNED_MODELS:
        return name, PINNED_MODELS[name]
    if ":" in name:
        provider, _, model = name.partition(":")
        if provider in PROVIDERS:
            return provider, model
    for pattern, provider in _PREFIXES:
        if pattern.match(name):
            return provider, name
    raise GatewayError(
        f"cannot tell the provider of model {name!r}; use provider:model with provider in "
        f"{sorted(PROVIDERS)}"
    )


def _key(spec: _Provider) -> str | None:
    for key_name in (spec.key_name, *spec.alt_key_names):
        key = lookup_secret(key_name) if key_name else None
        if key:
            return key
    return None


def resolve_route(name: str) -> ModelRoute:
    """Route for a model name. Raises RouteUnavailable when its key is missing."""
    provider, model = split_model_name(name)
    if not model:
        raise GatewayError(f"empty model name in {name!r}")
    spec = PROVIDERS[provider]
    base_url = spec.base_url
    if provider == "ollama":
        base_url = os.environ.get("OLLAMA_BASE_URL") or lookup_secret("OLLAMA_BASE_URL")
        base_url = base_url or "http://localhost:11434/v1"
    elif provider == "openai_compat":
        base_url = lookup_secret("LMA_OPENAI_COMPAT_BASE_URL")
        if not base_url:
            raise RouteUnavailable("openai_compat needs LMA_OPENAI_COMPAT_BASE_URL in .env")
    key = _key(spec)
    if spec.key_required and not key:
        names = " or ".join(n for n in (spec.key_name, *spec.alt_key_names) if n)
        raise RouteUnavailable(f"{names} not found in .env or the shell; skipping {name}")
    if not key and spec.api_style == "openai":
        key = "not-needed"  # local servers ignore it, the client library insists on one
    return ModelRoute(
        provider=provider, model=model, api_style=spec.api_style, base_url=base_url,
        key_name=spec.key_name, api_key=SecretStr(key or ""),
    )  # fmt: skip
