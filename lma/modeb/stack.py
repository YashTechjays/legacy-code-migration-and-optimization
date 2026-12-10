"""Stand-in runtime for recording and replaying behaviour (Mode B), all in Docker, no
network anywhere:

    db       mariadb (synthetic data), reachable only through a unix socket in a shared
             volume mounted at /run/mysqld in every container
    app      the legacy app (php -S on 127.0.0.1) or the migrated app (uvicorn on
             127.0.0.1), `--network none`
    driver   lma-python container sharing the app container's network namespace
             (`--network container:<app>`): sends the cases over loopback, resets and
             snapshots the database between cases

For a .NET Framework app on the Windows host the database is the app's own SQL Server
database on the VM instead (lma.modeb.sqlserver: gateway + link containers, no MariaDB).

The database runs with `--skip-grant-tables` after initialisation, so the legacy code's
own credentials are never needed or copied (any user/password is accepted on the socket).
Legacy code connecting to `localhost` uses the socket (PHP's default for localhost).
"""

from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lma.modeb.sqlserver import DB_PY, LINK_PY, MSSQL_PORT, SQL_SOCKET
from lma.modeb.tls import CA_FILE, php_trust_flags, python_trust_env

DB_IMAGE = "mariadb:11.4"
PY_IMAGE = "lma-python:3.12"
PROXY_IMAGE = "nginx:1.27-alpine"
SOCKET_DIR = "/run/mysqld"
SMTP_PORT = 2525  # the driver's mail catcher, on the app's loopback
# Shared with the driver at /lma: PHP session files (session.save_path) and captured mail.
SENDMAIL_SH = '#!/bin/sh\ncat > "$(mktemp /lma/mail/m.XXXXXXXX)"\n'
TLS_DIR = "/lma/tls"  # the run's throwaway CA + host certs (lma.modeb.tls), in the work dir
CA_IN_CONTAINER = f"{TLS_DIR}/{CA_FILE}"


def prepare_work(work: Path) -> None:
    """Folders the driver and the app share: the session store and the mail drop."""
    for d in ("sessions", "mail"):
        (work / d).mkdir(parents=True, exist_ok=True)
    sh = work / "sendmail.sh"
    sh.write_text(SENDMAIL_SH)
    sh.chmod(0o755)


def host_args(hosts: list[str] | None) -> list[str]:
    """Other services' host names point at loopback, where the driver's stubs listen."""
    return [x for h in hosts or [] for x in ("--add-host", f"{h}:127.0.0.1")]


LIMITS = ["--memory", "1g", "--cpus", "1", "--pids-limit", "256"]


class StackError(RuntimeError):
    pass


def docker(
    args: list[str],
    timeout: int = 300,
    check: bool = True,
    stdin: str | None = None,
    env: dict[str, str] | None = None,
) -> str:
    """`env`: variables for the docker client itself; `-e NAME` (no value) hands them on
    to the container, so a secret never appears in an argv."""
    try:
        out = subprocess.run(  # noqa: S603 - fixed docker argv
            ["docker", *args],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            input=stdin,
            env={**os.environ, **env} if env else None,
        )
    except subprocess.TimeoutExpired as e:
        raise StackError(f"docker {' '.join(args[:2])} timed out after {timeout} s") from e
    if check and out.returncode != 0:
        raise StackError(f"docker {' '.join(args[:2])} failed: {(out.stderr or out.stdout)[-600:]}")
    return out.stdout


