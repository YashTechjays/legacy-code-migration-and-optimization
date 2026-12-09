"""The database link chain (lma/modeb/sqlserver.py) in real Docker, no cloud and no SQL
Server: a TCP echo server on this machine's 127.0.0.1 stands in for the SSH tunnel's local
end. A client sharing the `--network none` link container's loopback must reach it on
127.0.0.1:1433 through the gateway's unix socket, and must have no other way out.
Negative control: a gateway pointed at a port where nothing listens answers nothing."""

from __future__ import annotations

import socket
import socketserver
import subprocess
import threading
from collections.abc import Iterator

import pytest

from lma.envresolver.resolve import image_present
from lma.modeb.stack import PY_IMAGE, Stack

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not image_present(PY_IMAGE), reason=f"{PY_IMAGE} not built"),
]


class _Echo(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        self.wfile.write(b"tds:" + self.rfile.readline())


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _client(link: str, code: str) -> tuple[int, str]:
    out = subprocess.run(  # noqa: S603
        ["docker", "run", "--rm", "--network", f"container:{link}", PY_IMAGE,  # noqa: S607
         "python", "-c", code],
        capture_output=True, text=True, timeout=120, check=False,
    )  # fmt: skip
    return out.returncode, out.stdout.strip()


ASK = (
    "import socket;s=socket.create_connection(('127.0.0.1',1433),timeout=10);"
    "s.sendall(b'hello\\n');print(s.makefile().readline().strip())"
)
OUT = "import socket;socket.create_connection(('1.1.1.1',443),timeout=5);print('out')"


@pytest.fixture
def tunnel_end() -> Iterator[int]:
    port = _free_port()
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", port), _Echo)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield port
    srv.shutdown()


def test_link_reaches_the_tunnel_and_nothing_else(tunnel_end: int) -> None:
    stack = Stack()
    try:
        stack.start_sql_gateway(tunnel_end)
        link = stack.start_sql_link()
        assert _client(link, ASK) == (0, "tds:hello")
        rc, out = _client(link, OUT)  # the app's side has no network of its own
        assert rc != 0 and out == ""
    finally:
        stack.close()
    dead = Stack()
    try:
        dead.start_sql_gateway(_free_port())
        rc, out = _client(dead.start_sql_link(), ASK)
        assert out != "tds:hello"
    finally:
        dead.close()
