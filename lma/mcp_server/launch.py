"""How to start the lma MCP server as a stdio subprocess (shared by every MCP client)."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from dataclasses import dataclass

from lma.config import REPO_ROOT


@dataclass(frozen=True)
class StdioLaunch:
    command: str
    args: list[str]
    cwd: str


def stdio_launch(project: str, demo_tools: bool = True, without: Sequence[str] = ()) -> StdioLaunch:
    """`without` names tools the server must not expose (the weakened-agent eval)."""
    args = ["-m", "lma.mcp_server", "--project", project]
    if demo_tools:
        args.append("--demo")
    for name in without:
        args += ["--without", name]
    return StdioLaunch(command=sys.executable, args=args, cwd=str(REPO_ROOT))
