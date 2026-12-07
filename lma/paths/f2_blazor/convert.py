"""F2 Blazor: deterministic conversion of one MVC project's UI to a .NET 10 Blazor Web App
(static SSR), in place in a migration worktree.

Writes Components/ (App, Routes, _Imports, Layout/MainLayout, Lma/LmaMvc.cs, Views/*,
Pages/*), wires Program.cs (patched, or generated when the project has no host yet),
removes the legacy .cshtml views (each now has a component) and keeps the csproj items in
step. Every rewrite is recorded (file, legacy line, rule); what has no safe rule is flagged
for the fix worker or a person. Views are read from the legacy cutoff, never from a port.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import asdict, dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from lma.paths.f2_blazor.pages import (
    PagePlan,
    full_params,
    page_markup,
    parse_params,
    routes_for,
)
from lma.paths.f2_blazor.view import ViewCtx, ViewOut, convert_view
from lma.paths.f2_razor.bundles import parse_bundles
from lma.paths.f2_razor.convert import (
    Change,
    Flag,
    extension_helpers,
    find_views,
    view_namespaces,
    views_dirs,
)
from lma.paths.f2_razor.razor import line_of
from lma.uiport.routes import Action, RouteMap, route_map, scan_controllers

HERE = Path(__file__).parent
RULES_FILE = HERE / "rules.yaml"
TEMPLATE = HERE / "templates" / "LmaMvc.cs"
_LAYOUT = re.compile(r"\bLayout\s*=\s*\"([^\"]*)\"")
_PARTIAL_REF = re.compile(r"Html\.(?:Render)?Partial\s*\(\s*\"([^\"]+)\"")
_HEAD = re.compile(r"<head\b[^>]*>(.*?)</head\s*>", re.S | re.I)
_BODY = re.compile(r"<body\b([^>]*)>(.*)</body\s*>", re.S | re.I)
_TITLE = re.compile(r"<title>(.*?)</title>", re.S | re.I)
_BUILD = re.compile(r"^([ \t]*)var\s+(\w+)\s*=\s*(\w+)\.Build\s*\(\s*\)\s*;", re.M)
_RUN = re.compile(r"^([ \t]*)(\w+)\.Run\s*\(\s*\)\s*;", re.M)


@cache
def rules() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(RULES_FILE.read_text(encoding="utf-8"))
    return data


@dataclass
class BlazorResult:
    project_dir: str
    rules_version: str
    views: list[str] = field(default_factory=list)  # legacy views converted
    components: dict[str, str] = field(default_factory=dict)  # legacy view -> .razor path
    pages: list[dict[str, Any]] = field(default_factory=list)
    changes: list[Change] = field(default_factory=list)
    flags: list[Flag] = field(default_factory=list)
    shimmed: dict[str, int] = field(default_factory=dict)
    skipped: list[dict[str, Any]] = field(default_factory=list)
    bundles: dict[str, list[str]] = field(default_factory=dict)
    created: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    forms: dict[str, list[str]] = field(default_factory=dict)  # view -> EditForm names

    @property
    def human(self) -> list[Flag]:
        return [f for f in self.flags if f.human]

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["counts"] = {
            "views": len(self.views),
            "components": len(self.components),
            "pages": len([p for p in self.pages if not p.get("child")]),
            "rewrites": len(self.changes),
            "via_ihtmlhelper": sum(self.shimmed.values()),
            "not_converted": len(self.skipped),
            "flags": len(self.flags),
            "human_flags": len(self.human),
        }
        return d


def _pascal(s: str) -> str:
    parts = [p for p in re.split(r"[^A-Za-z0-9]+", s) if p]
    out = "".join(p[0].upper() + p[1:] for p in parts)
    return out if out and not out[0].isdigit() else f"V{out}"


def _text(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def _views_root(v: str) -> tuple[str, str] | None:
    """(views folder, path inside it) for Views/... or Areas/X/Views/..."""
    parts = v.split("/")
    for i, p in enumerate(parts[:-1]):
        if p.lower() == "views":
            return "/".join(parts[: i + 1]), "/".join(parts[i + 1 :])
    return None


def _find_view(views: list[str], from_view: str, ref: str) -> str | None:
    if ref.startswith("~/"):
        tail = ref[2:].lower()
        return next((v for v in views if v.lower().endswith(tail)), None)
    name = posixpath.basename(ref)
    name = name[: -len(".cshtml")] if name.lower().endswith(".cshtml") else name
    same = posixpath.join(posixpath.dirname(from_view), name + ".cshtml")
    if same in views:
        return same
    return next((v for v in views if v.lower().endswith(f"/shared/{name.lower()}.cshtml")), None)


@dataclass
class _Plan:
    layout: str | None
    layouts: set[str]
    starts: set[str]
    partial_views: set[str]
    component: dict[str, str]  # legacy view -> component class
    out_path: dict[str, str]  # legacy view -> .razor path


def plan_views(legacy: Path, project_dir: str, views: list[str]) -> _Plan:
    starts = {v for v in views if posixpath.basename(v).lower() == "_viewstart.cshtml"}
    imports = {v for v in views if posixpath.basename(v).lower() == "_viewimports.cshtml"}
    layout = None
    for v in sorted(starts):
        m = _LAYOUT.search(_text(legacy / v))
        if m:
            layout = _find_view(views, v, m.group(1))
    layouts = {layout} if layout else set()
    for v in views:
        m = _LAYOUT.search(_text(legacy / v))
        if m and v not in starts:
            other = _find_view(views, v, m.group(1))
            if other:
                layouts.add(other)
    partial_views = set()
    for v in views:
        for name in _PARTIAL_REF.findall(_text(legacy / v)):
            pv = _find_view(views, v, name)
            if pv:
                partial_views.add(pv)
    comp: dict[str, str] = {}
    out: dict[str, str] = {}
    base = f"{project_dir}/Components" if project_dir else "Components"
    for v in views:
        if (
            v in starts
            or v in imports
            or v in layouts
            or "/editortemplates/" in v.lower()
            or ("/displaytemplates/" in v.lower())
        ):
            continue
        root = _views_root(v)
        if root is None:
            continue
        inner = root[1][: -len(".cshtml")]
        folder = posixpath.dirname(inner) or "Root"
        name = posixpath.basename(inner)
        cls = _pascal(folder.replace("/", "_")) + _pascal(name) + "View"
        comp[v] = cls
        out[v] = f"{base}/Views/{_pascal(folder.replace('/', '_'))}/{cls}.razor"
    return _Plan(layout, layouts, starts, partial_views, comp, out)


def convert_blazor(
    repo: Path,
    project_dir: str,
    csproj: str,
    cs_files: list[str],
    *,
    legacy_repo: Path,
    root_ns: str,
    graph_routes: set[str] | None = None,
    write: bool = True,
) -> BlazorResult:
    """Convert the project's UI in `repo` (a migration worktree). Views are read from
    `legacy_repo` (the cutoff). `graph_routes`: "VERB /Ctrl/Action" Endpoint names from the
    graph, used as the route facts' cross-check when the project is ingested."""
    r = rules()
    res = BlazorResult(project_dir, str(r["version"]))
    comp_dir = f"{project_dir}/Components" if project_dir else "Components"
    views = find_views(legacy_repo, project_dir)
    plan = plan_views(legacy_repo, project_dir, views)
    res.views = sorted(plan.component)
    res.components = {v: plan.out_path[v] for v in res.views}
    bundles = parse_bundles(
        legacy_repo, project_dir, ["*.intellisense.js", "*-vsdoc.js", "*.debug.js", "*.map"]
    )
    res.bundles = {b.path: b.files for b in bundles.values()}
    ext = extension_helpers(repo, cs_files)
    _csharp_flags(repo, cs_files, ext, res, r)

    # route facts: the controllers (Mode A's port) + RouteConfig defaults
    rm: RouteMap = route_map(repo, project_dir, cs_files, views)
    actions = scan_controllers(repo, cs_files, all_actions=True)
    ctrl_types = _controller_types(repo, cs_files)

    # sections: the layout's names win (MVC matches them case-insensitively)
    sections: dict[str, str] = {}
    for lay in plan.layouts:
        for m in re.finditer(r"RenderSection\s*\(\s*\"(\w+)\"", _text(legacy_repo / lay)):
            sections.setdefault(m.group(1).lower(), m.group(1))

    children: dict[tuple[str, str], PagePlan] = {}

    def partial(name: str, from_view: str) -> str | None:
        pv = _find_view(views, from_view, name)
        return plan.component.get(pv) if pv else None

    def child(action: str, controller: str | None) -> str | None:
        if controller is None:
            return None
        a = next(
            (
                x
                for x in actions
                if x.controller.lower() == controller.lower()
                and x.action_name.lower() == action.lower()
                and x.http != "POST"
            ),
            None,
        )
        if a is None:
            return None
        key = (a.controller, a.action_name)
        if key not in children:
            children[key] = PagePlan(
                a.controller,
                a,
                f"{a.controller}{_pascal(a.action_name)}Child",
                f"{comp_dir}/Pages/{a.controller}/{a.controller}"
                f"{_pascal(a.action_name)}Child.razor",
                child=True,
            )
        return children[key].component

    outs: dict[str, ViewOut] = {}
    title_inner: str | None = None
    layout_out: ViewOut | None = None
    for v in [*sorted(plan.component), *sorted(plan.layouts)]:
        root = _views_root(v)
        folder = posixpath.dirname(root[1]) if root else ""
        ctx = ViewCtx(
            path=v,
            kind="layout" if v in plan.layouts else "view",
            view_name=posixpath.basename(v)[: -len(".cshtml")],
            controller=folder
            if folder and folder.lower() != "shared" and "/" not in folder
            else None,
            partial=lambda n, _v=v: partial(n, _v),  # type: ignore[misc]
            child=child,
            sections=sections,
            bundles=bundles,
            shim=set(r["shim"]),
            string_helpers=set(r["string_helpers"]),
            extension_helpers=set(ext),
            replace=r["replace"],
            flags=r["flag"],
        )
        out = convert_view(_text(legacy_repo / v), ctx)
        outs[v] = out
        for e in out.edits:
            res.changes.append(Change(v, e.line, e.rule, e.before.strip()[:300], e.new[:300]))
        for k, n in out.shimmed.items():
            res.shimmed[k] = res.shimmed.get(k, 0) + n
        res.skipped += [{"path": v, **s} for s in out.skipped]
        res.flags += [
            Flag(v, f["line"], f["id"], f["reason"], f["human"], f.get("text", ""))
            for f in out.flags
        ]
        if out.forms:
            res.forms[v] = [f.name for f in out.forms if f.method == "post"]
        if v == plan.layout:
            layout_out = out

    files: dict[str, str] = {}
    # layout -> App.razor (document + head) and Layout/MainLayout.razor (body)
    if layout_out is not None and plan.layout:
        app, main, title_inner, notes = split_layout(layout_out.text)
        res.notes += notes
        files[f"{comp_dir}/App.razor"] = app
        files[f"{comp_dir}/Layout/MainLayout.razor"] = (
            f"@* LMA F2 Blazor: from {plan.layout} (body). *@\n@inherits LmaLayout\n\n"
            + main.strip("\n")
            + "\n"
        )
        if re.search(r"\bViewBag\b|\bViewData\b|\bModel\b", main):
            res.flags.append(
                Flag(
                    plan.layout,
                    0,
                    "layout-viewdata",
                    "the layout body reads "
                    "ViewBag / ViewData / Model, which a layout component does not "
                    "get: pass it with a section or a cascading value",
                    False,
                )
            )
    else:
        files[f"{comp_dir}/App.razor"] = _APP_DEFAULT
        res.notes.append("no layout found in _ViewStart: App.razor has a plain document")
    for extra in sorted(plan.layouts - {plan.layout} if plan.layout else plan.layouts):
        res.flags.append(
            Flag(
                extra,
                0,
                "second-layout",
                "only the _ViewStart layout became MainLayout; this layout is left for a person",
                True,
            )
        )

    # views -> components
    used_as_partial = plan.partial_views | {
        pv
        for pp in children.values()
        for name in pp.action.views
        if (pv := _resolve_action_view(views, pp.action, name))
    }
    for v in sorted(plan.component):
        out = outs[v]
        model = out.model or "object"
        head = f"@* LMA F2 Blazor (rule pack f2-blazor): from {v}. *@\n@inherits LmaView<{model}>\n"
        body = out.text
        page_level = v not in used_as_partial and not posixpath.basename(v).startswith("_")
        if title_inner and page_level:
            body = body.rstrip("\n") + f"\n\n<PageTitle>{title_inner}</PageTitle>\n"
        files[plan.out_path[v]] = head + body
        if out.model is None:
            res.notes.append(f"{v}: no @model, the component uses LmaView<object>")

    # pages: one per GET action rendering a converted view
    plans: list[PagePlan] = []
    for a in actions:
        if a.http == "POST" or a.child_only:
            continue
        vmap = {}
        for name in a.views:
            pv = _resolve_action_view(views, a, name)
            if pv and pv in plan.component:
                vmap[posixpath.basename(pv)[: -len(".cshtml")].lower()] = plan.component[pv]
        if not vmap:
            continue
        pp = PagePlan(
            a.controller,
            a,
            f"{a.controller}{_pascal(a.action_name)}Page",
            f"{comp_dir}/Pages/{a.controller}/{a.controller}{_pascal(a.action_name)}Page.razor",
            views=vmap,
        )
        plans.append(pp)
    for pp in children.values():
        for name in pp.action.views:
            pv = _resolve_action_view(views, pp.action, name)
            if pv and pv in plan.component:
                pp.views[posixpath.basename(pv)[: -len(".cshtml")].lower()] = plan.component[pv]
        plans.append(pp)
    for pp in plans:
        _fill_page(pp, repo, rm, actions, res, outs, plan, graph_routes)
        if pp.notes and any(n.startswith("not generated") for n in pp.notes):
            continue
        ctype = ctrl_types.get(pp.controller, f"{pp.controller}Controller")
        files[pp.path] = page_markup(pp, ctype, root_ns)
        res.pages.append(
            {
                "component": pp.component,
                "path": pp.path,
                "child": pp.child,
                "action": f"{pp.controller}.{pp.action.name}",
                "source": f"{pp.action.file}:{pp.action.line}",
                "routes": pp.routes,
                "route_source": pp.route_source,
                "views": pp.views,
                "post": f"{pp.controller}.{pp.post.name}" if pp.post else None,
                "form": pp.form_name,
                "notes": pp.notes,
            }
        )

    # shared files
    files[f"{comp_dir}/Routes.razor"] = (
        "@* LMA F2 Blazor: static SSR router (no interactive render mode). *@\n"
        f'<Router AppAssembly="typeof({root_ns}.Components.App).Assembly">\n'
        '    <Found Context="routeData">\n'
        '        <RouteView RouteData="routeData"'
        + (' DefaultLayout="typeof(Layout.MainLayout)"' if layout_out is not None else "")
        + " />\n    </Found>\n</Router>\n"
    )
    files[f"{comp_dir}/_Imports.razor"] = _imports(legacy_repo, views, r, root_ns, files, comp_dir)
    files[f"{comp_dir}/Lma/LmaMvc.cs"] = TEMPLATE.read_text(encoding="utf-8").replace(
        "__NS__", root_ns
    )

    # Program.cs + csproj + legacy views out
    prog_changes = wire_program(repo, project_dir, cs_files, root_ns, rm, write=write)
    res.changes += prog_changes.changes
    res.notes += prog_changes.notes
    res.flags += prog_changes.flags
    if prog_changes.created:
        files.update(prog_changes.created)
    for path, text in sorted(files.items()):
        existed = (repo / path).is_file()
        if write:
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).write_text(text, encoding="utf-8")
        if not existed:
            res.created.append(path)
        if path.endswith(".razor") and "/Views/" in path:
            continue  # recorded per rewrite above
        res.changes.append(Change(path, 0, "created" if not existed else "replaced", "", ""))
    for v in find_views(repo, project_dir):
        low = v.lower()
        if "/editortemplates/" in low or "/displaytemplates/" in low:
            res.flags.append(
                Flag(
                    v,
                    0,
                    "mvc-template",
                    "editor / display template: kept as an "
                    "MVC view (IHtmlHelper uses it); a person checks it",
                    True,
                )
            )
            continue
        if write:
            (repo / v).unlink()
        res.removed.append(v)
    if write:
        _csproj_items(repo, csproj, res)
    return res


