"""Render check on the NEW side only: run the migrated web app in Docker and request its
pages. This is not UI parity (rung 6): nothing is compared with the legacy app, which needs
a Windows host. It shows that each page renders (no 5xx) and still offers what the legacy
view offered (form fields, forms, anti-forgery token, validation messages, link texts,
submit buttons), and that the scripts / stylesheets / images it links are served.

- The build output is copied to `run/<slug>/app`; stand-in settings (e.g. the app's own
  mock data switch) are applied to that copy only, never to the source.
- The container runs with `--network none`, memory / CPU / process limits, a unique name,
  and is removed afterwards. Requests are made from inside it (curl in the SDK image), so
  nothing listens on the host.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urldefrag, urlsplit

from lma.migrate.sandbox import SDK_IMAGE
from lma.paths.f2_razor.inventory import Inventory, html_inventory, missing
from lma.uiport.routes import RouteMap, shape

PORT = 5080
HOSTNAME = "lma-render"  # same machine name on every run (pages that print it compare equal)
LIMITS = ["--memory", "2g", "--cpus", "2", "--pids-limit", "512"]
_COPY_SKIP = {"obj", ".git", ".vs", "node_modules", "TestResults", ".lma"}
_ATTR_IN_QUERY = re.compile(r"(?:^|&(?:amp;)?)(?:class|style)=", re.IGNORECASE)
ASSET_EXT = (".css", ".js", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".woff", ".woff2")


@dataclass
class PageCheck:
    url: str
    status: int
    view: str | None = None
    ok: bool = False
    missing: list[dict[str, Any]] = field(default_factory=list)
    error: str = ""
    bytes: int = 0
    renderer: str = ""  # "blazor" when the response came from a Razor component


@dataclass
class RenderResult:
    ran: bool
    reason: str = ""
    started: bool = False
    pages: list[PageCheck] = field(default_factory=list)
    assets: list[dict[str, Any]] = field(default_factory=list)
    views_reached: list[str] = field(default_factory=list)
    views_not_reached: list[str] = field(default_factory=list)
    settings: list[str] = field(default_factory=list)
    log_tail: str = ""
    seconds: float = 0.0
    bodies: dict[str, tuple[int, str]] = field(default_factory=dict, repr=False)

    @property
    def ok(self) -> bool:
        return (
            self.ran
            and self.started
            and bool(self.pages)
            and all(p.ok for p in self.pages)
            and all(a["status"] == 200 for a in self.assets)
        )

    def failures(self) -> list[str]:
        if not self.ran:
            return [f"render check did not run: {self.reason}"]
        if not self.started:
            return ["the app did not start (log tail in the evidence)"]
        out = []
        for p in self.pages:
            if p.ok:
                continue
            if p.status >= 500 or p.status == 0:
                out.append(f"{p.url}: HTTP {p.status} {p.error[:200]}")
            elif p.missing:
                items = ", ".join(f"{m['kind']} '{m['key']}'" for m in p.missing[:8])
                out.append(f"{p.url} ({p.view}): missing or wrong: {items}")
            else:
                out.append(f"{p.url}: HTTP {p.status}")
        bad = [a for a in self.assets if a["status"] != 200]
        if bad:
            out.append(
                "assets not served: "
                + ", ".join(f"{a['url']} ({a['status']})" for a in bad[:10])
                + (f" and {len(bad) - 10} more" if len(bad) > 10 else "")
            )
        return out

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("bodies", None)
        d["ok"] = self.ok
        d["failures"] = self.failures()
        return d


def find_output(project_root: Path, assembly: str) -> Path | None:
    for cfg in ("Debug", "Release"):
        p = project_root / "bin" / cfg / "net10.0" / f"{assembly}.dll"
        if p.is_file():
            return p
    hits = sorted(project_root.glob(f"bin/*/net10.0*/{assembly}.dll"))
    return hits[0] if hits else None


def apply_settings(app: Path, dll: Path, settings: dict[str, str]) -> list[str]:
    """Stand-in settings on the run copy: appSettings in <asm>.dll.config and
    appsettings.json (its AppSettings section if there is one, else top level)."""
    done: list[str] = []
    if not settings:
        return done
    cfg = dll.with_name(dll.name + ".config")
    if cfg.is_file():
        tree = ET.parse(cfg)  # noqa: S314 - our own build output
        root = tree.getroot()
        apps = root.find("appSettings")
        if apps is None:
            apps = ET.SubElement(root, "appSettings")
        for k, v in settings.items():
            el = next((a for a in apps.findall("add") if a.get("key") == k), None)
            if el is None:
                el = ET.SubElement(apps, "add", {"key": k})
            el.set("value", v)
        tree.write(cfg, encoding="utf-8", xml_declaration=True)
        done.append(f"{cfg.name}: " + ", ".join(f"{k}={v}" for k, v in settings.items()))
    for js in (app / "appsettings.json", dll.parent / "appsettings.json"):
        if not js.is_file():
            continue
        try:
            data = json.loads(js.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError:
            continue
        target = data.get("AppSettings") if isinstance(data.get("AppSettings"), dict) else data
        target.update(settings)
        js.write_text(json.dumps(data, indent=2), encoding="utf-8")
        done.append(f"{js.relative_to(app)}: " + ", ".join(f"{k}={v}" for k, v in settings.items()))
    return done


class RenderCheck:
    def __init__(
        self,
        image: str = SDK_IMAGE,
        max_pages: int = 40,
        per_shape: int = 2,
        start_timeout_s: int = 120,
        name_prefix: str = "lma-f2",
        require_header: str | None = None,
    ) -> None:
        self.image = image
        self.max_pages = max_pages
        self.per_shape = per_shape
        self.start_timeout_s = start_timeout_s
        self.name_prefix = name_prefix
        # a header every mapped page must carry (Blazor: the page came from a component,
        # not from an MVC view behind it)
        self.require_header = require_header

    def available(self) -> str | None:
        if shutil.which("docker") is None:
            return "docker not found"
        out = subprocess.run(  # noqa: S603
            ["docker", "image", "inspect", self.image],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        return None if out.returncode == 0 else f"image {self.image} not present"

    # ------------------------------------------------------------------ docker
    def _docker(self, args: list[str], timeout: int = 60) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603 - fixed docker argv, no shell
            ["docker", *args],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            errors="replace",
        )

    def _get(self, name: str, url: str) -> tuple[int, dict[str, str], str]:
        """(status, lower-case headers, body) of one GET from inside the container."""
        target = f"http://127.0.0.1:{PORT}{url}"
        out = self._docker(["exec", name, "curl", "-s", "-i", "--max-time", "30", target], 45)
        head, _, rest = out.stdout.replace("\r\n", "\n").partition("\n\n")
        first = head.split("\n", 1)[0].split()
        status = int(first[1]) if len(first) > 1 and first[1].isdigit() else 0
        headers = {}
        for h in head.split("\n")[1:]:
            k, sep, v = h.partition(":")
            if sep:
                headers[k.strip().lower()] = v.strip()
        return status, headers, rest

    def _curl(self, name: str, url: str, body: bool = True) -> tuple[int, str]:
        target = f"http://127.0.0.1:{PORT}{url}"
        if body:
            status, _, rest = self._get(name, url)
            return status, rest
        out = self._docker(
            ["exec", name, "curl", "-s", "-o", "/dev/null", "-w", "%{http_code}",
             "--max-time", "20", target],
            30,
        )  # fmt: skip
        code = out.stdout.strip()
        return (int(code) if code.isdigit() else 0), ""

    # ------------------------------------------------------------------ run
    def run(
        self,
        *,
        project_root: Path,
        assembly: str,
        run_dir: Path,
        routes: RouteMap,
        expected: dict[str, Inventory],
        settings: dict[str, str] | None = None,
        extra_pages: list[str] | None = None,
        views: list[str] | None = None,
        while_running: Callable[[str, int], None] | None = None,
    ) -> RenderResult:
        """`while_running(container, port)` is called while the app is up (e.g. the
        Playwright capture for UI parity, sharing the container's loopback)."""
        t0 = time.monotonic()
        why = self.available()
        if why:
            return RenderResult(False, why)
        dll = find_output(project_root, assembly)
        if dll is None:
            return RenderResult(False, f"no build output {assembly}.dll under bin/")
        app = run_dir / "app"
        shutil.rmtree(app, ignore_errors=True)
        app.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(
            project_root, app, ignore=lambda _d, names: {n for n in names if n in _COPY_SKIP}
        )
        rdll = app / dll.relative_to(project_root)
        res = RenderResult(True, settings=apply_settings(app, rdll, settings or {}))
        name = f"{self.name_prefix}-{uuid.uuid4().hex[:10]}"
        start = self._start(name, app, rdll)
        if start.returncode != 0:
            res.reason = f"docker run failed: {start.stderr.strip()[:300]}"
            res.ran = False
            return res
        try:
            res.started = self._wait(name)
            if res.started:
                assets = self._crawl(name, res, routes, expected, extra_pages or [])
                for u in assets[:80]:
                    code, _ = self._curl(name, u, body=False)
                    res.assets.append({"url": u, "status": code})
                if while_running is not None:
                    while_running(name, PORT)
        finally:
            logs = self._docker(["logs", "--tail", "200", name], 60)
            res.log_tail = (logs.stdout + logs.stderr)[-6000:]
            self._docker(["rm", "-f", name], 60)
        reached = {p.view for p in res.pages if p.view and p.status == 200}
        res.views_reached = sorted(v for v in reached if v)
        res.views_not_reached = sorted(
            v
            for v in (views or [])
            if v not in reached and not v.rsplit("/", 1)[-1].startswith("_") and "/Shared/" not in v
        )
        res.seconds = round(time.monotonic() - t0, 1)
        return res

    def _start(self, name: str, app: Path, rdll: Path) -> subprocess.CompletedProcess[str]:
        return self._docker(
            ["run", "-d", "--name", name, "--hostname", HOSTNAME, "--pull", "never",
             "--network", "none", *LIMITS,
             "-v", f"{app.resolve()}:/app", "-w", "/app",
             "-e", f"ASPNETCORE_URLS=http://127.0.0.1:{PORT}",
             "-e", "ASPNETCORE_ENVIRONMENT=Production",
             "-e", "DOTNET_CLI_TELEMETRY_OPTOUT=1", "-e", "DOTNET_NOLOGO=1",
             "--entrypoint", "dotnet", self.image, rdll.relative_to(app).as_posix()],
            120,
        )  # fmt: skip

    def snapshot(
        self,
        *,
        app_src: Path,
        assembly: str,
        run_dir: Path,
        urls: list[str],
        settings: dict[str, str] | None = None,
    ) -> tuple[dict[str, tuple[int, str]], str]:
        """GET each URL on another build (the reference): {url: (status, body)}, or ({}, why).
        The build output is copied to `run_dir`, stand-in settings applied to the copy."""
        why = self.available()
        if why:
            return {}, why
        dll = find_output(app_src, assembly)
        if dll is None:
            return {}, f"no build output {assembly}.dll under {app_src.name}/bin"
        app = run_dir
        shutil.rmtree(app, ignore_errors=True)
        app.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(
            app_src, app, ignore=lambda _d, names: {n for n in names if n in _COPY_SKIP}
        )
        rdll = app / dll.relative_to(app_src)
        apply_settings(app, rdll, settings or {})
        name = f"{self.name_prefix}-ref-{uuid.uuid4().hex[:8]}"
        start = self._start(name, app, rdll)
        if start.returncode != 0:
            return {}, f"docker run failed: {start.stderr.strip()[:300]}"
        out: dict[str, tuple[int, str]] = {}
        try:
            if not self._wait(name):
                return {}, "the reference app did not start"
            for u in urls:
                status, _, body = self._get(name, u)
                out[u] = (status, body)
        finally:
            self._docker(["rm", "-f", name], 60)
        return out, ""

    def _wait(self, name: str) -> bool:
        deadline = time.monotonic() + self.start_timeout_s
        while time.monotonic() < deadline:
            st = self._docker(["inspect", "-f", "{{.State.Running}}", name], 30).stdout.strip()
            if st != "true":
                return False
            code, _ = self._curl(name, "/", body=False)
            if code:
                return True
            time.sleep(1.0)
        return False

    def _crawl(
        self,
        name: str,
        res: RenderResult,
        routes: RouteMap,
        expected: dict[str, Inventory],
        extra: list[str],
    ) -> list[str]:
        """Pages requested into `res`; returns the local asset URLs they link."""
        queue: deque[str] = deque(dict.fromkeys([*routes.seeds(), *extra]))
        seen_urls: set[str] = set()
        shapes: dict[str, int] = {}
        assets: dict[str, None] = {}
        while queue and len(res.pages) < self.max_pages:
            url = queue.popleft()
            if url in seen_urls:
                continue
            seen_urls.add(url)
            sh = shape(url)
            if shapes.get(sh, 0) >= self.per_shape:
                continue
            shapes[sh] = shapes.get(sh, 0) + 1
            status, headers, body = self._get(name, url)
            _, _, view = routes.resolve(url)
            pc = PageCheck(url, status, view, bytes=len(body))
            if self.require_header and self.require_header in headers:
                pc.renderer = "blazor"
            res.bodies[url] = (status, body)
            if status == 200:
                page = html_inventory(body)
                if view and view in expected:
                    pc.missing = missing(expected[view], page.inv)
                # html attributes that ended up as route values (an MVC 5 ActionLink
                # overload that binds differently on ASP.NET Core): the link loses its class
                pc.missing += [
                    {"kind": "attr-in-url", "key": h}
                    for h in page.hrefs
                    if _ATTR_IN_QUERY.search(h.split("#")[0].partition("?")[2])
                ]
                if self.require_header and view and not pc.renderer:
                    pc.missing.append(
                        {
                            "kind": "renderer",
                            "key": "not rendered by a component "
                            f"(no {self.require_header} header): an MVC view answered",
                        }
                    )
                pc.ok = not pc.missing
                for href in page.hrefs:
                    u = _local(href)
                    if u and not u.lower().split("?")[0].endswith(ASSET_EXT) and u not in seen_urls:
                        queue.append(u)
                for a in [*page.scripts, *page.styles, *_imgs(body)]:
                    u = _local(a)
                    if u:
                        assets[u] = None
            elif 300 <= status < 400 or status in (400, 404):
                pc.ok = view is None  # a mapped view page should render
                pc.error = "redirect" if status < 400 else "client error"
            else:
                pc.error = _error_excerpt(body)
            res.pages.append(pc)
        return list(assets)


def _local(href: str) -> str | None:
    h = urldefrag(href.strip())[0]
    if not h or h.startswith(("//", "#", "javascript:", "mailto:", "data:")):
        return None
    parts = urlsplit(h)
    if parts.scheme or parts.netloc:
        if parts.netloc not in (f"127.0.0.1:{PORT}", "localhost"):
            return None
        h = parts.path + (f"?{parts.query}" if parts.query else "")
    return h if h.startswith("/") else None


def _imgs(body: str) -> list[str]:
    return re.findall(r"<img\b[^>]*\bsrc\s*=\s*\"([^\"]+)\"", body, re.I)


def _error_excerpt(body: str) -> str:
    text = re.sub(r"<[^>]+>", " ", body)
    return re.sub(r"\s+", " ", text).strip()[:300]
