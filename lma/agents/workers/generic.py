"""GenericWorker: LangGraph ReAct agent, model-agnostic through the gateway's model routes.

Same MCP tools as ClaudeSDKWorker: one stdio session to the lma MCP server per run,
loaded with langchain-mcp-adapters. An interceptor times and records each tool call.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.interceptors import MCPToolCallRequest, MCPToolCallResult
from langchain_mcp_adapters.tools import load_mcp_tools
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from mcp.types import CallToolResult, TextContent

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
from lma.gateway.base import GatewayError
from lma.gateway.pricing import cost_usd
from lma.gateway.routes import ModelRoute, RouteUnavailable, resolve_route
from lma.log import get_logger
from lma.mcp_server.launch import stdio_launch
from lma.mcp_server.server import DEMO_TOOLS

SERVER = "lma"
log = get_logger(__name__)


MODEL_RETRIES = 6
BUDGET_NOTICE = (
    "[LMA notice: the cost budget for this run is spent. No more tool calls are possible. "
    'Write your final answer now from what you already have; mark the rest "unknown".]'
)
STEP_NOTICE = (
    "[LMA notice: the step limit for this run is reached. No more tool calls are possible. "
    'Write your final answer now from what you already have; mark the rest "unknown".]'
)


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
    model: BaseChatModel, tools: list[BaseTool], system_prompt: str,
    over_budget: Callable[[Sequence[BaseMessage]], bool] | None = None,
    max_turns: int | None = None,
) -> CompiledStateGraph[Any]:  # fmt: skip
    """ReAct loop as a LangGraph StateGraph: model -> (tool calls?) -> tools -> model.
    Once `over_budget(messages)` is true the model is called without tools, so the turn
    after the budget is spent is the final answer (same rule as the gateway loop). The
    same happens on model turn number `max_turns`: the run ends with an answer instead of
    LangGraph's recursion error (found by the Gemini run of the held-out set, 14 Dec 2026)."""
    bound = model.bind_tools(tools)

    async def call_model(state: MessagesState) -> dict[str, list[BaseMessage]]:
        messages = [SystemMessage(system_prompt), *state["messages"]]
        if over_budget is not None and over_budget(state["messages"]):
            reply = await model.ainvoke([*messages, HumanMessage(BUDGET_NOTICE)])
        elif max_turns is not None and model_turns(state["messages"]) >= max_turns - 1:
            reply = await model.ainvoke([*messages, HumanMessage(STEP_NOTICE)])
        else:
            reply = await bound.ainvoke(messages)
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
        seen = self.rec.is_loop(request.name, dict(request.args))
        if seen:  # not executed: the model reads the notice as the tool result
            self.rec.record(request.name, dict(request.args), "", None, LOOP_ERROR)
            notice = TextContent(type="text", text=LOOP_NOTICE.format(n=seen))
            return CallToolResult(content=[notice], isError=False)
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

    def __init__(
        self, model_name: str, *, chat_model: BaseChatModel | None = None,
        tools: Sequence[str] = DEMO_TOOLS,
    ) -> None:  # fmt: skip
        self.tools = tuple(tools)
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

    def _over_budget(self, budget: float | None) -> Callable[[Sequence[BaseMessage]], bool] | None:
        if budget is None:
            return None
        if cost_usd(self.price_model, 0, 0) is None:
            note = "the USD cap cannot be enforced; add the model to pricing.py"
            log.warning("no_price", model=self.price_model, note=note)
            return None
        return lambda messages: (spent_usd(messages, self.price_model) or 0.0) >= budget

    async def run(self, task: WorkerTask, on_tool: ToolCallback | None = None) -> WorkerResult:
        rec = ToolRecorder(on_tool)
        res = WorkerResult(text="", backend=self.backend, model=self.model)
        hidden = [t for t in DEMO_TOOLS if t not in self.tools]
        launch = stdio_launch(task.project, demo_tools=True, without=hidden)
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
            tools = [t for t in tools if t.name in self.tools]
            agent = build_react_graph(
                self.chat_model, tools, task.system_prompt,
                self._over_budget(task.budget_usd), task.max_turns,
            )  # fmt: skip
            out: dict[str, Any] = await agent.ainvoke(
                {"messages": [("user", task.prompt)]},
                config={"recursion_limit": 2 * task.max_turns + 1},
            )
        account(out.get("messages", []), res, self.price_model)
        if task.budget_usd is not None and res.cost_usd >= task.budget_usd:
            res.stop_reason = "budget_exceeded"
        elif res.turns >= task.max_turns:
            res.stop_reason = "max_turns"
        res.tool_calls, res.evidence = rec.calls, rec.evidence
        res.seconds = round(time.monotonic() - t0, 2)
        return res


def model_turns(messages: Sequence[BaseMessage]) -> int:
    return sum(isinstance(m, AIMessage) for m in messages)


def spent_usd(messages: Sequence[BaseMessage], price_model: str) -> float | None:
    """Cost of the model calls so far (None: the model has no price in the table)."""
    scratch = WorkerResult(text="", backend="", model="")
    for m in messages:
        if isinstance(m, AIMessage):
            _add_tokens(m, scratch)
    return cost_usd(price_model, scratch.input_tokens, scratch.output_tokens,
                    scratch.cache_read_tokens, scratch.cache_write_tokens)  # fmt: skip


def _add_tokens(m: AIMessage, res: WorkerResult) -> None:
    u: dict[str, Any] = dict(m.usage_metadata or {})
    details: dict[str, Any] = dict(u.get("input_token_details") or {})
    cache_read = int(details.get("cache_read") or 0)
    cache_write = int(details.get("cache_creation") or 0)
    res.input_tokens += int(u.get("input_tokens") or 0) - cache_read - cache_write
    res.output_tokens += int(u.get("output_tokens") or 0)
    res.cache_read_tokens += cache_read
    res.cache_write_tokens += cache_write


def account(messages: list[BaseMessage], res: WorkerResult, price_model: str) -> None:
    """Turns, tokens, cost (gateway price table) and final text of a finished ReAct run."""
    for m in messages:
        if isinstance(m, AIMessage):
            res.turns += 1
            _add_tokens(m, res)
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
