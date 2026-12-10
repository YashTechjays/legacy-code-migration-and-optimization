"""The demo MCP server exposes exactly the read-only DEMO_TOOLS (5 graph tools + load_skill)."""

from __future__ import annotations

import pytest

from lma.mcp_server.server import DEMO_TOOLS, build_server


async def test_demo_toolset_is_read_only() -> None:
    tools = await build_server("demo", DEMO_TOOLS).list_tools()
    assert sorted(t.name for t in tools) == sorted(DEMO_TOOLS)
    for t in tools:
        assert t.annotations is not None
        assert t.annotations.readOnlyHint is True
        assert t.annotations.destructiveHint is False


async def test_full_toolset_and_unknown_tool() -> None:
    assert len(await build_server("demo").list_tools()) == 16  # + list_skills, load_skill (D30)
    with pytest.raises(ValueError, match="unknown tools"):
        build_server("demo", ["drop_database"])


def test_redact_obj_walks_nested_strings() -> None:
    from lma.gateway.redact import redact_obj

    obj = {"hits": [{"text": "$checkout_api_key = 'ck_live_9fQ2mX7pL4vT8rW1zY6nB3hJ';", "line": 8}]}
    out, n = redact_obj(obj)
    assert n >= 1 and "ck_live_9fQ2" not in out["hits"][0]["text"] and out["hits"][0]["line"] == 8
