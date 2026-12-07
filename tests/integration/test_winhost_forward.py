"""The loopback forwarder (lma/winhost/forward.py) in real Docker, no cloud: an HTTP server
on this machine's 127.0.0.1 stands in for the SSH tunnel's local end. A client container
sharing the forwarder's network namespace (as the Mode B driver and Playwright do) must
reach it at 127.0.0.1:5080. Negative control: the forwarder pointed at a port where
nothing listens must not produce a response."""

from __future__ import annotations

import http.server
import json
import socket
import subprocess
import threading
from collections.abc import Iterator

import pytest

from lma.envresolver.resolve import image_present
from lma.modeb.stack import PY_IMAGE
from lma.winhost.forward import start_forwarder

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not image_present(PY_IMAGE), reason=f"{PY_IMAGE} not built"),
]
BODY = "legacy page via tunnel"


class _H(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.end_headers()
        self.wfile.write(f"{BODY} host={self.headers.get('Host')}".encode())

    def log_message(self, *_a: object) -> None:
        pass


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _fetch(container: str) -> dict[str, object]:
    code = (
        "import urllib.request,json;"
        "r=urllib.request.urlopen('http://127.0.0.1:5080/',timeout=10);"
        "print(json.dumps({'status':r.status,'body':r.read().decode()}))"
    )
    out = subprocess.run(  # noqa: S603
        ["docker", "run", "--rm", "--network", f"container:{container}", PY_IMAGE,  # noqa: S607
         "python", "-c", code],
        capture_output=True, text=True, timeout=120, check=False,
    )  # fmt: skip
    if out.returncode != 0:
        return {"ok": False}
    return {"ok": True, **json.loads(out.stdout.strip().splitlines()[-1])}


@pytest.fixture
def tunnel_end() -> Iterator[int]:
    port = _free_port()
    srv = http.server.HTTPServer(("127.0.0.1", port), _H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield port
    srv.shutdown()


def test_forwarder_reaches_the_tunnel_and_keeps_the_origin(tunnel_end: int) -> None:
    names: list[str] = []
    try:
        names.append(start_forwarder(5080, tunnel_end, name="lma-win-fwd-it-pos"))
        got = _fetch(names[-1])
        assert got["ok"] and got["status"] == 200
        assert got["body"] == f"{BODY} host=127.0.0.1:5080"  # same origin as the new side
        # negative control: nothing listens behind the forwarder
        names.append(start_forwarder(5080, _free_port(), name="lma-win-fwd-it-neg"))
        assert _fetch(names[-1]) == {"ok": False}
    finally:
        for n in names:
            subprocess.run(["docker", "rm", "-f", n], capture_output=True, check=False)  # noqa: S603,S607
