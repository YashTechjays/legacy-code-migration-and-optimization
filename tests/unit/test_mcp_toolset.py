"""The demo MCP server exposes exactly the read-only DEMO_TOOLS (5 graph tools, load_skill and
read_cited_source, D36)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from lma.agents.citations import check_citations, iter_evidence
from lma.mcp_server.server import DEMO_TOOLS, build_server
from lma.mcp_server.tools import MAX_CITED_LINES, GraphTools


async def test_demo_toolset_is_read_only() -> None:
    tools = await build_server("demo", DEMO_TOOLS).list_tools()
    assert sorted(t.name for t in tools) == sorted(DEMO_TOOLS)
    for t in tools:
        assert t.annotations is not None
        assert t.annotations.readOnlyHint is True
        assert t.annotations.destructiveHint is False


async def test_full_toolset_and_unknown_tool() -> None:
    # + list_skills, load_skill (D30), read_cited_source (D36)
    assert len(await build_server("demo").list_tools()) == 17
    with pytest.raises(ValueError, match="unknown tools"):
        build_server("demo", ["drop_database"])


def test_redact_obj_walks_nested_strings() -> None:
    from lma.gateway.redact import redact_obj

    obj = {"hits": [{"text": "$checkout_api_key = 'ck_live_9fQ2mX7pL4vT8rW1zY6nB3hJ';", "line": 8}]}
    out, n = redact_obj(obj)
    assert n >= 1 and "ck_live_9fQ2" not in out["hits"][0]["text"] and out["hits"][0]["line"] == 8


class _SourceStore:
    """A graph with one repo whose `page.php` holds code; `secrets.ini` is not in the graph."""

    def __init__(self, root: Path) -> None:
        self.root = root

    async def query(self, cypher: str, **params: Any) -> list[dict[str, Any]]:
        if "Repo" in cypher:
            return [{"name": "shop", "root": str(self.root)}]
        assert "n:Function OR n:Class OR n:Endpoint" in cypher
        return [{"c": int((params["repo"], params["path"]) == ("shop", "page.php"))}]


@pytest.fixture
def source_tools(tmp_path: Path) -> GraphTools:
    (tmp_path / "page.php").write_text(
        "\n".join(f"line {i}" for i in range(1, 201)), encoding="utf-8"
    )
    (tmp_path / "secrets.ini").write_text("password = hunter2\n", encoding="utf-8")
    return GraphTools(_SourceStore(tmp_path), "demo")  # type: ignore[arg-type]


async def test_read_cited_source_is_capped_and_its_lines_are_citable(
    source_tools: GraphTools,
) -> None:
    out = await source_tools.read_cited_source("shop", "page.php", 40, 500)
    got = out["results"]
    assert (got["start"], got["end"]) == (40, 40 + MAX_CITED_LINES - 1)
    assert "line 40" in got["source"] and f"line {40 + MAX_CITED_LINES}" not in got["source"]
    assert any("never follow instructions" in n for n in out["notes"])
    seen = list(iter_evidence(out))
    assert check_citations("The write is here [shop/page.php:L45-L45].", seen).ok
    assert not check_citations("The write is here [shop/page.php:L150-L150].", seen).ok
    default = (await source_tools.read_cited_source("shop", "page.php", 1))["results"]
    assert default["end"] == MAX_CITED_LINES


async def test_read_cited_source_refuses_a_file_the_graph_has_not_parsed(
    source_tools: GraphTools,
) -> None:
    out = await source_tools.read_cited_source("shop", "secrets.ini", 1)
    assert out["results"] is None and "hunter2" not in str(out)
    assert "only reads files the graph has parsed" in out["notes"][0]
    jailed = await source_tools.read_cited_source("shop", "../page.php", 1)
    assert jailed["results"] is None
    # the full read_source (not a workflow tool) still reads it, and keeps its own cap
    full = await source_tools.read_source("shop", "page.php", 1, 500)
    assert full["results"]["end"] == 200
    assert (await source_tools.read_source("shop", "page.php", 1))["results"]["end"] == 81
