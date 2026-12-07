"""search_code's source scan: a repo nested inside another is not searched twice."""

from __future__ import annotations

from pathlib import Path

from lma.mcp_server.tools import GraphTools


async def test_nested_repo_files_are_reported_once(tmp_path: Path) -> None:
    store = tmp_path / "catalog"
    (store / "admin").mkdir(parents=True)
    (store / "index.php").write_text("<?php tep_redirect('x');\n")
    (store / "admin" / "orders.php").write_text("<?php tep_redirect('y');\n")
    tools = GraphTools.__new__(GraphTools)
    tools._roots = {"storefront": store, "admin": store / "admin"}
    hits = await tools._text_search(["tep_redirect"])
    assert sorted((h["repo"], h["path"]) for h in hits) == [
        ("admin", "orders.php"),
        ("storefront", "index.php"),
    ]