_APP_DEFAULT = (
    "<!DOCTYPE html>\n<html>\n<head>\n    <HeadOutlet />\n</head>\n<body>\n    <Routes />\n"
    "</body>\n</html>\n"
)


def split_layout(text: str) -> tuple[str, str, str | None, list[str]]:
    """(App.razor, MainLayout body, title markup for <PageTitle> or None, notes)."""
    notes: list[str] = []
    head = _HEAD.search(text)
    body = _BODY.search(text)
    if not head or not body:
        notes.append("layout has no <head>/<body>: MainLayout holds all of it")
        return _APP_DEFAULT, text, None, notes
    head_inner = head.group(1)
    title = _TITLE.search(head_inner)
    title_inner = None
    if title and "@" in title.group(1):
        title_inner = title.group(1).strip()
        head_inner = head_inner[: title.start()] + "<HeadOutlet />" + head_inner[title.end() :]
    else:
        head_inner = head_inner.rstrip() + "\n    <HeadOutlet />\n"
    if "@" in re.sub(r"<HeadOutlet />", "", head_inner):
        notes.append("the layout <head> has Razor code: App.razor is not a view; check it")
    app = (
        "@* LMA F2 Blazor: the document and <head> of the legacy layout. *@\n"
        + text[: head.start()].lstrip("﻿")
        + text[head.start() : head.start() + head.group(0).index(">") + 1]
        + head_inner
        + "</head>\n"
        + f"<body{body.group(1)}>\n    <Routes />\n</body>"
        + text[body.end() :]
    )
    if not app.endswith("\n"):
        app += "\n"
    return app, body.group(2), title_inner, notes


