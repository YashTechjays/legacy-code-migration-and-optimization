"""F2 rung 6 (UI parity) with the Windows host: the legacy MVC 5 app under IIS on the VM
and the migrated ASP.NET Core app in the render container, the same pages captured by
the same Playwright driver (lma/frontend/driver.mjs) and compared with
lma.verification.ui_parity (text, forms, links, screenshot).

Both sides are browsed at http://127.0.0.1:5080: the migrated app listens there in its
container; the legacy app is reached through the SSH tunnel and a loopback forwarder
container listening on the same port. Same origin on both sides, so absolute links and
form actions compare equal. The pages are those the render check reached on the new side
(HTTP 200), at most `limit`. Only used when a Windows host is configured and the run
asked for it (`lma ui-port --windows-host`); otherwise rung 6 stays "not run".
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from lma.modeb.stack import docker
from lma.uiport.render import HOSTNAME, PORT, RenderResult
from lma.verification.ui_parity import compare_all, mask_machine, rung6_detail
from lma.winhost.base import HostError, WindowsHost
from lma.winhost.forward import start_forwarder
from lma.winhost.jobs import changed_tables, served_legacy_app

Browse = Callable[[str, Path, str, list[dict[str, Any]], Path | None], list[dict[str, Any]]]


def default_browse(
    app: str, work: Path, base_url: str, cases: list[dict[str, Any]], baseline: Path | None
) -> list[dict[str, Any]]:
    from lma.frontend.stack import UiStack

    return UiStack().browse(app, work, base_url, cases, baseline=baseline)


def remove_container(name: str) -> None:
    docker(["rm", "-f", name], check=False)


def page_cases(pages: list[str], limit: int = 20) -> list[dict[str, Any]]:
    """Driver cases for page URLs (path + query), ids stable and file-name safe."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for url in pages:
        u = urlsplit(url)
        key = u.path + ("?" + u.query if u.query else "")
        if key in seen:
            continue
        seen.add(key)
        cid = re.sub(r"[^A-Za-z0-9]+", "-", key).strip("-").lower() or "root"
        out.append({"id": f"p{len(out):02d}-{cid}"[:80], "path": u.path or "/",
                    "query": dict(parse_qsl(u.query, keep_blank_values=True))})  # fmt: skip
        if len(out) >= limit:
            break
    return out


@dataclass
class LegacyUi:
    """The legacy UI on the Windows host, captured page by page."""

    host: WindowsHost
    legacy_root: Path  # the legacy checkout (cutoff), pushed to the VM
    solution: str
    project_dir: str
    settings: dict[str, str] = field(default_factory=dict)
    tunnel_port: int = 18080
    browse: Browse = default_browse
    forwarder: Callable[[int, int], str] = start_forwarder
    remove: Callable[[str], None] = remove_container
    machine: str = ""  # the VM's computer name, known after capture()
    database: bool = False  # serve against SQL Server on the VM (the app's own database)
    db: dict[str, Any] = field(default_factory=dict)  # names, notes, snapshot after capture

    def capture(self, cases: list[dict[str, Any]], work: Path) -> list[dict[str, Any]]:
        with served_legacy_app(
            self.host,
            self.legacy_root,
            self.solution,
            self.project_dir,
            self.settings,
            self.tunnel_port,
            purpose="f2-rung6",
            site_port=PORT,  # IIS on the port the browser uses: absolute links stay valid
            database=self.database,
        ) as app:
            self.machine = app.machine
            before = app.db_snapshot("before") if self.database else {}
            fwd = self.forwarder(PORT, app.local_port)
            try:
                caps = self.browse(fwd, work, f"http://127.0.0.1:{PORT}", cases, None)
            finally:
                self.remove(fwd)
            if self.database:
                after = app.db_snapshot("after")
                # page views are reads: a table that changed here is worth a look
                self.db = {"databases": app.databases, "notes": app.db_notes,
                           "before_capture": before, "after_capture": after,
                           "changed_by_capture": changed_tables(before, after)}  # fmt: skip
            return caps


def run_rung6(
    legacy: LegacyUi,
    render_new: Callable[[Callable[[str, int], None]], RenderResult],
    pages: list[str],
    work: Path,
    *,
    limit: int = 20,
) -> dict[str, Any]:
    """Capture legacy, then new (with the legacy screenshots as baseline), compare."""
    cases = page_cases(pages, limit)
    if not cases:
        return {"ran": False, "reason": "no page rendered on the new side: nothing to compare"}
    try:
        old = legacy.capture(cases, work / "legacy")
    except HostError as e:
        return {"ran": False, "reason": f"Windows host: {e}"}
    new: list[dict[str, Any]] = []

    def capture_new(app: str, port: int) -> None:
        new.extend(legacy.browse(app, work / "new", f"http://127.0.0.1:{port}", cases,
                                 work / "legacy" / "out"))  # fmt: skip

    r = render_new(capture_new)
    if not new:
        return {"ran": False, "reason": "the migrated app was not captured: "
                + "; ".join(r.failures()[:2])}  # fmt: skip
    # a page that prints its machine name differs by construction; mask those two names only
    names = [legacy.machine, HOSTNAME]
    rep = compare_all(mask_machine(old, names), mask_machine(new, names))
    return {"ran": True, "ok": rep["total"] > 0 and rep["passed"] == rep["total"],
            "detail": rung6_detail(rep) + f"; legacy on the Windows host ({legacy.host.label})",
            "report": rep, "cases": rep["cases"], "pages": cases,
            "masked_machine_names": [n for n in names if n]}  # fmt: skip
