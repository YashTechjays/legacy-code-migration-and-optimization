"""ClaudeFixWorker: the migration fix worker on the Claude Agent SDK.

- Tools: only the unit's tools (lma/migrate/tools.py), served in-process as an MCP server
  named `unit`. No built-in tools (no Bash, no Read/Edit on the host), no user settings,
  no other MCP servers; a PreToolUse hook denies anything else.
- Caps: max turns and a USD budget per session (the loop caps attempts on top).
- Auth: local Claude Code login (API-key variables stripped), as ClaudeSDKWorker.
- Slow tools (build, tests) run in a thread so the session's event loop keeps going.
"""

from __future__ import annotations

import asyncio
import json
import time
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
    create_sdk_mcp_server,
    tool,
)

from lma.config import Settings
from lma.frontend.prompts import F1_SYSTEM
from lma.frontend.prompts import render_task as _render_f1
from lma.frontend.tools import TOOL_SPECS as F1_TOOLS
from lma.gateway.base import GatewayError
from lma.gateway.claude_code import LOGIN_HINT, AuthError, agent_env
from lma.migrate.prompts import FIX_SYSTEM, FIX_TASK, GOALS, render_context
from lma.migrate.worker import FixResult, FixTask
from lma.modeb.prompts import B2_SYSTEM, MODEB_SYSTEM, MODEB_TASK
from lma.modeb.tools import TOOL_SPECS as MODEB_TOOLS
from lma.optimize.prompts import OPT_SYSTEM, OPT_TASK
from lma.optimize.tools import TOOL_SPECS as OPT_TOOLS
from lma.skills.registry import library, worker_prompt

SERVER = "unit"
SKILL_TOOL = (
    "load_skill",
    "Load one skill: step-by-step guidance for a known kind of migration problem. The "
    "skills are listed in your instructions.",
    {"name": {"type": "string"}},
    ["name"],
)
# which skill scope each profile's worker sees (lma/skills/registry.py)
SKILL_SCOPE = {"dotnet": "dotnet", "modeb": "modeb"}
_STR = {"type": "string"}
_INT = {"type": "integer"}
_BOOL = {"type": "boolean"}
TOOLS: list[tuple[str, str, dict[str, Any], list[str]]] = [
    (
        "list_files",
        "List files in the repo (optionally under a folder, filtered by a glob like '*.cs').",
        {"folder": _STR, "pattern": _STR},
        [],
    ),
    (
        "read_file",
        "Read a file with line numbers. legacy=true reads the original legacy "
        "version. Returns at most 400 lines from start_line.",
        {"path": _STR, "start_line": _INT, "max_lines": _INT, "legacy": _BOOL},
        ["path"],
    ),
    (
        "search",
        "Regex search over files matching glob (default *.cs); legacy=true searches "
        "the original code.",
        {"pattern": _STR, "glob": _STR, "legacy": _BOOL},
        ["pattern"],
    ),
    (
        "write_file",
        "Create or overwrite a file inside the unit's folder (full content).",
        {"path": _STR, "content": _STR},
        ["path", "content"],
    ),
    (
        "replace_in_file",
        "Replace exact text in a file inside the unit's folder. `old` must "
        "match exactly once (or pass count).",
        {"path": _STR, "old": _STR, "new": _STR, "count": _INT},
        ["path", "old", "new"],
    ),
    (
        "build",
        "Restore (if the .csproj changed) and build the unit on .NET 10. Returns ok "
        "and the compiler errors.",
        {},
        [],
    ),
    (
        "run_tests",
        "Build and run the test projects that cover this unit; returns failures.",
        {},
        [],
    ),
]


def _schema(props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required}


def _render_dotnet(task: FixTask, tools: Any) -> str:
    return FIX_TASK.format(
        unit_name=task.unit_name,
        kind=task.kind,
        unit_path=task.unit_path,
        attempt=task.attempt,
        goal_text=GOALS[task.goal],
        scope=", ".join(tools.scope),
        context=render_context(task.context),
    )


def _render_modeb(task: FixTask, tools: Any) -> str:
    c = task.context
    return MODEB_TASK.format(
        route=task.unit_name,
        script=task.unit_path,
        repo=task.kind,
        attempt=task.attempt,
        visible=c.get("visible", "?"),
        hidden=c.get("hidden", "?"),
        context=render_context(c),
    )


def _render_sql(task: FixTask, tools: Any) -> str:
    return OPT_TASK.format(
        report=task.unit_name,
        objects=task.unit_path,
        attempt=task.attempt,
        context=render_context(task.context),
    )


# profile -> (tool specs, system prompt, task renderer)
PROFILES: dict[str, tuple[list[tuple[str, str, dict[str, Any], list[str]]], str, Any]] = {
    "dotnet": (TOOLS, FIX_SYSTEM, _render_dotnet),
    "modeb": (MODEB_TOOLS, MODEB_SYSTEM, _render_modeb),
    "modeb-b2": (MODEB_TOOLS, B2_SYSTEM, _render_modeb),
    "sql": (OPT_TOOLS, OPT_SYSTEM, _render_sql),
    "f1": (F1_TOOLS, F1_SYSTEM, lambda task, tools: _render_f1(task)),
}


