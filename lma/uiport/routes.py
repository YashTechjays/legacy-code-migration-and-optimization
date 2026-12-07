"""Which URL renders which view: MVC controllers and the conventional route, read from C#.

Deterministic and conservative (regex over the controller source, no model):
- actions: public methods of `*Controller` classes returning a view result, with their
  HTTP-method attributes and parameters;
- the view an action renders: `View("Name")` / `PartialView("Name")` in its body, else the
  action name; looked up in Views/<Controller>/ then Views/Shared/;
- the default route from RouteConfig (`{controller}/{action}/{id}` and its defaults).
Seeds for the render check are the GET actions that need no argument; the rest are found
by following links on the rendered pages.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from pathlib import Path

_CLASS = re.compile(r"\bclass\s+(\w+)Controller\s*:\s*([\w.<>]+)")
_METHOD = re.compile(
    r"((?:\[[^\]]*\]\s*)*)public\s+(?:virtual\s+|override\s+|async\s+)*"
    r"(?:Task\s*<\s*)?(ActionResult|ViewResult|PartialViewResult|IActionResult|"
    r"ActionResult<[^>]+>)\s*>?\s+(\w+)\s*\(([^)]*)\)"
)
_VIEW_CALL = re.compile(r"\b(?:Partial)?View\s*\(\s*\"([^\"]+)\"")
_ANY_VIEW = re.compile(r"\b(?:Partial)?View\s*\(")
_DEFAULTS = re.compile(
    r"defaults\s*:\s*new\s*\{([^}]*)\}|MapControllerRoute\([^)]*pattern\s*:\s*\"([^\"]+)\"", re.S
)


@dataclass
class Action:
    controller: str
    name: str
    file: str
    line: int
    http: str  # GET | POST | ANY
    params: list[str] = field(default_factory=list)
    required: list[str] = field(default_factory=list)
    views: list[str] = field(default_factory=list)  # names returned
    child_only: bool = False
    alias: str | None = None  # [ActionName("...")]
    raw_params: str = ""  # the parameter list as written (attributes included)

    @property
    def action_name(self) -> str:
        return self.alias or self.name

    @property
    def seedable(self) -> bool:
        return self.http in ("GET", "ANY") and not self.required and not self.child_only


@dataclass
class RouteMap:
    default_controller: str = "Home"
    default_action: str = "Index"
    actions: list[Action] = field(default_factory=list)
    view_files: dict[str, str] = field(default_factory=dict)  # lower view key -> path

    def view_for(self, controller: str, action: str) -> str | None:
        """Repo-relative view path for a GET of /controller/action, if one is known."""
        acts = [
            a
            for a in self.actions
            if a.controller.lower() == controller.lower()
            and a.name.lower() == action.lower()
            and a.http != "POST"
        ]
        names = [v for a in acts for v in a.views] or ([action] if acts else [])
        for n in names:
            for key in (f"{controller}/{n}".lower(), f"shared/{n}".lower()):
                if key in self.view_files:
                    return self.view_files[key]
        return None

    def resolve(self, path: str) -> tuple[str, str, str | None]:
        """URL path -> (controller, action, view path or None) under the default route."""
        segs = [s for s in path.split("?", 1)[0].split("/") if s]
        c = segs[0] if segs else self.default_controller
        a = segs[1] if len(segs) > 1 else self.default_action
        return c, a, self.view_for(c, a)

    def seeds(self) -> list[str]:
        out = ["/"]
        for a in self.actions:
            if not a.seedable:
                continue
            if self.view_for(a.controller, a.name) is None:
                continue
            p = f"/{a.controller}" if a.name.lower() == "index" else f"/{a.controller}/{a.name}"
            if p not in out:
                out.append(p)
        return out


def _params(raw: str) -> tuple[list[str], list[str]]:
    names, required = [], []
    for p in [x.strip() for x in raw.split(",") if x.strip()]:
        p = re.sub(r"\[[^\]]*\]\s*", "", p)
        has_default = "=" in p
        decl = p.split("=")[0].strip().split()
        if len(decl) < 2:
            continue
        typ, name = " ".join(decl[:-1]), decl[-1]
        names.append(name)
        # MVC binds a missing nullable / reference parameter as null: the action runs, but
        # usually answers 400/404 without a value, so it is not a seed either
        if not has_default:
            required.append(f"{typ} {name}")
    return names, required


def _body(text: str, pos: int) -> str:
    o = text.find("{", pos)
    semi = text.find(";", pos)
    if o == -1 or (semi != -1 and semi < o):
        return ""
    depth = 0
    for j in range(o, len(text)):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return text[o : j + 1]
    return text[o:]


_ACTION_NAME = re.compile(r"\bActionName\s*\(\s*\"(\w+)\"")


def scan_controllers(repo: Path, cs_files: list[str], all_actions: bool = False) -> list[Action]:
    """Controller actions that render a view (all public actions with `all_actions`)."""
    out: list[Action] = []
    for f in cs_files:
        try:
            text = (repo / f).read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        classes = list(_CLASS.finditer(text))
        for i, cm in enumerate(classes):
            if "Api" in cm.group(2):
                continue  # Web API controllers return data, not views
            end = classes[i + 1].start() if i + 1 < len(classes) else len(text)
            for m in _METHOD.finditer(text, cm.end(), end):
                attrs = m.group(1)
                if "NonAction" in attrs:
                    continue
                http = "POST" if "HttpPost" in attrs else "GET" if "HttpGet" in attrs else "ANY"
                names, required = _params(m.group(4))
                body = _body(text, m.end())
                views = _VIEW_CALL.findall(body)
                if not views and not _ANY_VIEW.search(body) and not all_actions:
                    continue  # redirects / files / JSON only
                alias = _ACTION_NAME.search(attrs)
                out.append(
                    Action(
                        cm.group(1),
                        m.group(3),
                        f,
                        text.count("\n", 0, m.start(3)) + 1,
                        http,
                        names,
                        required,
                        views or ([m.group(3)] if _ANY_VIEW.search(body) else []),
                        "ChildActionOnly" in attrs,
                        alias.group(1) if alias else None,
                        m.group(4),
                    )
                )
    return out


def route_map(repo: Path, project_dir: str, cs_files: list[str], views: list[str]) -> RouteMap:
    rm = RouteMap(actions=scan_controllers(repo, cs_files))
    for f in cs_files:
        if not f.lower().endswith(("routeconfig.cs", "startup.cs", "program.cs", "global.asax.cs")):
            continue
        try:
            text = (repo / f).read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        for m in _DEFAULTS.finditer(text):
            if m.group(1):
                d = dict(re.findall(r"(\w+)\s*=\s*\"(\w+)\"", m.group(1)))
            else:
                d = dict(re.findall(r"\{(\w+)=(\w+)\}", m.group(2)))
            if "controller" in d:
                rm.default_controller = d["controller"]
                rm.default_action = d.get("action", "Index")
                break
    base = f"{project_dir}/Views/" if project_dir else "Views/"
    for v in views:
        if not v.startswith(base) or not v.endswith(".cshtml"):
            continue
        rel = v[len(base) : -len(".cshtml")]
        if "/" in rel:
            folder, name = posixpath.split(rel)
            rm.view_files[f"{folder}/{name}".lower()] = v
    return rm


def shape(url: str) -> str:
    """Numbers replaced, so /Catalog/Details/1 and /Catalog/Details/2 count as one page."""
    return re.sub(r"\d+", "#", url.lower())
