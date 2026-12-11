"""Spike: the LMA answerer on the OpenAI Agents SDK instead of LangGraph + our workers.

Not part of the product; nothing in lma/ imports this. Run from the repo root:

    uv run --with openai-agents python docs/evidence/framework-spike/spike.py

Same pieces as `lma ask`: our MCP server over stdio (the 5 graph tools), the answerer system
prompt, and our citation check on the result. Model: Gemini through its OpenAI-compatible
endpoint (the only provider key in .env). What it showed is in README.md next to this file.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from typing import Any

from agents import Agent, OpenAIChatCompletionsModel, Runner, RunState, set_tracing_disabled
from agents.mcp import MCPServerStdio, create_static_tool_filter
from dotenv import dotenv_values
from openai import AsyncOpenAI

from lma.agents.citations import check_citations, iter_evidence, judge
from lma.agents.prompts import ANSWERER_SYSTEM

MODEL = "gemini-3.8-flash"
TOOLS = ["search_code", "get_neighbourhood", "find_db_usage", "find_cross_repo_links",
         "analyze_report"]  # fmt: skip
QUESTIONS = [
    "What touches the orders table across all repos?",
    "Which function does checkout call to send the notification, and is it resolvable?",
]


def unwrap(output: Any) -> Any:
    """The SDK hands an MCP result back as {'type': 'text', 'text': '<our JSON>'} (or a list
    of those). Run 1 of this spike passed that straight to the citation check, which then
    found 0 evidence spans and rejected two correct answers."""
    if isinstance(output, list):
        return [unwrap(o) for o in output]
    if isinstance(output, dict) and output.get("type") == "text":
        output = output.get("text", "")
    if isinstance(output, str):
        try:
            return json.loads(output)
        except json.JSONDecodeError:
            return output
    return output


async def approval_probe(agent: Agent[Any]) -> dict[str, Any]:
    """Pause before a tool call, save the run as JSON, load it again, approve, resume."""
    paused = await Runner.run(agent, "Which code writes to the invoices table?", max_turns=6)
    names = [getattr(i, "name", None) for i in paused.interruptions]
    blob = json.dumps(paused.to_state().to_json())
    state = await RunState.from_json(agent, json.loads(blob))
    for item in state.get_interruptions():
        state.approve(item, always_approve=True)
    done = await Runner.run(agent, state, max_turns=8)
    return {"paused_on": names, "state_json_chars": len(blob),
            "resumed_from_json": bool(done.final_output),
            "interruptions_after_resume": len(done.interruptions)}  # fmt: skip


async def ask(agent: Agent[Any], question: str) -> dict[str, Any]:
    t0 = time.monotonic()
    result = await Runner.run(agent, question, max_turns=12)
    seen: list[dict[str, Any]] = []
    calls: list[str] = []
    for item in result.new_items:
        if item.type == "tool_call_item":
            calls.append(getattr(item.raw_item, "name", "?"))
        elif item.type == "tool_call_output_item":
            seen += list(iter_evidence(unwrap(item.output)))
    answer = str(result.final_output or "")
    report = check_citations(answer, seen)
    accepted, why = judge(report)
    usage = result.context_wrapper.usage
    return {
        "question": question, "seconds": round(time.monotonic() - t0, 1), "tool_calls": calls,
        "evidence_spans": len(seen), "citations_total": report.total,
        "citations_valid": report.valid, "accepted": accepted, "verdict": why,
        "input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
        "answer": answer,
    }  # fmt: skip


async def main() -> None:
    key = dotenv_values(".env").get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if not key:
        sys.exit("GEMINI_API_KEY is not set: spike skipped")
    set_tracing_disabled(True)  # the SDK's default tracing uploads runs to OpenAI
    client = AsyncOpenAI(
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/", api_key=key
    )
    async with MCPServerStdio(
        name="lma",
        params={"command": "uv", "args": ["run", "lma", "mcp", "-p", "demo"]},
        tool_filter=create_static_tool_filter(allowed_tool_names=TOOLS),
        client_session_timeout_seconds=60,
        cache_tools_list=True,
    ) as server:
        agent = Agent(
            name="answerer",
            instructions=ANSWERER_SYSTEM,
            model=OpenAIChatCompletionsModel(model=MODEL, openai_client=client),
            mcp_servers=[server],
        )
        out = [await ask(agent, q) for q in QUESTIONS]
    async with MCPServerStdio(
        name="lma",
        params={"command": "uv", "args": ["run", "lma", "mcp", "-p", "demo"]},
        tool_filter=create_static_tool_filter(allowed_tool_names=TOOLS),
        client_session_timeout_seconds=60,
        require_approval="always",
    ) as gated:
        probe = await approval_probe(
            Agent(name="answerer", instructions=ANSWERER_SYSTEM, mcp_servers=[gated],
                  model=OpenAIChatCompletionsModel(model=MODEL, openai_client=client))
        )  # fmt: skip
    print(json.dumps({"model": MODEL, "results": out, "approval_probe": probe}, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