def _resolve_action_view(views: list[str], a: Action, name: str) -> str | None:
    if name.startswith("~/"):
        return _find_view(views, "", name)
    for v in views:
        low = v.lower()
        if low.endswith(f"/views/{a.controller.lower()}/{name.lower()}.cshtml"):
            return v
    return next((v for v in views if v.lower().endswith(f"/shared/{name.lower()}.cshtml")), None)


def _fill_page(
    pp: PagePlan,
    repo: Path,
    rm: RouteMap,
    actions: list[Action],
    res: BlazorResult,
    outs: dict[str, ViewOut],
    plan: _Plan,
    graph_routes: set[str] | None,
) -> None:
    a = pp.action
    params = parse_params(full_params(repo, a))
    if params is None or any(not p.scalar for p in params):
        pp.notes.append(
            "not generated: a GET parameter is not a simple value (the agent writes it)"
        )
        res.flags.append(
            Flag(
                a.file,
                a.line,
                "page-params",
                f"{a.controller}.{a.name}: GET parameters the page cannot bind deterministically",
                False,
            )
        )
        return
    pp.params = params
    if not pp.child:
        pp.routes, pp.route_source = routes_for(rm, a, params, repo)
        if graph_routes is not None:
            key = f"/{a.controller}/{a.action_name}".lower()
            hit = next((g for g in graph_routes if g.split(" ", 1)[-1].lower() == key), None)
            pp.route_source += f"; graph Endpoint {hit!r}" if hit else "; NOT in the graph"
            if hit is None:
                res.flags.append(
                    Flag(
                        a.file,
                        a.line,
                        "route-not-in-graph",
                        f"{a.controller}.{a.action_name} has no Endpoint node in the graph",
                        False,
                    )
                )
    try:
        text = (repo / a.file).read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        text = ""
    head = "\n".join(text.split("\n")[max(0, a.line - 8) : a.line])
    pp.usings = [
        u
        for u in re.findall(r"^\s*using\s+([\w.]+)\s*;", text, re.M)
        if not u.startswith("System.Web")
    ]
    ns = re.search(r"^\s*namespace\s+([\w.]+)", text, re.M)
    if ns and ns.group(1) not in pp.usings:
        pp.usings.append(ns.group(1))
    cls_head = text[: text.find(f"class {a.controller}Controller")]
    pp.authorize = [m.group(1) for m in re.finditer(r"\[\s*(Authorize\b[^\]]*)\]", cls_head[-400:])]
    pp.authorize += [m.group(1) for m in re.finditer(r"\[\s*(Authorize\b[^\]]*)\]", head)]
    if pp.authorize:
        pp.notes.append("[Authorize] copied to the page as @attribute; a person checks the policy")
    # POST: same action name, [HttpPost]
    post = next(
        (
            x
            for x in actions
            if x.controller == a.controller
            and x.http == "POST"
            and x.action_name.lower() == a.action_name.lower()
        ),
        None,
    )
    forms = [
        f
        for v in pp.views.values()
        for lv, c in plan.component.items()
        if c == v
        for f in outs[lv].forms
        if f.method == "post"
    ]
    if post is None:
        if forms:
            pp.notes.append(
                "the view has a form but the controller has no POST action of the same name"
            )
        return
    if len(forms) != 1:
        pp.notes.append(f"POST {post.name}: {len(forms)} form(s) in the view; not wired")
        res.flags.append(
            Flag(
                a.file,
                a.line,
                "post-not-wired",
                f"{a.controller}.{post.name}: {len(forms)} form(s) in the view, expected one",
                False,
            )
        )
        return
    pparams = parse_params(full_params(repo, post))
    if pparams is None:
        pp.notes.append(f"POST {post.name}: parameters not readable; not wired")
        return
    pp.post, pp.post_params, pp.form_name = post, pparams, forms[0].name
    pp.notes.append(
        f"POST {post.name}: form '{forms[0].name}' binds the posted fields under their legacy "
        "names (form fields only; MVC also read route and query values; conversion errors are "
        "not added to ModelState)"
    )
    if any(p.bind for p in pparams):
        pp.notes.append("[Bind] include list applied with LmaMvc.Only")


