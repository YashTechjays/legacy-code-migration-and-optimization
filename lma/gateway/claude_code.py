"""Auth/provider wiring for agents that run through the Claude Agent SDK.

Provider is chosen by LMA_LLM_PROVIDER:
- claude_code (default): the local Claude Code login (subscription). ANTHROPIC_API_KEY /
  ANTHROPIC_AUTH_TOKEN are removed from the agent's environment so the SDK cannot
  silently prefer an API key over the login.
- anthropic: direct API key from .env (ANTHROPIC_API_KEY).
- bedrock / vertex: the SDK's own cloud switches; credentials come from the usual
  AWS / GCP environment.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass

from lma.config import Settings
from lma.gateway.base import GatewayError

LOGIN_HINT = "run `claude` in a terminal and log in, then retry"
_API_KEY_VARS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


class AuthError(GatewayError):
    """No usable credentials for the configured provider."""


@dataclass(frozen=True)
class LoginStatus:
    logged_in: bool
    method: str | None
    detail: str


def claude_login_status(timeout_s: float = 20.0) -> LoginStatus:
    """`claude auth status` without printing identity fields (email/org are dropped)."""
    exe = shutil.which("claude")
    if exe is None:
        return LoginStatus(False, None, "claude CLI not found on PATH")
    env = {k: v for k, v in os.environ.items() if k not in _API_KEY_VARS}
    try:
        out = subprocess.run(  # noqa: S603
            [exe, "auth", "status"],
            capture_output=True, text=True, timeout=timeout_s, check=False, env=env,
        )  # fmt: skip
        data = json.loads(out.stdout or "{}")
    except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError) as e:
        return LoginStatus(False, None, f"could not read login status ({type(e).__name__})")
    logged_in = bool(data.get("loggedIn"))
    method = data.get("authMethod")
    plan = data.get("subscriptionType")
    detail = f"{method}{f' ({plan})' if plan else ''}" if logged_in else "not logged in"
    return LoginStatus(logged_in, method, detail)


def agent_env(settings: Settings) -> tuple[dict[str, str], list[str]]:
    """Environment overrides for the agent subprocess, plus warnings to show the user.

    The SDK merges os.environ under these overrides, so for claude_code the API-key
    variables are also removed from this process's environment.
    """
    provider = settings.lma_llm_provider
    warnings: list[str] = []
    if provider == "claude_code":
        for var in _API_KEY_VARS:
            if os.environ.pop(var, None) is not None:
                warnings.append(f"{var} was set in the shell; ignored (using Claude Code login)")
        status = claude_login_status()
        if not status.logged_in:
            raise AuthError(f"Claude Code login not available: {status.detail}. {LOGIN_HINT}")
        return {}, warnings
    if provider == "anthropic":
        key = settings.anthropic_api_key.get_secret_value()
        if not key:
            raise AuthError("LMA_LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is empty in .env")
        return {"ANTHROPIC_API_KEY": key}, warnings
    if provider == "bedrock":
        return {"CLAUDE_CODE_USE_BEDROCK": "1"}, warnings
    if provider == "vertex":
        return {"CLAUDE_CODE_USE_VERTEX": "1"}, warnings
    raise AuthError(f"unknown LMA_LLM_PROVIDER {provider!r}")
