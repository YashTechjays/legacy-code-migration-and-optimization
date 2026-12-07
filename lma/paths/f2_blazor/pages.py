"""Controller actions -> Blazor pages (static SSR) that run the action and render its view.

One page per GET action that renders a converted view. The @page routes come from the route
facts: the conventional route `{controller}/{action}/{id}` with its defaults (RouteConfig),
the action's own [Route] if it has one, and the graph's Endpoint node for the action when
the project is in the graph (recorded, never invented). Action parameters bind like MVC:
`id` from the route, the others from the query string, defaults from the C# signature.
A same-name POST action ([HttpPost], [ActionName]) is run when the page's form is posted;
the posted fields bind under their legacy names ([SupplyParameterFromForm(Name = "")]).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from lma.paths.f2_razor.csharp import match_paren, split_args
from lma.uiport.routes import Action, RouteMap

# C# type -> route constraint (None: no constraint)
SCALARS: dict[str, str | None] = {
    "int": "int",
    "long": "long",
    "short": "int",
    "bool": "bool",
    "decimal": "decimal",
    "double": "double",
    "float": "float",
    "Guid": "guid",
    "System.Guid": "guid",
    "DateTime": "datetime",
    "System.DateTime": "datetime",
    "string": None,
    "Int32": "int",
    "Int64": "long",
    "Boolean": "bool",
}
_BIND = re.compile(r"\[\s*Bind\s*\(\s*(?:Include\s*=\s*)?\"([^\"]*)\"\s*\)\s*\]")
_ATTRS = re.compile(r"\[[^\]]*\]\s*")
_ROUTE_ATTR = re.compile(r"\[\s*(?:Route|HttpGet)\s*\(\s*\"([^\"]*)\"")
_AUTHORIZE = re.compile(r"\[\s*(Authorize\b[^\]]*)\]")
_IDENT = re.compile(r"^[A-Za-z_]\w*$")


@dataclass
class Param:
    name: str
    type: str  # as written, without `?`
    nullable: bool
    default: str | None
    bind: str | None = None  # [Bind] include list

    @property
    def scalar(self) -> bool:
        return self.type in SCALARS

    @property
    def prop_type(self) -> str:
        """Type of the page property: nullable for value types so a missing value is null."""
        return self.type if self.type == "string" or not self.scalar else f"{self.type}?"

    def arg(self, prop: str) -> str:
        """The argument passed to the action from the page property."""
        if not self.scalar:
            return prop
        if self.default is not None and self.default != "null":
            return f"{prop} ?? {self.default}"
        if self.type == "string" or self.nullable:
            return prop
        return f"{prop} ?? default({self.type})"


def parse_params(raw: str) -> list[Param] | None:
    """C# parameter list -> params; None if one cannot be read."""
    out: list[Param] = []
    for p in split_args(raw) if raw.strip() else []:
        bind = _BIND.search(p)
        p2 = _ATTRS.sub("", p).strip()
        decl, _, default = p2.partition("=")
        parts = decl.split()
        if len(parts) < 2 or parts[0] in ("out", "ref", "params", "this"):
            return None
        typ, name = " ".join(parts[:-1]), parts[-1]
        if not _IDENT.match(name):
            return None
        nullable = typ.endswith("?")
        typ = typ.rstrip("?").strip()
        if typ.startswith("Nullable<") and typ.endswith(">"):
            typ, nullable = typ[len("Nullable<") : -1].strip(), True
        out.append(
            Param(name, typ, nullable, default.strip() or None, bind.group(1) if bind else None)
        )
    return out


def full_params(repo: Path, a: Action) -> str:
    """The action's parameter list read with balanced parentheses ([Bind("a,b")] has some)."""
    try:
        text = (repo / a.file).read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return a.raw_params
    lines = text.split("\n")
    start = sum(len(x) + 1 for x in lines[: a.line - 1])
    m = re.compile(rf"\b{re.escape(a.name)}\s*\(").search(text, start)
    if not m:
        return a.raw_params
    close = match_paren(text, m.end() - 1)
    return text[m.end() : close] if close is not None else a.raw_params


@dataclass
class PagePlan:
    controller: str
    action: Action
    component: str  # class name, e.g. HomeContactPage
    path: str  # repo-relative .razor path
    routes: list[str] = field(default_factory=list)
    route_source: str = ""
    views: dict[str, str] = field(default_factory=dict)  # view name (lower) -> component
    params: list[Param] = field(default_factory=list)
    post: Action | None = None
    post_params: list[Param] = field(default_factory=list)
    form_name: str | None = None
    authorize: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    child: bool = False
    usings: list[str] = field(default_factory=list)  # the controller file's namespaces


