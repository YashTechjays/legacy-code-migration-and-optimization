"""Legacy runtime for .NET Framework web apps (B2), on the Windows host (lma.winhost).

One VM for the whole recording run: the legacy checkout is pushed, built with MSBuild and
served under IIS on the VM's 127.0.0.1, then reached through an SSH tunnel. For each
endpoint the "app container" the Mode B driver shares is a loopback forwarder
(lma.winhost.forward) on 127.0.0.1:<port>, so the driver is unchanged. `close()` deletes
the VM (run_modeb calls it in its finally).

With `database`, the app runs against its own database on the VM's SQL Server (its
connection strings in the Web.config copy are pointed there). `sandbox_db()` then makes a
SQL login for this run and a second tunnel, and Mode B uses that database as its sandbox
(lma.modeb.sqlserver): the forwarder carries 1433 next to the app's port. Other database
engines are gated by the source adapter.
"""

from __future__ import annotations

import re
import time
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path

from lma.modeb.spec import EndpointSpec
from lma.modeb.sqlserver import MSSQL_PORT, SqlSandbox
from lma.modeb.stack import Stack
from lma.winhost.base import WindowsHost
from lma.winhost.forward import start_forwarder
from lma.winhost.jobs import ServedApp, SqlAccess, served_legacy_app, sql_access
from lma.winhost.scripts import SITE_PORT

WEB_GUIDS = ("349c5851-65df-11da-9384-00065b846f21", "e3e379df-f4c6-4180-9b81-6769533abe47")


def netfx_web_project(root: Path, file: str) -> Path | None:
    """The old-style .csproj nearest above `file` that is an ASP.NET project (web
    application project type GUID, or a System.Web.Mvc / System.Web.Http reference)."""
    d = (root / file).parent
    while True:
        for p in sorted(d.glob("*.csproj")):
            text = p.read_text(encoding="utf-8-sig", errors="replace").lower()
            if any(g in text for g in WEB_GUIDS) or re.search(r"system\.web\.(mvc|http)\b", text):
                return p
        if d == root or root not in d.parents:
            return None
        d = d.parent


def solution_for(root: Path, csproj: Path) -> str | None:
    """The repo-relative .sln that lists `csproj` (the first one, sorted)."""
    want = csproj.relative_to(root).as_posix().lower()
    for sln in sorted(root.rglob("*.sln")):
        base = sln.parent.relative_to(root).as_posix()
        for m in re.finditer(r'"([^"]+\.csproj)"', sln.read_text(errors="replace")):
            rel = m.group(1).replace("\\", "/")
            full = f"{base}/{rel}" if base != "." else rel
            if full.lower() == want:
                return sln.relative_to(root).as_posix()
    return None


@dataclass
class NetfxRuntime:
    host: WindowsHost
    root: Path
    solution: str
    project_dir: str  # repo-relative folder of the web project
    settings: dict[str, str] = field(default_factory=dict)
    port: int = 8001  # same port as the migrated app (absolute URLs compare equal)
    tunnel_port: int = 18081
    image: str = "windows-host"
    database: bool = False  # the app uses SQL Server: serve it against the VM's
    sql_tunnel_port: int = 11433
    _stack: ExitStack | None = None
    _app: ServedApp | None = None
    _sql: SqlAccess | None = None

    def _ensure(self) -> ServedApp:
        if self._app is None:
            es = ExitStack()
            try:
                self._app = es.enter_context(served_legacy_app(
                    self.host, self.root, self.solution, self.project_dir, self.settings,
                    self.tunnel_port, purpose="modeb-b2", database=self.database))  # fmt: skip
            except BaseException:
                es.close()
                raise
            self._stack = es
            self.image = f"windows-host {self.host.label}"
        return self._app

    def sandbox_db(self) -> SqlSandbox | None:
        """The app's database as the Mode B sandbox (None: the app has no database).
        Brings the VM up, so the baseline can be read before the first recording."""
        if not self.database:
            return None
        app = self._ensure()
        if self._sql is None and self._stack is not None:
            self._sql = sql_access(app, self.sql_tunnel_port)
            self._stack.callback(self._sql.close)
        if self._sql is None:
            return None
        return SqlSandbox(self._sql.database, self._sql.user, self._sql.password,
                          self._sql.local_port,
                          label=f"SQL Server on the Windows host ({self.host.label})")  # fmt: skip

    def start(self, stack: Stack, spec: EndpointSpec, work: Path) -> str:
        app = self._ensure()
        work.mkdir(parents=True, exist_ok=True)
        more = [(MSSQL_PORT, self._sql.local_port)] if self._sql is not None else None
        name = start_forwarder(self.port, app.local_port, name=stack._name("legacy"), more=more)
        stack.containers.append(name)
        return name

    @property
    def own_addresses(self) -> list[str]:
        """ASP.NET builds full links from the IIS site's own port on the VM, not from the
        port the request came in on through the tunnel."""
        return [f"http://127.0.0.1:{SITE_PORT}"]

    @property
    def machine(self) -> str:
        return self._app.machine if self._app is not None else ""

    def gone(self) -> str:
        """Why the host can no longer record ("" while it can): the VM deletes itself at
        its time limit, and every later recording would only fail on a dead connection."""
        if self._app is None:
            return ""
        expires = int(self._app.session.labels.get("lma-expires", "0") or 0)
        if expires and time.time() >= expires:
            return ("the Windows host reached its time limit (LMA_WINHOST_MAX_MINUTES) and "
                    "deleted itself before this endpoint: not recorded")  # fmt: skip
        return ""

    def errors(self, stack: Stack, app: str, work: Path) -> str:
        return ""  # IIS logs stay on the VM; the HTTP responses carry the errors

    def close(self) -> None:
        if self._stack is not None:
            self._stack.close()
        self._stack, self._app, self._sql = None, None, None
