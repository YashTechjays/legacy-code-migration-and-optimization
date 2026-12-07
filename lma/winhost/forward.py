"""A loopback forwarder container: makes the legacy app on the Windows VM look local.

The SSH tunnel listens on this machine's 127.0.0.1:<tunnel port>. The Mode B case driver
and the Playwright browser both run in Docker sharing an app container's loopback
(`--network container:<app>`) and talk to http://127.0.0.1:<port>. This container is that
"app": a small asyncio TCP proxy on 127.0.0.1:<port> inside it, forwarding to the tunnel
through host.docker.internal. Same origin as the migrated app, so links and form actions
compare equal. Image: lma-python:3.12 (already used by Mode B), no extra packages.
"""

from __future__ import annotations

import secrets
import time

from lma.modeb.stack import LIMITS, PY_IMAGE, StackError, docker, docker_logs

FORWARD_PY = """
import asyncio, sys
lp, host, tp = int(sys.argv[1]), sys.argv[2], int(sys.argv[3])
async def pipe(r, w):
    try:
        while True:
            data = await r.read(65536)
            if not data:
                break
            w.write(data)
            await w.drain()
    except OSError:
        pass
    finally:
        w.close()
async def handle(r, w):
    try:
        tr, tw = await asyncio.open_connection(host, tp)
    except OSError:
        w.close()
        return
    await asyncio.gather(pipe(r, tw), pipe(tr, w))
async def main():
    srv = await asyncio.start_server(handle, "127.0.0.1", lp)
    print("lma-forward ready", flush=True)
    async with srv:
        await srv.serve_forever()
asyncio.run(main())
"""


def forwarder_argv(
    name: str, listen_port: int, tunnel_port: int, image: str = PY_IMAGE
) -> list[str]:
    return ["run", "-d", "--name", name, "--pull", "never",
            "--add-host", "host.docker.internal:host-gateway", *LIMITS,
            image, "python", "-c", FORWARD_PY, str(listen_port), "host.docker.internal",
            str(tunnel_port)]  # fmt: skip


def start_forwarder(
    listen_port: int, tunnel_port: int, *, name: str | None = None, wait_s: float = 30.0
) -> str:
    """Start the forwarder and wait until it listens; returns the container name (remove
    it with `docker rm -f`)."""
    name = name or f"lma-win-fwd-{secrets.token_hex(4)}"
    docker(forwarder_argv(name, listen_port, tunnel_port))
    deadline = time.monotonic() + wait_s
    while "lma-forward ready" not in docker_logs(name):
        if time.monotonic() > deadline:
            docker(["rm", "-f", name], check=False)
            raise StackError("the loopback forwarder did not start")
        time.sleep(0.5)
    return name