def _controller_types(repo: Path, cs_files: list[str]) -> dict[str, str]:
    """Controller short name -> fully qualified type (namespace + class)."""
    out: dict[str, str] = {}
    for f in cs_files:
        text = _text(repo / f)
        ns = re.search(r"^\s*namespace\s+([\w.]+)", text, re.M)
        for m in re.finditer(r"\bclass\s+(\w+)Controller\b", text):
            out.setdefault(
                m.group(1),
                f"{ns.group(1)}.{m.group(1)}Controller" if ns else f"{m.group(1)}Controller",
            )
    return out


def _csharp_flags(
    repo: Path, cs_files: list[str], ext: dict[str, str], res: BlazorResult, r: dict[str, Any]
) -> None:
    for name, where in sorted(ext.items()):
        path, _, line = where.rpartition(":")
        reason = next(f["reason"] for f in r["csharp_flags"] if f["id"] == "htmlhelper-extension")
        res.flags.append(Flag(path, int(line), "htmlhelper-extension", reason, True, name))
    for f in cs_files:
        text = _text(repo / f)
        for rule in r["csharp_flags"]:
            if rule["id"] == "htmlhelper-extension":
                continue
            if rule["id"] in ("authorize", "action-filter") and "Controller" not in text:
                continue
            for m in re.finditer(rule["pattern"], text):
                s = text.rfind("\n", 0, m.start()) + 1
                e = text.find("\n", m.start())
                res.flags.append(
                    Flag(
                        f,
                        line_of(text, m.start()),
                        rule["id"],
                        rule["reason"],
                        bool(rule.get("human")),
                        text[s : e if e != -1 else len(text)].strip()[:160],
                    )
                )