def skill_result(scope: str, name: str, loaded: list[str]) -> dict[str, Any]:
    skill = library(scope).get(name)
    if skill is None:
        return {"error": f"no skill named {name!r}; skills: {', '.join(library(scope))}"}
    loaded.append(skill.name)
    return {"name": skill.name, "version": skill.version, "instructions": skill.body}


def build_server(
    tools: Any, specs: list[tuple[str, str, dict[str, Any], list[str]]] = TOOLS,
    skill_scope: str = "", loaded: list[str] | None = None,
) -> Any:  # fmt: skip
    seen = loaded if loaded is not None else []

    def make(name: str, desc: str, props: dict[str, Any], req: list[str]) -> Any:
        @tool(name, desc, _schema(props, req))
        async def handler(args: dict[str, Any]) -> dict[str, Any]:
            if name == SKILL_TOOL[0]:  # answered here: a skill is ours, not the unit's
                res = skill_result(skill_scope, str(args.get("name", "")), seen)
            else:
                res = await asyncio.to_thread(tools.call, name, dict(args))
            text = json.dumps(res, default=str)
            return {"content": [{"type": "text", "text": text}], "is_error": bool(res.get("error"))}

        return handler

    return create_sdk_mcp_server(SERVER, tools=[make(*t) for t in specs])


class ClaudeFixWorker:
    backend = "claude_sdk"

    def __init__(
        self,
        settings: Settings,
        model: str | None = None,
        effort: str | None = None,
        profile: str = "dotnet",
    ) -> None:
        self.settings = settings
        self.model = model or settings.lma_default_model
        self.effort = effort or settings.lma_effort
        self.profile = profile
        self.specs, self.system, self.render = PROFILES[profile]
        self.skill_scope = SKILL_SCOPE.get(profile, "")
        if self.skill_scope and library(self.skill_scope):
            self.specs = [*self.specs, SKILL_TOOL]
            self.system = worker_prompt(self.system, self.skill_scope)
        self.skills_loaded: list[str] = []
        self._env: dict[str, str] | None = None

    def prepare(self) -> list[str]:
        self._env, warnings = agent_env(self.settings)
        return warnings

    def _options(self, task: FixTask, tools: Any) -> ClaudeAgentOptions:
        allowed = [f"mcp__{SERVER}__{t[0]}" for t in self.specs]

        async def pre(data: HookInput, _id: str | None, _: HookContext) -> HookJSONOutput:
            if str(data.get("tool_name", "")) not in allowed:
                return {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": "only the unit tools are allowed",
                    }
                }
            return {}

        if self._env is None:
            self.prepare()
        return ClaudeAgentOptions(
            model=self.model,
            effort=self.effort,  # type: ignore[arg-type]
            system_prompt=self.system,
            tools=[],
            allowed_tools=allowed,
            mcp_servers={
                SERVER: build_server(tools, self.specs, self.skill_scope, self.skills_loaded)
            },
            strict_mcp_config=True,
            setting_sources=[],
            hooks={"PreToolUse": [HookMatcher(matcher=None, hooks=[pre])]},
            max_turns=task.max_turns,
            max_budget_usd=task.budget_usd,
            env=self._env or {},
            cwd=str(getattr(tools, "tree", None) or getattr(tools, "out", ".")),
        )

    async def fix(self, task: FixTask, tools: Any) -> FixResult:
        res = FixResult(model=self.model)
        t0 = time.monotonic()
        calls0 = len(_calls(tools))
        self.skills_loaded.clear()
        prompt = self.render(task, tools)
        texts: list[str] = []
        try:
            async with ClaudeSDKClient(self._options(task, tools)) as client:
                await client.query(prompt)
                async for msg in client.receive_response():
                    if isinstance(msg, AssistantMessage):
                        if msg.error == "authentication_failed":
                            raise AuthError(f"Claude authentication failed. {LOGIN_HINT}")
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
                        res.cost_usd += float(msg.total_cost_usd or 0.0)
                        res.turns += msg.num_turns
                        if msg.is_error:
                            res.error = f"{msg.subtype}: {(msg.result or '')[:300]}"
                        elif msg.result:
                            texts = [msg.result]
        except AuthError:
            raise
        except GatewayError as e:
            res.error = str(e)
        except Exception as e:
            res.error = f"{type(e).__name__}: {e}"[:500]
        res.summary = "\n".join(texts).strip()[:4000]
        res.tool_calls = len(_calls(tools)) - calls0
        res.skills = sorted(set(self.skills_loaded))
        res.seconds = round(time.monotonic() - t0, 1)
        return res


def _calls(tools: Any) -> list[Any]:
    log = getattr(tools, "log", None)
    return list(log.calls) if log is not None else list(getattr(tools, "calls", []))
