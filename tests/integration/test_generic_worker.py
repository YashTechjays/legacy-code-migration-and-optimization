"""GenericWorker end to end against the real lma MCP server (stdio) and Neo4j, with a
scripted chat model so no provider key is needed. Needs `make up` + demo ingested."""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage

from lma.agents.workers.base import WorkerTask
from lma.agents.workers.generic import GenericWorker

pytestmark = pytest.mark.integration


class ScriptedModel(FakeMessagesListChatModel):
    def bind_tools(self, tools: Any, **kwargs: Any) -> ScriptedModel:  # type: ignore[override]
        return self


async def test_generic_worker_uses_the_same_mcp_tools() -> None:
    model = ScriptedModel(responses=[
        AIMessage(content="", tool_calls=[
            {"name": "find_db_usage", "args": {"table": "orders"}, "id": "c1"}]),
        AIMessage(content="place_order writes orders [shop-web/checkout.php:L12-L12]"),
    ])  # fmt: skip
    seen: list[dict[str, Any]] = []
    w = GenericWorker("fake:scripted", chat_model=model)
    res = await w.run(WorkerTask(project="demo", system_prompt="s", prompt="q"), seen.append)
    assert res.text.endswith("[shop-web/checkout.php:L12-L12]")
    assert [c["tool"] for c in res.tool_calls] == ["find_db_usage"] and seen == res.tool_calls
    assert res.tool_calls[0]["latency_ms"] is not None and res.tool_calls[0]["error"] is None
    assert {"repo": "shop-web", "path": "checkout.php", "line_start": 12, "line_end": 12} in (
        res.evidence
    )