def _imports(
    legacy: Path,
    views: list[str],
    r: dict[str, Any],
    root_ns: str,
    files: dict[str, str],
    comp_dir: str,
) -> str:
    ns: list[str] = list(r["imports"])
    for d in views_dirs(views):
        for n in view_namespaces(legacy, d):
            if n.startswith("System.Web") or n in ns:
                continue
            ns.append(n)
    ns += [f"{root_ns}.Components", f"{root_ns}.Components.Lma"]
    for path in sorted(files):
        if path.endswith(".razor") and path.startswith(comp_dir + "/"):
            folder = posixpath.dirname(path[len(comp_dir) + 1 :])
            if folder:
                n = f"{root_ns}.Components." + folder.replace("/", ".")
                if n not in ns:
                    ns.append(n)
    return "".join(f"@using {n}\n" for n in ns)


@dataclass
class ProgramChanges:
    changes: list[Change] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    flags: list[Flag] = field(default_factory=list)
    created: dict[str, str] = field(default_factory=dict)


def wire_program(
    repo: Path,
    project_dir: str,
    cs_files: list[str],
    root_ns: str,
    rm: RouteMap,
    *,
    write: bool = True,
) -> ProgramChanges:
    """Blazor in the host: AddRazorComponents, UseAntiforgery, MapRazorComponents<App>.
    The legacy MVC routes stay mapped behind the pages (Blazor pages win on the same URL)."""
    out = ProgramChanges()
    all_cs = "\n".join(_text(repo / f) for f in cs_files)
    needs_mvc = not re.search(r"\bAdd(?:ControllersWithViews|Mvc)\s*\(", all_cs)
    host = next((f for f in cs_files if _BUILD.search(_text(repo / f))), None)
    if host is None:
        path = f"{project_dir}/Program.cs" if project_dir else "Program.cs"
        out.created[path] = _program(repo, project_dir, root_ns, rm)
        out.notes.append(
            "no ASP.NET Core host in the project (Mode A has not run): Program.cs generated "
            "(MVC services + routes for the bridge, static folders, Blazor static SSR)"
        )
        return out
    text = _text(repo / host)
    b = _BUILD.search(text)
    runs = list(_RUN.finditer(text))
    if b is None or not runs:
        out.flags.append(
            Flag(
                host,
                0,
                "host-not-wired",
                "Program.cs shape not recognised: add "
                "AddRazorComponents / UseAntiforgery / MapRazorComponents<App>",
                False,
            )
        )
        return out
    indent, app_var, builder_var = b.group(1), b.group(2), b.group(3)
    add = f"{indent}{builder_var}.Services.AddRazorComponents(); // LMA F2 Blazor\n"
    if needs_mvc:
        add = (
            f"{indent}{builder_var}.Services.AddControllersWithViews(); // LMA F2 Blazor bridge\n"
            + add
        )
    run = next((x for x in reversed(runs) if x.group(2) == app_var), runs[-1])
    ri = run.group(1)
    tail = (
        f"{ri}{root_ns}.Components.Lma.LmaMvcApplicationBuilderExtensions.UseLmaActionRoutes({app_var});"
        " // LMA F2 Blazor: MVC ambient route values\n"
        f"{ri}{app_var}.UseAntiforgery(); // LMA F2 Blazor: SSR form posts\n"
        f"{ri}{app_var}.MapRazorComponents<{root_ns}.Components.App>(); // LMA F2 Blazor\n"
    )
    new = text[: run.start()] + tail + text[run.start() :]
    new = new[: b.start()] + add + new[b.start() :]
    if write:
        (repo / host).write_text(new, encoding="utf-8")
    out.changes.append(
        Change(
            host,
            line_of(text, b.start()),
            "host: AddRazorComponents" + (" + AddControllersWithViews" if needs_mvc else ""),
            "",
            add.strip(),
        )
    )
    out.changes.append(
        Change(
            host,
            line_of(text, run.start()),
            "host: UseLmaActionRoutes + UseAntiforgery + MapRazorComponents<App>",
            "",
            tail.strip(),
        )
    )
    return out