def docker_logs(name: str) -> str:
    out = subprocess.run(  # noqa: S603
        ["docker", "logs", name],  # noqa: S607
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    return out.stdout + out.stderr


def _run_id() -> str:
    """Random id of one stack. LMA_RUN_TAG (lowercase letters, digits) is put in front, so
    containers and volumes of parallel runs on a shared Docker host can be told apart."""
    tag = os.environ.get("LMA_RUN_TAG", "")
    rid = secrets.token_hex(4)
    return f"{tag}-{rid}" if re.fullmatch(r"[a-z0-9]{1,12}", tag) else rid


@dataclass
class Stack:
    run_id: str = field(default_factory=_run_id)
    containers: list[str] = field(default_factory=list)
    volumes: list[str] = field(default_factory=list)

    @property
    def sock_volume(self) -> str:
        return f"lma-mb-sock-{self.run_id}"

    @property
    def data_volume(self) -> str:
        return f"lma-mb-data-{self.run_id}"

    def _name(self, role: str) -> str:
        return f"lma-mb-{role}-{self.run_id}"

    # ------------------------------------------------------------------ database
    def start_db(self, database: str, init_sql: Path) -> None:
        """Initialise an empty database (schema only), then restart it without grants."""
        for v in (self.sock_volume, self.data_volume):
            docker(["volume", "create", v])
            self.volumes.append(v)
        init = self._name("dbinit")
        docker(
            [
                "run",
                "-d",
                "--name",
                init,
                "--network",
                "none",
                *LIMITS,
                "-e",
                "MARIADB_ALLOW_EMPTY_ROOT_PASSWORD=1",
                "-e",
                f"MARIADB_DATABASE={database}",
                "-v",
                f"{self.data_volume}:/var/lib/mysql",
                "-v",
                f"{self.sock_volume}:{SOCKET_DIR}",
                "-v",
                f"{init_sql.resolve()}:/docker-entrypoint-initdb.d/01-schema.sql:ro",
                DB_IMAGE,
            ]
        )
        self.containers.append(init)
        self._wait_db(init, needs_init=True)
        docker(["stop", "-t", "20", init])
        docker(["rm", init])
        self.containers.remove(init)
        db = self._name("db")
        docker(
            [
                "run",
                "-d",
                "--name",
                db,
                "--network",
                "none",
                *LIMITS,
                "-v",
                f"{self.data_volume}:/var/lib/mysql",
                "-v",
                f"{self.sock_volume}:{SOCKET_DIR}",
                DB_IMAGE,
                "--skip-grant-tables",
                "--character-set-server=utf8mb4",
            ]
        )
        self.containers.append(db)
        self._wait_db(db, needs_init=False)

    def _wait_db(self, name: str, needs_init: bool, timeout_s: int = 120) -> None:
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout_s:
            logs = docker_logs(name)
            ready = "ready for connections" in logs
            if needs_init:
                ready = ready and "init process done" in logs.lower()
            if ready:
                ok = subprocess.run(  # noqa: S603
                    ["docker", "exec", name, "mariadb", "-uroot", "-e", "SELECT 1"],  # noqa: S607
                    capture_output=True,
                    timeout=30,
                    check=False,
                )
                if ok.returncode == 0:
                    return
            time.sleep(1)
        raise StackError(f"database {name} did not start: {docker_logs(name)[-800:]}")

    # ------------------------------------------------------------------ apps
    def start_php(
        self,
        image: str,
        src: Path,
        routes: dict[str, str],
        env: dict[str, str],
        work: Path,
        port: int = 8000,
        hosts: list[str] | None = None,
        php_args: list[str] | None = None,
        tls: bool = False,
    ) -> str:
        """php_args: extra `-d` settings (e.g. loading Xdebug for a traced recording).
        `tls`: the work dir holds this run's CA; curl and the stream wrappers trust it
        (ini flags), so HTTPS calls reach the TLS stubs."""
        work.mkdir(parents=True, exist_ok=True)
        prepare_work(work)
        (work / "routes.json").write_text(json.dumps(routes))
        (work / "router.php").write_text(ROUTER_PHP)
        name = self._name("legacy")
        envs = [x for k, v in env.items() for x in ("-e", f"{k}={v}")]
        docker(
            [
                "run",
                "-d",
                "--name",
                name,
                "--network",
                "none",
                *host_args(hosts),
                *LIMITS,
                *envs,
                "-v",
                f"{src.resolve()}:/src:ro",
                "-v",
                f"{work.resolve()}:/lma",
                "-v",
                f"{self.sock_volume}:{SOCKET_DIR}",
                "-w",
                "/src",
                image,
                "php",
                *(php_args or []),
                "-d",
                "display_errors=0",
                "-d",
                "log_errors=1",
                "-d",
                "error_log=/lma/php-errors.log",
                "-d",
                "session.save_path=/lma/sessions",
                "-d",
                "sendmail_path=/lma/sendmail.sh",
                *(php_trust_flags(CA_IN_CONTAINER) if tls else []),
                "-S",
                f"127.0.0.1:{port}",
                "-t",
                "/src",
                "/lma/router.php",
            ]
        )
        self.containers.append(name)
        return name

    def start_dotnet(
        self,
        image: str,
        app_dir: Path,
        dll: str,
        env: dict[str, str],
        port: int = 8001,
        hosts: list[str] | None = None,
    ) -> str:
        """A published ASP.NET Core app (B2 legacy side), offline, on 127.0.0.1:<port>."""
        name = self._name("legacy")
        envs = [x for k, v in env.items() for x in ("-e", f"{k}={v}")]
        docker(
            [
                "run",
                "-d",
                "--name",
                name,
                "--network",
                "none",
                *host_args(hosts),
                *LIMITS,
                *envs,
                "-v",
                f"{app_dir.resolve()}:/app:ro",
                "-v",
                f"{self.sock_volume}:{SOCKET_DIR}",
                "-w",
                "/app",
                image,
                "dotnet",
                dll,
            ]
        )
        self.containers.append(name)
        return name

    def start_python(
        self,
        app_dir: Path,
        env: dict[str, str],
        port: int = 8001,
        network: str = "none",
        work: Path | None = None,
        hosts: list[str] | None = None,
        tls: bool = False,
        secret_env: dict[str, str] | None = None,
    ) -> str:
        """The migrated app. `network` = container:<name> shares that container's loopback
        (the strangler check runs legacy, new app and proxy side by side, still offline).
        `work` shares the session store and mail catcher with the driver (SESSION_DIR,
        MAIL_HOST/MAIL_PORT), as legacy and new share them during a strangler cut-over.
        `tls`: Python's HTTP clients trust this run's CA (SSL_CERT_FILE, ...).
        `secret_env`: variables handed on by name, never in the argv (a database login)."""
        name = self._name("target")
        mounts: list[str] = []
        if work is not None:
            prepare_work(work)
            mounts = ["-v", f"{work.resolve()}:/lma"]
            env = {"SESSION_DIR": "/lma/sessions", "MAIL_HOST": "127.0.0.1",
                   "MAIL_PORT": str(SMTP_PORT), **env}  # fmt: skip
            if tls:
                env = {**python_trust_env(CA_IN_CONTAINER), **env}
        envs = [x for k, v in env.items() for x in ("-e", f"{k}={v}")]
        docker(
            [
                "run",
                "-d",
                "--name",
                name,
                "--network",
                network,
                *(host_args(hosts) if network == "none" else []),
                *LIMITS,
                *envs,
                *[x for k in sorted(secret_env or {}) for x in ("-e", k)],
                *mounts,
                "-v",
                f"{app_dir.resolve()}:/app:ro",
                "-v",
                f"{self.sock_volume}:{SOCKET_DIR}",
                "-w",
                "/app",
                "-e",
                "PYTHONDONTWRITEBYTECODE=1",
                PY_IMAGE,
                "python",
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--log-level",
                "warning",
            ],
            env=secret_env,
        )
        self.containers.append(name)
        return name

    def start_proxy(self, conf: Path, network: str) -> str:
        """nginx with the generated strangler config, sharing `network` (container:<name>)."""
        name = self._name("proxy")
        docker(
            [
                "run",
                "-d",
                "--name",
                name,
                "--network",
                network,
                *LIMITS,
                "-v",
                f"{conf.resolve()}:/etc/nginx/conf.d/default.conf:ro",
                PROXY_IMAGE,
            ]
        )
        self.containers.append(name)
        return name

    def logs(self, name: str) -> str:
        return docker_logs(name)[-4000:]

    def stop_app(self, name: str) -> None:
        docker(["rm", "-f", name], check=False)
        if name in self.containers:
            self.containers.remove(name)

    # ------------------------------------------------------------------ driver
    def drive(
        self,
        app: str,
        work: Path,
        payload: dict[str, Any],
        timeout: int = 600,
        env: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Run the case driver next to `app` (shared loopback). Returns its JSON output.
        `env`: values that must not sit in the payload file (the SQL Server login)."""
        (work / "driver.py").write_text(DRIVER_PY)
        (work / "payload.json").write_text(json.dumps(payload))
        name = f"lma-mb-driver-{self.run_id}-{secrets.token_hex(3)}"
        try:
            return self._drive(name, app, work, timeout, env)
        except StackError:
            # a driver that timed out is still running: the docker client was killed, not it
            docker(["rm", "-f", name], timeout=60, check=False)
            raise

    def _drive(
        self, name: str, app: str, work: Path, timeout: int, env: dict[str, str] | None
    ) -> dict[str, Any]:
        out = docker(
            [
                "run",
                "--rm",
                "--name",
                name,
                "--network",
                f"container:{app}",
                *LIMITS,
                *[x for k in sorted(env or {}) for x in ("-e", k)],
                "-v",
                f"{work.resolve()}:/lma",
                "-v",
                f"{self.sock_volume}:{SOCKET_DIR}",
                PY_IMAGE,
                "python",
                "/lma/driver.py",
                "/lma/payload.json",
            ],
            timeout=timeout,
            env=env,
        )
        data: dict[str, Any] = json.loads(out.strip().splitlines()[-1])
        return data

    # ------------------------------------------------------------------ SQL Server
    def start_sql_gateway(self, tunnel_port: int) -> str:
        """The one container with a route out: a unix socket in the socket volume ->
        the SSH tunnel to the VM's SQL Server on this machine (lma.modeb.sqlserver)."""
        if self.sock_volume not in self.volumes:
            docker(["volume", "create", self.sock_volume])
            self.volumes.append(self.sock_volume)
        name = self._name("sqlgw")
        if name in self.containers:  # one per stack
            return name
        docker(["run", "-d", "--name", name, "--pull", "never",
                "--add-host", "host.docker.internal:host-gateway", *LIMITS,
                "-v", f"{self.sock_volume}:{SOCKET_DIR}", PY_IMAGE, "python", "-c", LINK_PY,
                f"unix:{SOCKET_DIR}/{SQL_SOCKET}",
                f"tcp:host.docker.internal:{tunnel_port}"])  # fmt: skip
        self.containers.append(name)
        self._wait_link(name)
        return name

    def start_sql_link(self) -> str:
        """A `--network none` container whose loopback has the database on 1433 (through
        the gateway's socket). The migrated app and the driver join its network."""
        name = self._name("sqllink")
        docker(["run", "-d", "--name", name, "--pull", "never", "--network", "none", *LIMITS,
                "-v", f"{self.sock_volume}:{SOCKET_DIR}", PY_IMAGE, "python", "-c", LINK_PY,
                f"tcp:127.0.0.1:{MSSQL_PORT}", f"unix:{SOCKET_DIR}/{SQL_SOCKET}"])  # fmt: skip
        self.containers.append(name)
        self._wait_link(name)
        return name

    def _wait_link(self, name: str, wait_s: float = 30.0) -> None:
        deadline = time.monotonic() + wait_s
        while "lma-link ready" not in docker_logs(name):
            if time.monotonic() > deadline:
                raise StackError(f"{name} did not start: {docker_logs(name)[-300:]}")
            time.sleep(0.5)

    def close(self) -> None:
        for c in list(self.containers):
            docker(["rm", "-f", c], check=False)
        for v in self.volumes:
            docker(["volume", "rm", "-f", v], check=False)
        self.containers.clear()
        self.volumes.clear()


ROUTER_PHP = r"""<?php
// lma recorder router: maps rewrite patterns (from .htaccess, via the graph) to scripts.
// Traced recordings (opt-in): the driver names the case; one computerized trace per case.
if (isset($_SERVER['HTTP_X_LMA_CASE'])) {
    $lma_case = preg_replace('/[^A-Za-z0-9_.-]/', '_', $_SERVER['HTTP_X_LMA_CASE']);
    unset($_SERVER['HTTP_X_LMA_CASE']);
    if (function_exists('xdebug_start_trace')) {
        $lma_flags = defined('XDEBUG_TRACE_NAKED_FILENAME')
            ? XDEBUG_TRACE_COMPUTERIZED | XDEBUG_TRACE_NAKED_FILENAME : 2;
        xdebug_start_trace('/lma/traces/case-' . $lma_case . '.xt', $lma_flags);
        unset($lma_flags);
    }
    unset($lma_case);
}
$uri = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
$routes = json_decode(file_get_contents('/lma/routes.json'), true);
foreach ($routes as $pattern => $target) {
    if (preg_match('#' . $pattern . '#', ltrim($uri, '/'))) {
        $_SERVER['SCRIPT_NAME'] = '/' . $target;
        $_SERVER['SCRIPT_FILENAME'] = '/src/' . $target;
        chdir(dirname('/src/' . $target));
        require '/src/' . $target;
        return true;
    }
}
return false;
"""

STUBS_PY = r"""
# ---- stubs for the services the endpoint calls (http and https); every call is recorded
import json, ssl, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

calls = []

def norm_body(body, ctype):
    text = body.decode("utf-8", "replace")
    if "json" in ctype:
        try: return json.loads(text)
        except ValueError: return text
    if "form" in ctype or ("=" in text and " " not in text.strip()):
        return {k: v if len(v) > 1 else v[0]
                for k, v in sorted(urllib.parse.parse_qs(text, keep_blank_values=True).items())}
    return text

class Stub(BaseHTTPRequestHandler):
    def _any(self):
        n = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(n) if n else b""
        u = urllib.parse.urlsplit(self.path)
        ctype = (self.headers.get("content-type") or "").split(";")[0].strip()
        host = (self.headers.get("host") or "").split(":")[0].lower()
        calls.append({"method": self.command, "scheme": self.server.scheme, "host": host,
                      "path": u.path, "query": dict(urllib.parse.parse_qsl(u.query)),
                      "body": norm_body(body, ctype)})
        resp = {"status": 200, "content_type": "application/json", "body": "{}"}
        for r in self.server.responses:
            if (r.get("host") in (None, host) and r["path"] == u.path
                    and r.get("method", "ANY") in ("ANY", self.command)):
                resp = r
                break
        out = resp["body"].encode()
        self.send_response(resp["status"])
        self.send_header("Content-Type", resp["content_type"])
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)
    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _any
    def log_message(self, *a): pass

class PlainStub(ThreadingHTTPServer):
    scheme = "http"

class TlsStub(ThreadingHTTPServer):
    # the handshake runs in the request's thread: a client that does not trust the CA is
    # recorded as a call that failed, the stub keeps serving
    scheme = "https"
    ctx = None
    def finish_request(self, request, client_address):
        try:
            request = self.ctx.wrap_socket(request, server_side=True)
        except (ssl.SSLError, OSError) as e:
            calls.append({"tls_error": str(getattr(e, "reason", None) or e)[:160],
                          "port": self.server_address[1]})
            return
        super().finish_request(request, client_address)

def start_stubs(stubs, tls_dir="/lma/tls", bind="127.0.0.1"):
    # one server per port; an HTTPS port picks each host's certificate by SNI
    groups = {}
    for st in stubs:
        groups.setdefault((st["port"], st.get("scheme", "http")), []).append(st)
    servers = []
    for (port, scheme), group in sorted(groups.items()):
        responses = [dict(r, host=st["host"]) for st in group for r in st.get("responses") or []]
        if scheme == "https":
            ctxs = {}
            for st in group:
                c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                c.load_cert_chain(f"{tls_dir}/{st['host']}.pem", f"{tls_dir}/{st['host']}.key.pem")
                ctxs[st["host"]] = c
            def pick(sock, name, _ctx, ctxs=ctxs):
                if name in ctxs: sock.context = ctxs[name]
            first = ctxs[group[0]["host"]]
            first.sni_callback = pick
            srv = TlsStub((bind, port), Stub)
            srv.ctx = first
        else:
            srv = PlainStub((bind, port), Stub)
        srv.responses = responses
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
    return servers
"""

DRIVER_PY = r'''
"""lma case driver: reset + seed the database, prime the session, send each case, then
snapshot and diff the database, read the session back, and collect the calls the app made
to other services (stubbed here, on the app's loopback, over http or https) and the
mail it sent. A case with `steps` sends them first, sharing one cookie jar (a login
flow); each step is recorded like the case itself."""
import email, glob, hashlib, json, os, re, socketserver, sys, threading, time, decimal, datetime
import urllib.parse, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import httpx

p = json.load(open(sys.argv[1]))
SESS, MAIL = "/lma/sessions", "/lma/mail"
# @@DB@@

# ---- PHP session files (serialize_handler=php): key|<serialized value>...
def php_value(b, i):
    t = b[i:i + 1]
    if t == b"N": return None, i + 2
    if t in (b"i", b"d", b"b"):
        j = b.index(b";", i)
        raw = b[i + 2:j].decode()
        v = int(raw) if t == b"i" else float(raw) if t == b"d" else raw == "1"
        return v, j + 1
    if t == b"s":
        j = b.index(b":", i + 2)
        n = int(b[i + 2:j])
        return b[j + 2:j + 2 + n].decode("utf-8", "replace"), j + 2 + n + 2
    if t == b"a":
        j = b.index(b":", i + 2)
        n, k, out = int(b[i + 2:j]), j + 2, {}
        for _ in range(n):
            key, k = php_value(b, k)
            val, k = php_value(b, k)
            out[str(key)] = val
        return out, k + 1
    raise ValueError(f"unsupported session value at {i}: {b[i:i + 20]!r}")

def read_session(path):
    try:
        b = open(path, "rb").read()
    except OSError:
        return {}
    out, i = {}, 0
    while i < len(b):
        j = b.index(b"|", i)
        out[b[i:j].decode()], i = php_value(b, j + 1)
    return out

def write_session(sid, data):
    parts = []
    for k, v in data.items():
        raw = str(v).encode()
        parts.append(k.encode() + b"|s:" + str(len(raw)).encode() + b':"' + raw + b'";')
    with open(f"{SESS}/sess_{sid}", "wb") as f:
        f.write(b"".join(parts))

def clear(d):
    for f in glob.glob(d + "/*"):
        os.remove(f)

# @@STUBS@@
start_stubs(p.get("stubs") or [])

# ---- mail: legacy mail() drops files via sendmail_path; the new app sends over SMTP here
smtp_msgs = []

class Smtp(socketserver.StreamRequestHandler):
    def handle(self):
        def w(s):
            self.wfile.write(s.encode() + b"\r\n")
            self.wfile.flush()
        w("220 lma mail catcher")
        data = None
        while True:
            line = self.rfile.readline()
            if not line: return
            if data is not None:
                if line.rstrip(b"\r\n") == b".":
                    smtp_msgs.append(b"".join(data)); data = None; w("250 ok"); continue
                data.append(line[1:] if line.startswith(b"..") else line); continue
            cmd = line.strip().upper()
            if cmd.startswith(b"EHLO") or cmd.startswith(b"HELO"): w("250 lma")
            elif cmd == b"DATA": data = []; w("354 end with .")
            elif cmd == b"QUIT": w("221 bye"); return
            else: w("250 ok")

def parse_mail(raw):
    m = email.message_from_bytes(raw)
    part = m.get_payload(0) if m.is_multipart() else m
    body = part.get_payload(decode=True) or b""
    return {"to": (m.get("To") or "").strip(), "subject": (m.get("Subject") or "").strip(),
            "body": " ".join(body.decode("utf-8", "replace").split())}

if p.get("mail"):
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    ms = socketserver.ThreadingTCPServer(("127.0.0.1", p.get("smtp_port", 2525)), Smtp)
    threading.Thread(target=ms.serve_forever, daemon=True).start()

base = p["base_url"]
deadline = time.time() + 60
while True:
    try:
        httpx.get(base + "/__lma_ping__", timeout=2)
        break
    except Exception:
        if time.time() > deadline: raise
        time.sleep(0.5)

session_on = bool(p.get("session")) and os.path.isdir(SESS)

def jar_sid(cl):
    for c in cl.cookies.jar:
        if c.name == "PHPSESSID":
            return c.value
    return None

AF = p.get("antiforgery")
_AF_INPUT = re.compile(r"<input\b[^>]*>", re.I)

def af_token(cl):
    """Fetch a token pair from the page that issues it (the cookie lands in the jar) and
    return the form field value: JSON {"token": ...} or the hidden input of an HTML form."""
    r = cl.request("GET", AF["page"]["path"], params=AF["page"].get("query") or None)
    if "json" in r.headers.get("content-type", ""):
        return r.json().get("token")
    for tag in _AF_INPUT.findall(r.text):
        if re.search(r"name\s*=\s*[\"']" + re.escape(AF["field"]) + r"[\"']", tag):
            m = re.search(r"value\s*=\s*[\"']([^\"']*)[\"']", tag)
            return m.group(1) if m else None
    return None

def with_token(cl, req):
    """The request with its anti-forgery field, and what happened ("issued", "missing",
    "wrong", or "no token on the page")."""
    mode = req.get("antiforgery")
    if not AF or not mode:
        return req, None
    tok = af_token(cl)
    if tok is None:
        return req, "no token on the page"
    if mode == "missing":
        return req, "missing"
    form = dict(req.get("form") or {})
    form[AF["field"]] = tok if mode == "valid" else "lma-not-a-token"
    return {**req, "form": form}, "issued" if mode == "valid" else "wrong"

_BINARY = ("image/", "audio/", "video/", "font/", "application/octet-stream",
           "application/pdf", "application/zip")

def body_text(r):
    """The body as text (cut at 200 000 characters), or, for bytes that are not text, a
    line with their length and SHA-256: binary bodies are compared by that."""
    kind = r.headers.get("content-type", "").split(";")[0].strip().lower()
    raw = r.content
    binary = kind.startswith(_BINARY)
    if not binary:
        try:
            raw.decode(r.encoding or "utf-8")
        except (UnicodeDecodeError, LookupError):
            binary = True
    if binary or b"\x00" in raw:
        return f"[binary body: {len(raw)} bytes, sha256 {hashlib.sha256(raw).hexdigest()}]"
    return r.text[:200000]

def send(cl, req, cookies=None, sid=None, label=None):
    """One request: database diff, session after, outbound calls and mail of this request.
    `label`: the case (or case step) id a traced recording names its trace file after."""
    req, token = with_token(cl, req)  # before the snapshot: not part of the request
    if os.path.isdir(MAIL): clear(MAIL)
    calls.clear(); smtp_msgs.clear()
    before = snapshot()
    t0 = time.perf_counter()
    if req.get("json_body") is not None:  # raw JSON text (may be malformed on purpose)
        body = {"content": req["json_body"].encode(),
                "headers": {"content-type": "application/json"}}
    else:
        body = {"data": req.get("form") or None}
    at = time.time()
    trace = {"X-LMA-Case": label} if p.get("trace") and label else None
    r = cl.request(req["method"], req["path"], params=req.get("query") or None,
                   cookies=cookies or None, headers=trace, **body)
    ms = round((time.perf_counter() - t0) * 1000, 1)
    after = snapshot()
    diff = {}
    for t in p["tables"]:
        b = [json.dumps(x, sort_keys=True) for x in before[t]]
        a = [json.dumps(x, sort_keys=True) for x in after[t]]
        added = [json.loads(x) for x in a if x not in b]
        removed = [json.loads(x) for x in b if x not in a]
        if added or removed:
            diff[t] = {"added": added, "removed": removed}
    res = {"status": r.status_code,
           "content_type": r.headers.get("content-type", "").split(";")[0].strip(),
           "location": r.headers.get("location"), "body": body_text(r),
           "db_diff": diff, "ms": ms, "upstream": r.headers.get("x-lma-upstream"),
           "at": round(at, 3), "base": base}
    if token:
        res["antiforgery"] = token
    if session_on:
        time.sleep(0.05)  # PHP writes the session at request shutdown
        cur = jar_sid(cl) or sid  # a cookie the app set (login, regenerated id) wins
        files = [f"{SESS}/sess_{cur}"] if cur else sorted(glob.glob(SESS + "/sess_*"))
        res["session_after"] = read_session(files[0]) if files else {}
    if p.get("stubs"):
        res["outbound"] = list(calls)
    if p.get("mail"):
        dropped = sorted(glob.glob(MAIL + "/*"), key=os.path.getmtime)
        res["mail"] = ([parse_mail(open(f, "rb").read()) for f in dropped]
                       + [parse_mail(m) for m in smtp_msgs])
    return res

results = []
with httpx.Client(base_url=base, timeout=30, follow_redirects=False) as cl:
    for n, case in enumerate(p["cases"]):
        reset()
        cookies, sid = {}, None
        if session_on:
            clear(SESS)
            if case.get("session") is not None:
                sid = f"lmacase{n:04d}"
                write_session(sid, case["session"])
                cookies = {"PHPSESSID": sid}
        cl.cookies.clear()
        steps = []
        for i, st in enumerate(case.get("steps") or []):  # one cookie jar: a step's cookies go on
            one = send(cl, st, label=f"{case['id']}.step{i}")
            steps.append({"method": st["method"], "path": st["path"], **one})
        res = {"id": case["id"], **send(cl, case, cookies, sid, label=case["id"])}
        if case.get("steps"):
            res["steps"] = steps
        results.append(res)
print(json.dumps({"results": results}))
'''
DRIVER_PY = DRIVER_PY.replace("# @@STUBS@@\n", STUBS_PY)  # one script, stubs inside
DRIVER_PY = DRIVER_PY.replace("# @@DB@@\n", DB_PY)  # MariaDB or SQL Server
