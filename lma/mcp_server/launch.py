"""How to start the lma MCP server as a stdio subprocess (shared by every MCP client)."""

from __future__ import annotations

import sys
from dataclasses import dataclass

from lma.config import REPO_ROOT


@dataclass(frozen=True)
class StdioLaunch:
    command: str
    args: list[str]
    cwd: str


def stdio_launch(project: str, demo_tools: bool = True) -> StdioLaunch:
    args = ["-m", "lma.mcp_server", "--project", project]
    if demo_tools:
        args.append("--demo")
    return StdioLaunch(command=sys.executable, args=args, cwd=str(REPO_ROOT))
