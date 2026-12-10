"""Core packages stay framework-independent (CLAUDE.md: orchestration and workers)."""

from __future__ import annotations

import ast
from pathlib import Path

LMA = Path(__file__).resolve().parents[2] / "lma"
CORE = [
    "ir",
    "ingest",
    "adapters",
    "graph",
    "mcp_server",
    "gateway",
    "paths",
    "targets",
    "evals",
    "planning",
    "migrate",
    "verification",
    "memory",
    "skills",
    "envresolver",
    "delivery",
    "modeb",
    "optimize",
    "summarise",
    "frontend",
]
FORBIDDEN = ("langgraph", "langchain", "langchain_core", "claude_agent_sdk")


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            out.add(node.module.split(".")[0])
    return out


def test_core_has_no_framework_imports() -> None:
    bad = []
    for pkg in CORE:
        for f in (LMA / pkg).rglob("*.py"):
            hits = _imports(f) & set(FORBIDDEN)
            if hits:
                bad.append(f"{f.relative_to(LMA.parent)}: {sorted(hits)}")
    assert not bad, "framework imports in core:\n" + "\n".join(bad)
