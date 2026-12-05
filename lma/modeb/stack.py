"""Stand-in runtime for recording and replaying behaviour (Mode B), all in Docker, no
network anywhere:

    db       mariadb (synthetic data), reachable only through a unix socket in a shared
             volume mounted at /run/mysqld in every container
    app      the legacy app (php -S on 127.0.0.1) or the migrated app (uvicorn on
             127.0.0.1), `--network none`
    driver   lma-python container sharing the app container's network namespace
             (`--network container:<app>`): sends the cases over loopback, resets and
             snapshots the database between cases

The database runs with `--skip-grant-tables` after initialisation, so the legacy code's
own credentials are never needed or copied (any user/password is accepted on the socket).
Legacy code connecting to `localhost` uses the socket (PHP's default for localhost).
"""

from __future__ import annotations

import json
import secrets
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DB_IMAGE = "mariadb:11.4"
PY_IMAGE = "lma-python:3.12"
PROXY_IMAGE = "nginx:1.27-alpine"
SOCKET_DIR = "/run/mysqld"
LIMITS = ["--memory", "1g", "--cpus", "1", "--pids-limit", "256"]


class StackError(RuntimeError):
    pass


def docker(
    args: list[str], timeout: int = 300, check: bool = True, stdin: str | None = None
) -> str:
    out = subprocess.run(  # noqa: S603 - fixed docker argv
        ["docker", *args],  # noqa: S607
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
        input=stdin,
    )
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


@dataclass
class Stack:
    run_id: str = field(default_factory=lambda: secrets.token_hex(4))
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
    ) -> str:
        work.mkdir(parents=True, exist_ok=True)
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
                "-d",
                "display_errors=0",
                "-d",
                "log_errors=1",
                "-d",
                "error_log=/lma/php-errors.log",
                "-S",
                f"127.0.0.1:{port}",
                "-t",
                "/src",
                "/lma/router.php",
            ]
        )
        self.containers.append(name)
        return name

    def start_python(
        self, app_dir: Path, env: dict[str, str], port: int = 8001, network: str = "none"
    ) -> str:
        """The migrated app. `network` = container:<name> shares that container's loopback
        (the strangler check runs legacy, new app and proxy side by side, still offline)."""
        name = self._name("target")
        envs = [x for k, v in env.items() for x in ("-e", f"{k}={v}")]
        docker(
            [
                "run",
                "-d",
                "--name",
                name,
                "--network",
                network,
                *LIMITS,
                *envs,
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
            ]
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
        self, app: str, work: Path, payload: dict[str, Any], timeout: int = 600
    ) -> dict[str, Any]:
        """Run the case driver next to `app` (shared loopback). Returns its JSON output."""
        (work / "driver.py").write_text(DRIVER_PY)
        (work / "payload.json").write_text(json.dumps(payload))
        out = docker(
            [
                "run",
                "--rm",
                "--network",
                f"container:{app}",
                *LIMITS,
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
        )
        data: dict[str, Any] = json.loads(out.strip().splitlines()[-1])
        return data

    def close(self) -> None:
        for c in list(self.containers):
            docker(["rm", "-f", c], check=False)
        for v in self.volumes:
            docker(["volume", "rm", "-f", v], check=False)
        self.containers.clear()
        self.volumes.clear()


ROUTER_PHP = r"""<?php
// lma recorder router: maps rewrite patterns (from .htaccess, via the graph) to scripts.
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

DRIVER_PY = r'''
"""lma case driver: reset + seed the database, send each case, snapshot, diff."""
import json, sys, time, decimal, datetime
import httpx, pymysql

p = json.load(open(sys.argv[1]))
db = pymysql.connect(unix_socket="/run/mysqld/mysqld.sock", user="root", database=p["database"],
                     autocommit=True, charset="utf8mb4")

def q(sql, args=None):
    with db.cursor() as c:
        c.execute(sql, args)
        return c.fetchall() if c.description else []

def norm(v):
    if isinstance(v, decimal.Decimal): return str(v)
    if isinstance(v, (datetime.date, datetime.datetime)): return v.isoformat(sep=" ")
    if isinstance(v, bytes): return v.decode("utf-8", "replace")
    return v

def snapshot():
    out = {}
    for t in p["tables"]:
        cols = [r[0] for r in q(f"SHOW COLUMNS FROM `{t}`")]
        rows = q(f"SELECT * FROM `{t}` ORDER BY 1")
        out[t] = [dict(zip(cols, map(norm, r))) for r in rows]
    return out

def reset():
    q("SET FOREIGN_KEY_CHECKS=0")
    for t in p["tables"]:
        q(f"TRUNCATE TABLE `{t}`")
    for stmt in p["seed"]:
        q(stmt)
    q("SET FOREIGN_KEY_CHECKS=1")

base = p["base_url"]
deadline = time.time() + 60
while True:
    try:
        httpx.get(base + "/__lma_ping__", timeout=2)
        break
    except Exception:
        if time.time() > deadline: raise
        time.sleep(0.5)

results = []
with httpx.Client(base_url=base, timeout=30, follow_redirects=False) as cl:
    for case in p["cases"]:
        reset()
        before = snapshot()
        t0 = time.perf_counter()
        r = cl.request(case["method"], case["path"], params=case.get("query") or None,
                       data=case.get("form") or None)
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
        results.append({"id": case["id"], "status": r.status_code,
                        "content_type": r.headers.get("content-type", "").split(";")[0].strip(),
                        "location": r.headers.get("location"), "body": r.text[:20000],
                        "db_diff": diff, "ms": ms,
                        "upstream": r.headers.get("x-lma-upstream")})
print(json.dumps({"results": results}))
'''
