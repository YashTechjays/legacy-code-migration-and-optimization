"""Lightweight stdio entry point (no CLI/agent imports): what workers spawn.

python -m lma.mcp_server --project demo [--demo]
"""

from __future__ import annotations

import argparse

from lma.mcp_server.server import DEMO_TOOLS, build_server


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m lma.mcp_server")
    ap.add_argument("--project", "-p", required=True)
    ap.add_argument("--demo", action="store_true", help="only the 4 demo-slice tools")
    a = ap.parse_args(argv)
    build_server(a.project, DEMO_TOOLS if a.demo else None).run("stdio")


if __name__ == "__main__":
    main()