def _static_folders(repo: Path, project_dir: str) -> list[str]:
    base = repo / project_dir if project_dir else repo
    ext = tuple(rules()["static_ext"])
    out = []
    for d in sorted(p for p in base.iterdir() if p.is_dir()):
        if d.name.lower() in (
            "bin",
            "obj",
            "views",
            "components",
            "controllers",
            "models",
            "properties",
            "app_start",
            "app_data",
            "node_modules",
        ):
            continue
        if any(f.suffix.lower() in ext for f in d.rglob("*") if f.is_file()):
            out.append(d.name)
    return out


def _program(repo: Path, project_dir: str, root_ns: str, rm: RouteMap) -> str:
    folders = ", ".join(f'"{f}"' for f in _static_folders(repo, project_dir))
    route = f"{{controller={rm.default_controller}}}/{{action={rm.default_action}}}/{{id?}}"
    return f"""// Generated by the LMA F2 Blazor rule pack (f2-blazor): ASP.NET Core host for the
// Blazor Web App (static SSR). MVC stays registered: the pages run the legacy controller
// actions through Components/Lma/LmaMvc.cs, and the legacy routes stay mapped behind them.
using System.IO;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Http;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.FileProviders;
using {root_ns}.Components.Lma;

namespace {root_ns}
{{
    public class Program
    {{
        public static void Main(string[] args)
        {{
            var builder = WebApplication.CreateBuilder(args);
            builder.Services.AddControllersWithViews();
            builder.Services.AddRazorComponents();

            var app = builder.Build();

            // legacy static folders, served at the same URLs as on IIS
            foreach (var folder in new string[] {{ {folders} }})
            {{
                var path = Path.Combine(app.Environment.ContentRootPath, folder);
                if (Directory.Exists(path))
                {{
                    app.UseStaticFiles(new StaticFileOptions
                    {{
                        FileProvider = new PhysicalFileProvider(path),
                        RequestPath = new PathString("/" + folder),
                    }});
                }}
            }}

            app.UseRouting();
            app.UseLmaActionRoutes();
            app.UseAntiforgery();
            app.MapControllerRoute("Default", "{route}");
            app.MapRazorComponents<{root_ns}.Components.App>();
            app.Run();
        }}
    }}
}}
"""


