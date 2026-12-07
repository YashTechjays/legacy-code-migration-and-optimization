"""Docker stand-ins for F1 recording and UI parity, on top of the Mode B stack (same
mariadb socket volume, same `--network none` rule):

    db       mariadb from lma.modeb.stack.Stack; reset to the base data + one data variant
             before each group of cases (`docker exec`, SQL on stdin)
    legacy   the legacy page on its resolved PHP image (php -S on 127.0.0.1:8000), with
             optional read-only overlays (e.g. a stand-in includes/configure.php: the
             installer writes that file at deploy time, it is not in the repo)
    build    lma-ui:1: `tsc --noEmit` (rung 1) then `vite build` of the output repo
             (mounted read-only, built in a scratch copy)
    port     lma-python:3.12 serving the built app and the page data API (server/) on
             127.0.0.1:8001
    browser  lma-ui:1 with Playwright, sharing the app container's loopback
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lma.modeb.stack import LIMITS, PY_IMAGE, ROUTER_PHP, SOCKET_DIR, Stack, StackError, docker

UI_IMAGE = "lma-ui:1"
BROWSER_LIMITS = ["--memory", "2g", "--cpus", "2", "--pids-limit", "512", "--shm-size", "1g"]
DRIVER = Path(__file__).with_name("driver.mjs")
VIEWPORT = {"width": 1280, "height": 900}

BUILD_SH = r"""
set -u
rm -rf /tmp/b && mkdir -p /tmp/b && cp -R /src/. /tmp/b/
rm -rf /tmp/b/node_modules /tmp/b/dist /tmp/b/.git
ln -s "$LMA_UI_MODULES" /tmp/b/node_modules
cd /tmp/b
node_modules/.bin/tsc --noEmit -p tsconfig.json > /out/tsc.log 2>&1; echo $? > /out/tsc.rc
if [ "$(cat /out/tsc.rc)" = "0" ]; then
  node_modules/.bin/vite build --outDir /out/dist --emptyOutDir --logLevel warn > /out/vite.log 2>&1
  echo $? > /out/vite.rc
