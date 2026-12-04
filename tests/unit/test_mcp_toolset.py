"""The demo MCP server exposes exactly the 4 read-only tools."""

from __future__ import annotations

import pytest

from lma.mcp_server.server import DEMO_TOOLS, build_server


async def test_demo_toolset_is_four_read_only_tools() -> None:
    tools = await build_server("demo", DEMO_TOOLS).list_tools()
    assert sorted(t.name for t in tools) == sorted(DEMO_TOOLS)
    for t in tools:
        assert t.annotations is not None
        assert t.annotations.read_only_hint is True
        assert t.annotations.destructive_hint is False


async def test_full_toolset_and_unknown_tool() -> None:
    assert len(await build_server("demo").list_tools()) == 10
    with pytest.raises(ValueError, match="unknown tools"):
        build_server("demo", ["drop_database"])