def _csproj_items(repo: Path, csproj: str, res: BlazorResult) -> None:
    """Default items off (B1 projects): Content for .razor, Compile for .cs, removed views out."""
    path = repo / csproj
    text = _text(path)
    if "<EnableDefaultItems>false</EnableDefaultItems>" not in text:
        return
    pdir = posixpath.dirname(csproj)
    for v in res.removed:
        rel = (posixpath.relpath(v, pdir) if pdir else v).replace("/", "\\")
        text, n = re.subn(
            rf"[ \t]*<Content Include=\"{re.escape(rel)}\"\s*/>\r?\n", "", text, flags=re.I
        )
        if n == 0:
            text = re.sub(
                rf"[ \t]*<Content Include=\"{re.escape(rel)}\">.*?</Content>\r?\n",
                "",
                text,
                flags=re.I | re.S,
            )
    items = ""
    for f in res.created:
        rel = posixpath.relpath(f, pdir) if pdir else f
        win = rel.replace("/", "\\")
        if f'Include="{win}"' in text or f'Include="{rel}"' in text:
            continue
        kind = "Compile" if f.endswith(".cs") else "Content"
        items += f'    <{kind} Include="{win}" />\n'
    if items:
        text = text.replace("</Project>", f"  <ItemGroup>\n{items}  </ItemGroup>\n</Project>", 1)
    path.write_text(text, encoding="utf-8")
    res.notes.append("csproj: legacy views removed from Content, components added")
