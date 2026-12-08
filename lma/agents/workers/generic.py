"""GenericWorker: LangGraph ReAct agent, model-agnostic through the gateway's model routes.

Same MCP tools as ClaudeSDKWorker: one stdio session to the lma MCP server per run,
loaded with langchain-mcp-adapters. An interceptor times and records each tool call.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, SystemMessage
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.interceptors import MCPToolCallRequest, MCPToolCallResult
from langchain_mcp_adapters.tools import load_mcp_tools
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from lma.agents.workers.base import (
    ToolCallback,
    ToolRecorder,
    WorkerResult,
    WorkerTask,
    WorkerUnavailable,
    tool_result_text,
)
from lma.gateway.base import GatewayError
from lma.gateway.pricing import cost_usd
from lma.gateway.routes import ModelRoute, RouteUnavailable, resolve_route
from lma.log import get_logger
from lma.mcp_server.launch import stdio_launch
from lma.mcp_server.server import DEMO_TOOLS

SERVER = "lma"
log = get_logger(__name__)


MODEL_RETRIES = 6


def build_chat_model(route: ModelRoute, **client: Any) -> BaseChatModel:
    """LangChain chat model for a gateway route (the only place provider classes appear).
    `client` goes to the OpenAI-style class (tests pass a mocked `http_async_client`)."""
    key = route.api_key.get_secret_value()
    if route.api_style == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(model_name=route.model, api_key=key, timeout=120, stop=None)  # type: ignore[arg-type]
    from langchain_openai import ChatOpenAI

    cls: type[ChatOpenAI] = ChatOpenAI
    if route.provider == "gemini":
        from lma.agents.workers.gemini_compat import GeminiChatOpenAI

        cls = GeminiChatOpenAI  # keeps thought signatures on tool calls
    # the provider's 429 / 5xx are retried with backoff by the client (default is only 2 tries)
    client.setdefault("max_retries", MODEL_RETRIES)
    return cls(model=route.model, api_key=key, base_url=route.base_url, timeout=120, **client)  # type: ignore[arg-type]


def build_react_graph(
    model: BaseChatModel, tools: list[BaseTool], system_prompt: str
) -> CompiledStateGraph[Any]:
    """ReAct loop as a LangGraph StateGraph: model -> (tool calls?) -> tools -> model."""
    bound = model.bind_tools(tools)

    async def call_model(state: MessagesState) -> dict[str, list[BaseMessage]]:
        reply = await bound.ainvoke([SystemMessage(system_prompt), *state["messages"]])
        return {"messages": [reply]}

    g = StateGraph(MessagesState)
    g.add_node("model", call_model)
    g.add_node("tools", ToolNode(tools))
    g.add_edge(START, "model")
    g.add_conditional_edges("model", tools_condition)
    g.add_edge("tools", "model")
    return g.compile()


class _RecordingInterceptor:
    def __init__(self, rec: ToolRecorder) -> None:
        self.rec = rec

    async def __call__(
        self,
        request: MCPToolCallRequest,
        handler: Callable[[MCPToolCallRequest], Awaitable[MCPToolCallResult]],
    ) -> MCPToolCallResult:
        t0 = time.perf_counter()
        error = None
        try:
            result = await handler(request)
        except Exception as e:
            ms = round((time.perf_counter() - t0) * 1000, 1)
            self.rec.record(request.name, dict(request.args), str(e), ms, type(e).__name__)
            raise
        content = getattr(result, "content", result)
        if getattr(result, "isError", False):
            error = "tool error"
        self.rec.record(request.name, dict(request.args), tool_result_text(content),
                        round((time.perf_counter() - t0) * 1000, 1), error)  # fmt: skip
        return result


class GenericWorker:
    backend = "generic"

    def __init__(self, model_name: str, *, chat_model: BaseChatModel | None = None) -> None:
        if chat_model is None:
            try:
                route = resolve_route(model_name)
            except RouteUnavailable as e:
                raise WorkerUnavailable(str(e)) from e
            except GatewayError as e:
                raise WorkerUnavailable(str(e)) from e
            chat_model = build_chat_model(route)
            self.model = route.label
            self.price_model = route.model
        else:
            self.model = model_name
            self.price_model = model_name.partition(":")[2] or model_name
        self.chat_model = chat_model

    async def run(self, task: WorkerTask, on_tool: ToolCallback | None = None) -> WorkerResult:
        rec = ToolRecorder(on_tool)
        res = WorkerResult(text="", backend=self.backend, model=self.model)
        launch = stdio_launch(task.project, demo_tools=True)
        client = MultiServerMCPClient(
            {
                SERVER: {
                    "transport": "stdio",
                    "command": launch.command,
                    "args": launch.args,
                    "cwd": launch.cwd,
                }
            }
        )
        t0 = time.monotonic()
        async with client.session(SERVER) as session:
            tools = await load_mcp_tools(
                session, tool_interceptors=[_RecordingInterceptor(rec)], server_name=SERVER
            )
            tools = [t for t in tools if t.name in DEMO_TOOLS]
            agent = build_react_graph(self.chat_model, tools, task.system_prompt)
            out: dict[str, Any] = await agent.ainvoke(
                {"messages": [("user", task.prompt)]},
                config={"recursion_limit": 2 * task.max_turns + 1},
            )
        account(out.get("messages", []), res, self.price_model)
        res.tool_calls, res.evidence = rec.calls, rec.evidence
        res.seconds = round(time.monotonic() - t0, 2)
        return res


def account(messages: list[BaseMessage], res: WorkerResult, price_model: str) -> None:
    """Turns, tokens, cost (gateway price table) and final text of a finished ReAct run."""
    for m in messages:
        if isinstance(m, AIMessage):
            res.turns += 1
            u: dict[str, Any] = dict(m.usage_metadata or {})
            details: dict[str, Any] = dict(u.get("input_token_details") or {})
            cache_read = int(details.get("cache_read") or 0)
            cache_write = int(details.get("cache_creation") or 0)
            res.input_tokens += int(u.get("input_tokens") or 0) - cache_read - cache_write
            res.output_tokens += int(u.get("output_tokens") or 0)
            res.cache_read_tokens += cache_read
            res.cache_write_tokens += cache_write
    cost = cost_usd(price_model, res.input_tokens, res.output_tokens,
                    res.cache_read_tokens, res.cache_write_tokens)  # fmt: skip
    if cost is None:
        log.warning("no_price", model=price_model, note="cost counted as 0; add it to pricing.py")
    res.cost_usd = round(cost or 0.0, 6)
    final = next((m for m in reversed(messages) if isinstance(m, AIMessage)), None)
    res.text = _text(final.content).strip() if final is not None else ""


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            c.get("text", "") if isinstance(c, dict) else str(c)
            for c in content
            if not isinstance(c, dict) or c.get("type") == "text"
        )
    return str(content)
