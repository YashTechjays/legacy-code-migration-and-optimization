"""F2 rung 6 plumbing in real Docker + Playwright, no cloud: FakeHost stands in for the VM
(build / serve / tunnel are scripted); the tunnel's local end is an HTTP server on this
machine. The legacy side is browsed through the loopback forwarder exactly as with a real
VM; the new side is a second forwarder in place of the render container. Identical pages
must pass; a changed page (negative control) must fail."""

from __future__ import annotations

import http.server
import socket
import subprocess
import threading
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from lma.envresolver.resolve import image_present
from lma.modeb.stack import PY_IMAGE
from lma.uiport.parity import LegacyUi, run_rung6
from lma.uiport.render import RenderResult
from lma.winhost.fake import FakeHost
from lma.winhost.forward import start_forwarder

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not (image_present(PY_IMAGE) and image_present("lma-ui:1")), reason="images not built"
    ),
]
PAGE = """<html><head><title>Catalog</title></head><body><h1>{h}</h1>
<form method="post" action="/Catalog/Create"><input name="Name" required>
<input type="submit" value="Create"></form><a href="/Catalog/Details/1">Details</a>
</body></html>"""


def _server(heading: str) -> tuple[http.server.HTTPServer, int]:
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            body = PAGE.format(h=heading).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_a: object) -> None:
            pass

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = int(s.getsockname()[1])
    srv = http.server.HTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port


@pytest.fixture
def servers() -> Iterator[Callable[[str], int]]:
    made: list[http.server.HTTPServer] = []

    def make(heading: str) -> int:
        srv, port = _server(heading)
        made.append(srv)
        return port

    yield make
    for s in made:
        s.shutdown()


def _rm(name: str) -> None:
    subprocess.run(["docker", "rm", "-f", name], capture_output=True, check=False)  # noqa: S603,S607


def _rung6(tmp: Path, legacy_port: int, new_port: int) -> dict[str, object]:
    fake = FakeHost(work_root=tmp, files={"C:\\lma\\out": {"build.rc": "0", "serve.status": "200"}})
    ui = LegacyUi(fake, tmp, "eShop.sln", "src/eShop", {}, tunnel_port=legacy_port,
                  forwarder=lambda p, t: start_forwarder(p, t, name="lma-win-it-legacy"),
                  remove=_rm)  # fmt: skip

    def render_new(cb: Callable[[str, int], None]) -> RenderResult:
        name = start_forwarder(5080, new_port, name="lma-win-it-new")
        try:
            cb(name, 5080)
        finally:
            _rm(name)
        return RenderResult(True, started=True)

    out = run_rung6(ui, render_new, ["/", "/Catalog/Details/1"], tmp / "parity")
    assert fake.alive == set()
    return out


def test_identical_pages_pass(tmp_path: Path, servers: Callable[[str], int]) -> None:
    out = _rung6(tmp_path, servers("Catalog"), servers("Catalog"))
    assert out["ran"] and out["ok"], out.get("detail")


def test_changed_page_fails(tmp_path: Path, servers: Callable[[str], int]) -> None:
    out = _rung6(tmp_path, servers("Catalog"), servers("Catalogue"))
    assert out["ran"] and not out["ok"]
    assert "0/2 screens identical" in str(out["detail"])