def routes_for(rm: RouteMap, a: Action, params: list[Param], repo: Path) -> tuple[list[str], str]:
    """@page templates for one action and where they came from."""
    try:
        text = (repo / a.file).read_text(encoding="utf-8-sig", errors="replace")
        head = "\n".join(text.split("\n")[max(0, a.line - 6) : a.line])
    except OSError:
        head = ""
    attr = _ROUTE_ATTR.search(head)
    if attr:
        t = "/" + attr.group(1).lstrip("~/").replace("[controller]", a.controller)
        return [t.replace("[action]", a.action_name)], f"[Route] at {a.file}:{a.line}"
    base = f"/{a.controller}/{a.action_name}"
    out: list[str] = []
    if a.controller.lower() == rm.default_controller.lower() and (
        a.action_name.lower() == rm.default_action.lower()
    ):
        out.append("/")
    if a.action_name.lower() == rm.default_action.lower():
        out.append(f"/{a.controller}")
    out.append(base)
    idp = next((p for p in params if p.name.lower() == "id"), None)
    if idp is not None:
        c = SCALARS.get(idp.type)
        out.append(f"{base}/{{id{':' + c if c else ''}?}}")
    src = (
        f"conventional route {{controller={rm.default_controller}}}/"
        f"{{action={rm.default_action}}}/{{id?}} + {a.file}:{a.line}"
    )
    return out, src


def page_markup(p: PagePlan, controller_type: str, root_ns: str) -> str:
    """The .razor text of one page (or child component when `p.child`)."""
    out = [
        f"@* LMA F2 Blazor (rule pack f2-blazor): replaces {p.controller}Controller."
        f"{p.action.name} ({p.action.file}:{p.action.line}) and renders its view. *@"
    ]
    if not p.child:
        out += [f'@page "{r}"' for r in p.routes]
    out += [f"@using {u}" for u in p.usings]
    out.append("@inherits LmaPage")
    if not p.child:
        out.append(f'@attribute [LmaAction("{p.controller}", "{p.action.action_name}")]')
    out += [f"@attribute [{a}]" for a in p.authorize]
    out += [
        "",
        "@if (Ready)",
        "{",
        '    <CascadingValue Name="LmaViewData" Value="Outcome.ViewData" IsFixed="true">',
    ]
    first = True
    for name, comp in p.views.items():
        kw = "@if" if first else "else if"
        out.append(f'        {kw} (IsView("{name}"))')
        out.append("        {")
        out.append(f"            <{comp} />")
        out.append("        }")
        first = False
    out += [
        "        else",
        "        {",
        '            throw new System.InvalidOperationException($"no converted view for '
        '{Outcome.ViewName}");',
        "        }",
        "    </CascadingValue>",
        "}",
    ]
    if p.post is not None and p.form_name:
        # the POST action redirected (or failed): SSR still dispatches the posted form to
        # a form of that name, so an empty one stays in the (unused) body of the redirect
        out += [
            "else if (IsPost)",
            "{",
            f'    <EditForm Model="this" FormName="{p.form_name}" />',
            "}",
        ]
    out += [
        "",
        "@code {",
    ]
    route_params = {"id"} if any("{id" in r for r in p.routes) else set()
    for prm in p.params:
        if prm.name in route_params:
            out.append(f"    [Parameter] public {prm.prop_type} {prm.name} {{ get; set; }}")
        else:
            out.append(
                f'    [SupplyParameterFromQuery(Name = "{prm.name}")] '
                f"public {prm.prop_type} {prm.name} {{ get; set; }}"
            )
    post_props: list[tuple[Param, str]] = []
    if p.post is not None and p.form_name:
        for prm in p.post_params:
            if prm.name in route_params and prm.scalar:
                post_props.append((prm, prm.name))
                continue
            prop = "Posted" if not prm.scalar else f"Posted_{prm.name}"
            fname = "" if not prm.scalar else prm.name
            out.append(
                f'    [SupplyParameterFromForm(Name = "{fname}", FormName = "{p.form_name}")] '
                f"public {prm.prop_type} {prop} {{ get; set; }}"
            )
            post_props.append((prm, prop))
    if p.child:
        out.append("    protected override bool IsChild => true;")
    out += ["", "    protected override async Task OnInitializedAsync()", "    {"]
    get_args = ", ".join(prm.arg(prm.name) for prm in p.params)
    get_call = (
        f'await RunAsync<{controller_type}>("{p.action.action_name}", '
        f"c => c.{p.action.name}({get_args}));"
    )
    if p.post is not None and p.form_name:
        args: list[str] = []
        validate = "null"
        lines: list[str] = []
        for prm, prop in post_props:
            if prm.scalar:
                args.append(prm.arg(prop))
                continue
            if prm.bind is not None:
                lines.append(f'            var bound = LmaMvc.Only({prop}, "{prm.bind}");')
                prop = "bound"
            args.append(prop)
            validate = prop
        call = (
            f'            await RunAsync<{controller_type}>("{p.post.action_name}", '
            f"c => c.{p.post.name}({', '.join(args)}), {validate});"
        )
        out += [
            "        if (IsPost)",
            "        {",
            *lines,
            call,
            "            return;",
            "        }",
        ]
    out.append(f"        {get_call}")
    out += ["    }", "}", ""]
    return "\n".join(out)
