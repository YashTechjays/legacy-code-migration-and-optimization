"""Lightweight stdio entry point (no CLI/agent imports): what workers spawn.

python -m lma.mcp_server --project demo [--demo] [--without TOOL ...]
"""

from __future__ import annotations

import argparse

from lma.mcp_server.server import ALL_TOOLS, DEMO_TOOLS, build_server


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m lma.mcp_server")
    ap.add_argument("--project", "-p", required=True)
    ap.add_argument("--demo", action="store_true", help="only the 4 demo-slice tools")
    ap.add_argument("--without", action="append", default=[], metavar="TOOL",
                    help="do not expose this tool (repeatable; weakened-agent eval)")  # fmt: skip
    a = ap.parse_args(argv)
    only: tuple[str, ...] | None = DEMO_TOOLS if a.demo else None
    if a.without:
        only = tuple(t for t in (only or ALL_TOOLS) if t not in a.without)
    build_server(a.project, only).run("stdio")


if __name__ == "__main__":
    main()
