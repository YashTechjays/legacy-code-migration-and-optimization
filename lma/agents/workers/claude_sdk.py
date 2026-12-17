"""ClaudeSDKWorker: Claude Agent SDK, for heavy code tasks.

- Tools: only the lma MCP server, spawned over stdio (same server every backend uses).
  No built-in tools (Bash/Read/Edit/...), no user settings, no other MCP servers; a
  PreToolUse hook denies anything that is not an lma tool.
- Auth: local Claude Code login by default (API-key variables are stripped); API key /
  Bedrock / Vertex by LMA_LLM_PROVIDER (see lma.gateway.claude_code).
- Trace: Pre/PostToolUse hooks record every tool call (name, args, result size, latency).
- Caps: max turns, a USD budget per run (`WorkerTask.budget_usd`), and loop detection (the
  PreToolUse hook blocks a third identical call). Hitting the budget or the turn cap ends
  the run with `stop_reason` set; the text so far still goes to the citation check.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    HookContext,
    HookInput,
    HookJSONOutput,
    HookMatcher,
    ResultMessage,
    TextBlock,
)

from lma.agents.workers.base import (
    LOOP_ERROR,
    LOOP_NOTICE,
    ToolCallback,
    ToolRecorder,
    WorkerResult,
    WorkerTask,
    WorkerUnavailable,
    tool_result_text,
)
from lma.config import Settings
from lma.gateway.base import GatewayError
from lma.gateway.claude_code import LOGIN_HINT, AuthError, agent_env
from lma.mcp_server.launch import stdio_launch
from lma.mcp_server.server import DEMO_TOOLS

SERVER = "lma"
DENY_REASON = "only the read-only lma graph tools are allowed"


def tool_ids(tools: Sequence[str] = DEMO_TOOLS) -> list[str]:
    return [f"mcp__{SERVER}__{t}" for t in tools]


class ClaudeSDKWorker:
    backend = "claude_sdk"

    def __init__(
        self, settings: Settings, *, model: str | None = None, effort: str | None = None,
        cwd: Path | None = None, tools: Sequence[str] = DEMO_TOOLS,
    ) -> None:  # fmt: skip
        self.settings = settings
        self.model = model or settings.lma_default_model
        self.effort = effort or settings.lma_effort
        self.cwd = cwd
        self.tools = tuple(tools)
        self.allowed = tool_ids(tools)
        self._env: dict[str, str] | None = None
        self.warnings: list[str] = []

    def _auth_env(self) -> dict[str, str]:
        if self._env is None:
            try:
                self._env, self.warnings = agent_env(self.settings)
            except AuthError:
                raise
            except GatewayError as e:  # e.g. unknown provider
                raise WorkerUnavailable(str(e)) from e
        return self._env

    def prepare(self) -> list[str]:
        """Check auth up front (raises AuthError); returns warnings to show the user."""
        self._auth_env()
        return self.warnings

    def options(self, task: WorkerTask, rec: ToolRecorder) -> ClaudeAgentOptions:
        hidden = [t for t in DEMO_TOOLS if t not in self.tools]
        launch = stdio_launch(task.project, demo_tools=True, without=hidden)

        async def pre(data: HookInput, tool_use_id: str | None, _: HookContext) -> HookJSONOutput:
            name = str(data.get("tool_name", ""))
            if name not in self.allowed:
                rec.record(name, dict(data.get("tool_input") or {}), "", None, error="denied")  # type: ignore[call-overload]
                return {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": DENY_REASON,
                    }
                }
            args = dict(data.get("tool_input") or {})  # type: ignore[call-overload]
            seen = rec.is_loop(name, args)
            if seen:
                rec.record(name, args, "", None, error=LOOP_ERROR)
                return {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": LOOP_NOTICE.format(n=seen),
                    }
                }
            rec.start(tool_use_id or name)
            return {}

        async def post(data: HookInput, tool_use_id: str | None, _: HookContext) -> HookJSONOutput:
            name = str(data.get("tool_name", ""))
            failed = data.get("hook_event_name") == "PostToolUseFailure"
            elapsed = rec.elapsed_ms(tool_use_id or name)
            duration = data.get("duration_ms")
            latency = float(duration) if isinstance(duration, int | float) else elapsed
            text = tool_result_text(data.get("error") if failed else data.get("tool_response"))
            rec.record(name, dict(data.get("tool_input") or {}), text, latency,  # type: ignore[call-overload]
                       error="tool failed" if failed else None)  # fmt: skip
            return {}

        return ClaudeAgentOptions(
            model=self.model,
            effort=self.effort,  # type: ignore[arg-type]
            system_prompt=task.system_prompt,
            tools=[],  # no built-in tools at all
            allowed_tools=self.allowed,
            mcp_servers={SERVER: {"type": "stdio", "command": launch.command, "args": launch.args}},
            strict_mcp_config=True,  # ignore any other MCP config on this machine
            setting_sources=[],  # ignore user/project settings, CLAUDE.md, hooks
            hooks={
                "PreToolUse": [HookMatcher(matcher=None, hooks=[pre])],
                "PostToolUse": [HookMatcher(matcher=None, hooks=[post])],
                "PostToolUseFailure": [HookMatcher(matcher=None, hooks=[post])],
            },
            max_turns=task.max_turns,
            max_budget_usd=task.budget_usd,
            env=self._auth_env(),
            cwd=str(self.cwd) if self.cwd else None,
        )

    async def run(self, task: WorkerTask, on_tool: ToolCallback | None = None) -> WorkerResult:
        rec = ToolRecorder(on_tool)
        res = WorkerResult(text="", backend=self.backend, model=self.model)
        t0 = time.monotonic()
        texts: list[str] = []
        async with ClaudeSDKClient(self.options(task, rec)) as client:
            await client.query(task.prompt)
            async for msg in client.receive_response():
                if isinstance(msg, AssistantMessage):
                    if msg.error == "authentication_failed":
                        raise AuthError(f"Claude authentication failed. {LOGIN_HINT}")
                    if msg.error is not None:
                        raise GatewayError(f"model error: {msg.error}")
                    res.model = msg.model or res.model
                    texts = [b.text for b in msg.content if isinstance(b, TextBlock)] or texts
                elif isinstance(msg, ResultMessage):
                    _add_usage(res, msg)
                    cap = _cap_hit(msg.subtype or "")
                    if cap:  # a cap, not a failure: keep the text, let the checks judge it
                        res.stop_reason = cap
                        continue
                    if msg.is_error:
                        detail = (msg.result or msg.subtype or "").strip()
                        if "login" in detail.lower() or "api key" in detail.lower():
                            raise AuthError(f"{detail[:200]}. {LOGIN_HINT}")
                        raise GatewayError(f"agent run failed: {msg.subtype}: {detail[:200]}")
                    if msg.result:
                        texts = [msg.result]
        res.text = "\n".join(texts).strip()
        res.tool_calls, res.evidence = rec.calls, rec.evidence
        res.seconds = round(time.monotonic() - t0, 2)
        return res


def _cap_hit(subtype: str) -> str:
    """The Agent SDK ends a capped run with subtype error_max_budget_usd / error_max_turns."""
    if "max_budget" in subtype:
        return "budget_exceeded"
    if "max_turns" in subtype:
        return "max_turns"
    return ""


def _add_usage(res: WorkerResult, msg: ResultMessage) -> None:
    u: dict[str, Any] = msg.usage or {}
    res.input_tokens += int(u.get("input_tokens") or 0)
    res.output_tokens += int(u.get("output_tokens") or 0)
    res.cache_read_tokens += int(u.get("cache_read_input_tokens") or 0)
    res.cache_write_tokens += int(u.get("cache_creation_input_tokens") or 0)
    res.cost_usd += float(msg.total_cost_usd or 0.0)
    res.turns += msg.num_turns
