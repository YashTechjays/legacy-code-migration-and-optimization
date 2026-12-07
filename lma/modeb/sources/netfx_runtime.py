"""Legacy runtime for .NET Framework web apps (B2), on the Windows host (lma.winhost).

One VM for the whole recording run: the legacy checkout is pushed, built with MSBuild and
served under IIS on the VM's 127.0.0.1, then reached through an SSH tunnel. For each
endpoint the "app container" the Mode B driver shares is a loopback forwarder
(lma.winhost.forward) on 127.0.0.1:<port>, so the driver is unchanged. `close()` deletes
the VM (run_modeb calls it in its finally).

Only apps without a database provider record here: the synthetic database lives in the
local MariaDB, which the app on the VM cannot use. With a database the source adapter
gates the endpoints (a seeded SQL Server on the host is not built).
"""

from __future__ import annotations

import re
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path

from lma.modeb.spec import EndpointSpec
from lma.modeb.stack import Stack
from lma.winhost.base import WindowsHost
from lma.winhost.forward import start_forwarder
from lma.winhost.jobs import ServedApp, served_legacy_app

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
    _stack: ExitStack | None = None
    _app: ServedApp | None = None

    def _ensure(self) -> ServedApp:
        if self._app is None:
            es = ExitStack()
            try:
                self._app = es.enter_context(served_legacy_app(
                    self.host, self.root, self.solution, self.project_dir, self.settings,
                    self.tunnel_port, purpose="modeb-b2"))  # fmt: skip
            except BaseException:
                es.close()
                raise
            self._stack = es
            self.image = f"windows-host {self.host.label}"
        return self._app

    def start(self, stack: Stack, spec: EndpointSpec, work: Path) -> str:
        app = self._ensure()
        work.mkdir(parents=True, exist_ok=True)
        name = start_forwarder(self.port, app.local_port, name=stack._name("legacy"))
        stack.containers.append(name)
        return name

    def errors(self, stack: Stack, app: str, work: Path) -> str:
        return ""  # IIS logs stay on the VM; the HTTP responses carry the errors

    def close(self) -> None:
        if self._stack is not None:
            self._stack.close()
        self._stack, self._app = None, None