fi
"""


def image_present(image: str = UI_IMAGE) -> bool:
    out = subprocess.run(  # noqa: S603
        ["docker", "image", "inspect", image],  # noqa: S607
        capture_output=True,
        timeout=60,
        check=False,
    )
    return out.returncode == 0


@dataclass
class UiStack(Stack):
    def _name(self, role: str) -> str:
        return f"lma-f1-{role}-{self.run_id}"

    # ------------------------------------------------------------------ database
    def reset_db(self, database: str, sql: str) -> None:
        """Drop and recreate the database from `sql` (base data + variant)."""
        db = self._name("db")
        head = (
            f"DROP DATABASE IF EXISTS `{database}`; CREATE DATABASE `{database}` "
            f"CHARACTER SET utf8mb4; USE `{database}`;\n"
        )
        docker(["exec", "-i", db, "mariadb", "-uroot"], timeout=300, stdin=head + sql)

    def query(self, database: str, sql: str) -> list[list[str]]:
        db = self._name("db")
        out = docker(
            ["exec", "-i", db, "mariadb", "-uroot", "-N", "-B", database], timeout=120, stdin=sql
        )
        return [ln.split("\t") for ln in out.splitlines()]

    # ------------------------------------------------------------------ legacy
    def start_legacy(
        self,
        image: str,
        src: Path,
        routes: dict[str, str],
        env: dict[str, str],
        work: Path,
        overlays: dict[str, Path] | None = None,
        port: int = 8000,
    ) -> str:
        work.mkdir(parents=True, exist_ok=True)
        (work / "routes.json").write_text(json.dumps(routes))
        (work / "router.php").write_text(ROUTER_PHP)
        name = self._name("legacy")
        envs = [x for k, v in env.items() for x in ("-e", f"{k}={v}")]
        mounts = [
            x
            for rel, host in (overlays or {}).items()
            for x in ("-v", f"{host.resolve()}:/src/{rel.lstrip('/')}:ro")
        ]
        docker(
            ["run", "-d", "--name", name, "--network", "none", *LIMITS, *envs,
             "-v", f"{src.resolve()}:/src:ro", *mounts, "-v", f"{work.resolve()}:/lma",
             "-v", f"{self.sock_volume}:{SOCKET_DIR}", "-w", "/src", image,
             "php", "-d", "display_errors=0", "-d", "log_errors=1",
             "-d", "error_log=/lma/php-errors.log", "-S", f"127.0.0.1:{port}", "-t", "/src",
             "/lma/router.php"]
        )  # fmt: skip
        self.containers.append(name)
        return name

    # ------------------------------------------------------------------ port
    def start_port(self, out_repo: Path, dist: Path, database: str, port: int = 8001) -> str:
        name = self._name("port")
        url = (
            f"mysql+pymysql://root@localhost/{database}"
            f"?unix_socket={SOCKET_DIR}/mysqld.sock&charset=utf8mb4"
        )
        docker(
            ["run", "-d", "--name", name, "--network", "none", *LIMITS,
             "-e", f"DATABASE_URL={url}", "-e", "F1_DIST=/app/dist",
             "-e", "PYTHONDONTWRITEBYTECODE=1",
             "-v", f"{(out_repo / 'server').resolve()}:/app/server:ro",
             "-v", f"{dist.resolve()}:/app/dist:ro",
             "-v", f"{self.sock_volume}:{SOCKET_DIR}", "-w", "/app", PY_IMAGE,
             "python", "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1",
             "--port", str(port), "--log-level", "warning"]
        )  # fmt: skip
        self.containers.append(name)
        return name

    # ------------------------------------------------------------------ browser
    def browse(
        self,
        app: str,
        work: Path,
        base_url: str,
        cases: list[dict[str, Any]],
        baseline: Path | None = None,
        timeout: int = 900,
    ) -> list[dict[str, Any]]:
        """Run the Playwright driver next to `app`; captures land in work/out."""
        work.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DRIVER, work / "driver.mjs")
        payload = {
            "base_url": base_url,
            "viewport": VIEWPORT,
            "cases": cases,
            "out_dir": "/lma/out",
            "baseline_dir": "/baseline" if baseline else None,
        }
        (work / "payload.json").write_text(json.dumps(payload))
        base = ["-v", f"{baseline.resolve()}:/baseline:ro"] if baseline else []
        docker(
            ["run", "--rm", "--network", f"container:{app}", *BROWSER_LIMITS,
             "-v", f"{work.resolve()}:/lma", *base, UI_IMAGE,
             "node", "/lma/driver.mjs", "/lma/payload.json"],
            timeout=timeout,
        )  # fmt: skip
        data: dict[str, Any] = json.loads((work / "out" / "captures.json").read_text())
        results: list[dict[str, Any]] = data["results"]
        return results


def check_ui(out_repo: Path, work: Path) -> dict[str, Any]:
    """Rung 1 for F1: `tsc --noEmit` on the strict tsconfig, then `vite build`. Offline,
    the output repo mounted read-only. The built app lands in work/dist."""
    work.mkdir(parents=True, exist_ok=True)
    for f in ("tsc.rc", "vite.rc", "tsc.log", "vite.log"):
        (work / f).unlink(missing_ok=True)
    argv = [
        "docker", "run", "--rm", "--network", "none", *LIMITS,
        "-v", f"{out_repo.resolve()}:/src:ro", "-v", f"{work.resolve()}:/out",
        UI_IMAGE, "sh", "-c", BUILD_SH,
    ]  # fmt: skip
    try:
        subprocess.run(argv, capture_output=True, text=True, timeout=300, check=False)  # noqa: S603
    except subprocess.TimeoutExpired:
        return {"ok": False, "tsc_ok": False, "build_ok": False, "log": "build timed out"}

    def rc(name: str) -> int | None:
        p = work / name
        return int(p.read_text().strip() or "1") if p.is_file() else None

    def log(name: str) -> str:
        p = work / name
        return p.read_text(errors="replace")[-3000:] if p.is_file() else ""

    tsc, vite = rc("tsc.rc"), rc("vite.rc")
    return {
        "ok": tsc == 0 and vite == 0,
        "tsc_ok": tsc == 0,
        "build_ok": vite == 0,
        "log": (log("tsc.log") + log("vite.log")).strip()
        or ("" if tsc == 0 else "tsc did not run"),
        "dist": str(work / "dist"),
    }


__all__ = ["UI_IMAGE", "StackError", "UiStack", "check_ui", "image_present"]
