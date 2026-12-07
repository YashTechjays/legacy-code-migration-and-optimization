"""MVC 5 Razor view (.cshtml) -> Razor component markup (.razor), one file, deterministic.

Every rewrite is an `Edit` at a legacy line. What has no safe rule is kept as it was and
flagged (the build then fails on it and the fix worker takes it, with the flag as context).
Nothing here calls a model. The component's header (@inherits, @page) is added by
convert.py; this module only rewrites the body.
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from lma.paths.f2_razor.bundles import Bundle
from lma.paths.f2_razor.csharp import anon_obj, match_paren, named, split_args, string_lit
from lma.paths.f2_razor.razor import Edit, apply_edits, blank_comments, line_of

_MODEL = re.compile(r"^[ \t]*@model[ \t]+([^\r\n]+?)[ \t]*;?[ \t]*\r?$\n?", re.M)
_USING_WEB = re.compile(r"^[ \t]*@using\s+(System\.Web(?:\.[\w.]+)?)\s*;?[ \t]*\r?\n", re.M)
_INHERITS = re.compile(r"^[ \t]*@inherits\s+[^\r\n]+", re.M)
_SECTION = re.compile(r"@section\s+(\w+)\s*\{")
_FORM = re.compile(r"@using\s*\(\s*Html\.BeginForm\s*\(")
_RENDER_BODY = re.compile(r"@RenderBody\s*\(\s*\)")
_RENDER_SECTION = re.compile(
    r"@RenderSection\s*\(\s*\"(\w+)\"\s*(?:,\s*(?:required\s*:\s*)?(true|false))?\s*\)"
)
_RENDER_SECTION_ASYNC = re.compile(r"@await\s+RenderSectionAsync\s*\(")
_HTML_CALL = re.compile(r"@Html\.(\w+)\s*\(")
_BUNDLE = re.compile(r"@(Scripts|Styles)\.Render\s*\(")
_RENDER_PARTIAL_BLOCK = re.compile(r"@\{\s*Html\.(RenderPartial|RenderAction)\s*\(")
_TILDE = re.compile(r"(\b(?:src|href|action|data-[\w-]+)\s*=\s*\")~/")
_HTML_STRING_VAR = re.compile(
    r"\bvar\s+(\w+)\s*=\s*(?:new\s+(?:Microsoft\.AspNetCore\.Html\.)?HtmlString\s*\(|Html\.Raw\s*\()"
)
_FORM_METHOD = re.compile(r"^(?:System\.Web\.Mvc\.)?FormMethod\.(Get|Post)$")
_SCRIPT_SRC = re.compile(r"<script\b[^>]*\bsrc\s*=", re.I)


@dataclass
class Form:
    name: str  # EditForm FormName
    line: int
    method: str  # post | get


@dataclass
class ViewCtx:
    """What the transform needs to know about the project around one view."""

    path: str  # repo-relative legacy path
    kind: str  # view | layout
    view_name: str  # file name without .cshtml
    controller: str | None  # Views/<Controller>/..., None for Shared / layouts
    partial: Callable[[str], str | None]  # partial name as written -> component name
    child: Callable[[str, str | None], str | None]  # (action, controller) -> child component
    sections: dict[str, str] = field(default_factory=dict)  # lower name -> layout's name
    bundles: dict[str, Bundle] = field(default_factory=dict)
    shim: set[str] = field(default_factory=set)
    string_helpers: set[str] = field(default_factory=set)
    extension_helpers: set[str] = field(default_factory=set)
    replace: list[dict[str, str]] = field(default_factory=list)
    flags: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ViewOut:
    path: str
    text: str
    model: str | None = None
    edits: list[Edit] = field(default_factory=list)
    shimmed: dict[str, int] = field(default_factory=dict)  # helper -> calls via IHtmlHelper
    skipped: list[dict[str, Any]] = field(default_factory=list)
    flags: list[dict[str, Any]] = field(default_factory=list)
    forms: list[Form] = field(default_factory=list)
    partials: list[str] = field(default_factory=list)  # component names used
    children: list[str] = field(default_factory=list)
    scripts: bool = False  # the view itself includes scripts (client-side behaviour)
    missing_bundles: list[str] = field(default_factory=list)


def match_brace(text: str, open_at: int) -> int | None:
    """The `}` closing the Razor block opened at `text[open_at]`. Braces inside double-quoted
    strings (C# or HTML attributes) do not count; Razor comments must be blanked first."""
    depth = 0
    j = open_at
    in_str = False
    while j < len(text):
        c = text[j]
        if in_str:
            if c == "\\" and j + 1 < len(text):
                j += 2
                continue
            if c == '"' or c == "\n":
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return j
        j += 1
    return None


def _inside_tag(text: str, pos: int) -> bool:
    lt, gt = text.rfind("<", 0, pos), text.rfind(">", 0, pos)
    return lt > gt and not text[lt + 1 : lt + 2].isspace()


def _attr_name(key: str) -> str:
    return key.lstrip("@").replace("_", "-")


def _attr_value(expr: str) -> str | None:
    lit = string_lit(expr)
    if lit is not None:
        return html.escape(lit, quote=True)
    if expr.strip() == "null":
        return None
    return f"@({expr.strip()})"


def _attrs(pairs: list[tuple[str, str]], reserved: set[str]) -> str | None:
    out = []
    for k, v in pairs:
        name = _attr_name(k)
        if name.lower() in reserved:
            return None
        val = _attr_value(v)
        if val is None:
            continue
        out.append(f' {name}="{val}"')
    return "".join(out)


def _component_attr(name: str, expr: str) -> str:
    e = expr.strip()
    return f' {name}="@({e})"'


def action_link(raw: str) -> str | tuple[None, str]:
    """MVC 5 Html.ActionLink(...) -> <a href="@(Url.Action(...))" ...>text</a>.
    Overloads as MVC 5 resolves them: (text, action[, controller][, routeValues][, htmlAttributes])
    with a string literal in third place read as the controller. The URL is generated by
    ASP.NET Core's IUrlHelper (same route table, same ambient values)."""
    args = split_args(raw) if raw.strip() else []
    pos: list[str] = []
    named_args: dict[str, str] = {}
    for a in args:
        k, v = named(a)
        if k is None:
            if named_args:
                return None, "positional after named"
            pos.append(v)
        else:
            named_args[k] = v
    text = named_args.pop("linkText", pos[0] if pos else None)
    action = named_args.pop("actionName", pos[1] if len(pos) > 1 else None)
    if text is None or action is None:
        return None, "missing link text or action"
    controller = named_args.pop("controllerName", None)
    routes = named_args.pop("routeValues", None)
    attrs_expr = named_args.pop("htmlAttributes", None)
    rest = pos[2:]
    if rest and string_lit(rest[0]) is not None and controller is None:
        controller, rest = rest[0], rest[1:]
    if rest and routes is None:
        routes, rest = rest[0], rest[1:]
    if rest and attrs_expr is None:
        attrs_expr, rest = rest[0], rest[1:]
    if rest or named_args:
        return None, "protocol/host/fragment overload"
    if routes is not None and anon_obj(routes) is None:
        return None, "routeValues is not an anonymous object or null"
    if controller is not None and string_lit(controller) is None:
        return None, "controller is not a literal"
    if string_lit(action) is None:
        return None, "action is not a literal"
    lit = string_lit(text)
    if lit == "":
        return None, "empty link text (MVC 5 throws)"
    content = html.escape(lit, quote=False) if lit is not None else f"@({text.strip()})"
    url_args = [action.strip()]
    if controller is not None:
        url_args.append(controller.strip())
    if routes is not None and routes.strip() != "null":
        url_args.append(routes.strip())
    pairs = anon_obj(attrs_expr) if attrs_expr else []
    if pairs is None:
        return None, "htmlAttributes is not an anonymous object"
    attrs = _attrs(pairs, {"href"})
    if attrs is None:
        return None, "htmlAttributes sets href"
    return f'<a href="@(Url.Action({", ".join(url_args)}))"{attrs}>{content}</a>'


def _form_open(raw: str, ctx: ViewCtx) -> tuple[str, str] | tuple[None, str]:
    """Html.BeginForm(...) args -> (method, extra attributes) for a form posting back to the
    page that rendered it; anything else -> (None, why)."""
    args = split_args(raw) if raw.strip() else []
    if any(named(a)[0] is not None for a in args):
        return None, "named arguments"
    method, attrs_expr = "post", None
    if len(args) in (2, 3, 4):
        action, controller = string_lit(args[0]), string_lit(args[1])
        for a, v in ((args[0], action), (args[1], controller)):
            if v is None and a.strip() != "null":
                return None, "action / controller is not a literal"
        same = (action is None or action.lower() == ctx.view_name.lower()) and (
            controller is None
            or ctx.controller is None
            or controller.lower() == ctx.controller.lower()
        )
        if len(args) >= 3:
            m = _FORM_METHOD.match(args[2].strip())
            if not m:
                return None, "route values in a form (not converted)"
            method = m.group(1).lower()
        if len(args) == 4:
            attrs_expr = args[3]
        if not same:
            if method == "get":
                url = ", ".join(a.strip() for a in args[:2])
                return "get", f' action="@(Url.Action({url}))"'
            return None, "posts to another action (a person or the agent wires the target page)"
    elif args:
        return None, "route values in a form (not converted)"
    extra = ""
    if attrs_expr is not None:
        pairs = anon_obj(attrs_expr)
        if pairs is None:
            return None, "htmlAttributes is not an anonymous object"
        attrs = _attrs(pairs, {"method", "action"})
        if attrs is None:
            return None, "htmlAttributes sets method/action"
        extra = attrs
    return method, extra


def _bundle_tags(
    kind: str, args: list[str], bundles: dict[str, Bundle], indent: str
) -> tuple[str | None, list[str]]:
    tags: list[str] = []
    missing: list[str] = []
    for a in args:
        p = string_lit(a)
        if p is None:
            return None, [a]
        b = bundles.get(p.lower())
        files = b.files if b else []
        if b is None and p.lower().endswith((".js", ".css")):
            files = [p]
        if not files:
            missing.append(p)
            continue
        for f in files:
            url = html.escape("/" + f[2:] if f.startswith("~/") else f, quote=True)
            if kind == "Scripts":
                tags.append(f'<script src="{url}"></script>')
            else:
                tags.append(f'<link href="{url}" rel="stylesheet" />')
    if missing:
        return None, missing
    return ("\n" + indent).join(tags), []


def _indent(text: str, pos: int) -> str:
    start = text.rfind("\n", 0, pos) + 1
    m = re.match(r"[ \t]*", text[start:pos])
    return m.group(0) if m else ""


def convert_view(text: str, ctx: ViewCtx) -> ViewOut:
    res = ViewOut(ctx.path, text)
    scan = blank_comments(text)
    edits: list[Edit] = []

    def add(start: int, end: int, new: str, rule: str) -> None:
        edits.append(Edit(start, end, new, rule, line_of(text, start), text[start:end]))

    def taken(pos: int) -> bool:
        return any(e.start <= pos < e.end for e in edits)

    def flag(fid: str, pos: int, reason: str, human: bool) -> None:
        res.flags.append(
            {
                "id": fid,
                "line": line_of(text, pos),
                "human": human,
                "reason": reason,
                "text": _line_text(text, pos),
            }
        )

    m = _MODEL.search(scan)
    if m:
        res.model = m.group(1).strip()
        add(m.start(), m.end(), "", f"@model {res.model} -> @inherits LmaView<{res.model}>")
    for m in _USING_WEB.finditer(scan):
        add(m.start(), m.end(), "", f"drop @using {m.group(1)}")
    for m in _INHERITS.finditer(scan):
        flag(
            "inherits", m.start(), "custom view base class: port its members to the component", True
        )

    # @section X { ... } -> <SectionContent>
    for m in _SECTION.finditer(scan):
        close = match_brace(scan, m.end() - 1)
        if close is None:
            res.skipped.append(
                {"line": line_of(text, m.start()), "helper": "@section", "why": "unbalanced braces"}
            )
            continue
        name = ctx.sections.get(m.group(1).lower(), m.group(1))
        add(
            m.start(),
            m.end(),
            f'<SectionContent SectionName="{name}">',
            "@section -> <SectionContent>",
        )
        add(close, close + 1, "</SectionContent>", "@section end")

    # @using (Html.BeginForm(...)) { ... } -> <EditForm> (posts back to this page)
    form_spans: list[tuple[int, int]] = []
    for m in _FORM.finditer(scan):
        open_at = m.end() - 1
        close_paren = match_paren(scan, open_at)
        if close_paren is None:
            continue
        rest = re.match(r"\s*\)\s*\{", scan[close_paren + 1 :])
        if not rest:
            continue
        brace = close_paren + rest.end()
        end = match_brace(scan, brace)
        if end is None:
            continue
        got = _form_open(scan[open_at + 1 : close_paren], ctx)
        line = line_of(text, m.start())
        if got[0] is None:
            res.skipped.append({"line": line, "helper": "BeginForm", "why": got[1]})
            flag("form-not-converted", m.start(), f"Html.BeginForm not converted: {got[1]}", False)
            continue
        method, extra = got
        if method == "get":
            add(
                m.start(), brace + 1, f'<form method="get"{extra}>', "Html.BeginForm(GET) -> <form>"
            )
            add(end, end + 1, "</form>", "form end")
            res.forms.append(Form("", line, "get"))
            continue
        base = f"{ctx.controller or 'shared'}-{ctx.view_name}".lower()
        n = sum(1 for f in res.forms if f.method == "post")
        fname = base if n == 0 else f"{base}-{n + 1}"
        add(
            m.start(),
            brace + 1,
            f'<EditForm Model="FormModel" FormName="{fname}" method="post"{extra}>',
            "Html.BeginForm -> <EditForm> (SSR form post, antiforgery included)",
        )
        add(end, end + 1, "</EditForm>", "form end")
        res.forms.append(Form(fname, line, "post"))
        form_spans.append((brace, end))

    # @{ Html.RenderPartial("x", m); } / @{ Html.RenderAction("a", "c"); }
    for m in _RENDER_PARTIAL_BLOCK.finditer(scan):
        open_at = m.end() - 1
        close = match_paren(scan, open_at)
        tail = re.match(r"\s*;\s*\}", scan[close + 1 :]) if close is not None else None
        if close is None or tail is None:
            continue
        raw = scan[open_at + 1 : close]
        new = (_partial if m.group(1) == "RenderPartial" else _child)(raw, ctx, res)
        if isinstance(new, tuple):
            res.skipped.append(
                {"line": line_of(text, m.start()), "helper": m.group(1), "why": new[1]}
            )
            continue
        add(m.start(), close + 1 + tail.end(), new, f"Html.{m.group(1)} -> component")

    # bundles
    for m in _BUNDLE.finditer(scan):
        if taken(m.start()):
            continue
        open_at = m.end() - 1
        close = match_paren(scan, open_at)
        if close is None:
            continue
        tags, missing = _bundle_tags(
            m.group(1), split_args(scan[open_at + 1 : close]), ctx.bundles, _indent(text, m.start())
        )
        if tags is None:
            res.missing_bundles += missing
            flag(
                "bundle-unresolved",
                m.start(),
                f"bundle(s) not found in BundleConfig: {missing}",
                False,
            )
            continue
        add(m.start(), close + 1, tags, f"{m.group(1)}.Render -> static tags")
        if m.group(1) == "Scripts":
            res.scripts = True

    # layout parts
    for m in _RENDER_BODY.finditer(scan):
        add(m.start(), m.end(), "@Body", "@RenderBody() -> @Body")
    for m in _RENDER_SECTION.finditer(scan):
        name = ctx.sections.get(m.group(1).lower(), m.group(1))
        add(
            m.start(),
            m.end(),
            f'<SectionOutlet SectionName="{name}" />',
            "@RenderSection -> <SectionOutlet>",
        )
        if m.group(2) == "true":
            flag(
                "section-required",
                m.start(),
                "required section: Blazor does not enforce it; a person checks every page "
                "supplies it",
                False,
            )
    for m in _RENDER_SECTION_ASYNC.finditer(scan):
        flag("render-section-async", m.start(), "RenderSectionAsync: use <SectionOutlet>", False)

    # @Html.X(...)
    for m in _HTML_CALL.finditer(scan):
        if taken(m.start()):
            continue
        helper = m.group(1)
        open_at = m.end() - 1
        close = match_paren(scan, open_at)
        line = line_of(text, m.start())
        if close is None:
            res.skipped.append({"line": line, "helper": helper, "why": "unbalanced parentheses"})
            continue
        raw = scan[open_at + 1 : close]
        if helper == "ActionLink":
            if _inside_tag(scan, m.start()):
                res.skipped.append({"line": line, "helper": helper, "why": "inside an HTML tag"})
                continue
            out = action_link(raw)
            if isinstance(out, tuple):
                res.skipped.append({"line": line, "helper": helper, "why": out[1]})
                flag(
                    "action-link",
                    m.start(),
                    f"Html.ActionLink not converted ({out[1]}): "
                    'write the <a href="@(Url.Action(...))"> by hand',
                    False,
                )
                continue
            add(m.start(), close + 1, out, "Html.ActionLink -> <a href=Url.Action>")
            continue
        if helper in ("Partial", "RenderPartial"):
            out = _partial(raw, ctx, res)
            if isinstance(out, tuple):
                res.skipped.append({"line": line, "helper": helper, "why": out[1]})
                continue
            add(m.start(), close + 1, out, f"Html.{helper} -> component")
            continue
        if helper in ("Action", "RenderAction"):
            out = _child(raw, ctx, res)
            if isinstance(out, tuple):
                res.skipped.append({"line": line, "helper": helper, "why": out[1]})
                continue
            add(m.start(), close + 1, out, f"Html.{helper} -> child component")
            continue
        if helper == "AntiForgeryToken":
            inside = any(s < m.start() < e for s, e in form_spans)
            add(
                m.start(),
                close + 1,
                "" if inside else "<AntiforgeryToken />",
                "Html.AntiForgeryToken -> "
                + ("EditForm's token" if inside else "<AntiforgeryToken />"),
            )
            continue
        if helper in ctx.shim or helper in ctx.extension_helpers or helper == "RouteLink":
            if _inside_tag(scan, m.start()):
                if helper in ctx.string_helpers:
                    continue  # a string inside an attribute renders the same
                res.skipped.append(
                    {"line": line, "helper": helper, "why": "HTML helper inside an HTML tag"}
                )
                flag("helper-in-tag", m.start(), f"Html.{helper} inside an HTML tag", False)
                continue
            add(
                m.start(),
                close + 1,
                f"@H(Html.{helper}({text[open_at + 1 : close]}))",
                f"Html.{helper} -> @H(Html.{helper}) (ASP.NET Core IHtmlHelper)",
            )
            res.shimmed[helper] = res.shimmed.get(helper, 0) + 1
            continue
        if helper in ("BeginForm", "EndForm") or _inside_tag(scan, m.start()):
            res.skipped.append({"line": line, "helper": helper, "why": "no rule"})
            flag("helper-unknown", m.start(), f"Html.{helper}: no rule for this helper", False)
            continue
        # not a known MVC helper (a project extension, ported or not): rendered through
        # IHtmlHelper like the others, so its HTML is written as is (a bare `@Html.X()`
        # would be HTML-encoded by the component)
        add(
            m.start(),
            close + 1,
            f"@H(Html.{helper}({text[open_at + 1 : close]}))",
            f"Html.{helper} (no rule) -> @H(Html.{helper})",
        )
        res.shimmed[helper] = res.shimmed.get(helper, 0) + 1
        flag(
            "helper-unknown",
            m.start(),
            f"Html.{helper}: not an MVC helper (a project "
            "extension?): rendered through IHtmlHelper; check its output",
            False,
        )

    # HtmlString locals: `@x` writes them raw in a view, encoded in a component
    for vm in _HTML_STRING_VAR.finditer(scan):
        for u in re.finditer(rf"@{re.escape(vm.group(1))}\b(?![.(\[])", scan):
            if not taken(u.start()):
                add(u.start(), u.end(), f"@H({vm.group(1)})", "HtmlString local -> @H(...)")

    # ~/ in URLs (a view resolves it; a component does not)
    for m in _TILDE.finditer(scan):
        if not taken(m.start()):
            add(m.end() - 2, m.end(), "/", "~/ -> / (no path base)")

    for r in ctx.replace:
        for m in re.finditer(r["from"], scan, re.M):
            if taken(m.start()):
                continue
            add(m.start(), m.end(), m.expand(r["to"]), f"{r['id']}: {m.group(0).strip()}")

    seen: set[tuple[str, int]] = set()
    for f in ctx.flags:
        for m in re.finditer(f["pattern"], scan, re.M | re.I):
            key = (f["id"], line_of(text, m.start()))
            if key in seen:
                continue
            seen.add(key)
            flag(f["id"], m.start(), f["reason"], bool(f.get("human")))
    for helper in sorted(ctx.extension_helpers):
        for m in re.finditer(rf"\bHtml\.{re.escape(helper)}\s*\(", scan):
            flag(
                "htmlhelper-extension-call",
                m.start(),
                f"call to the project's HtmlHelper "
                f"extension {helper}: port it to IHtmlHelper with identical output",
                True,
            )
    if ctx.kind == "view" and (res.scripts or _SCRIPT_SRC.search(scan)):
        res.scripts = True
        flag(
            "client-script",
            0,
            "the view includes scripts (client-side behaviour): kept as "
            "static tags on the SSR page; a person decides whether a part needs interactivity",
            True,
        )

    res.text, res.edits = apply_edits(text, edits)
    return res


def _partial(raw: str, ctx: ViewCtx, res: ViewOut) -> str | tuple[None, str]:
    args = split_args(raw) if raw.strip() else []
    if not args or len(args) > 2 or any(named(a)[0] is not None for a in args):
        return None, "ViewDataDictionary or named arguments"
    name = string_lit(args[0])
    if name is None:
        return None, "partial name is not a literal"
    comp = ctx.partial(name)
    if comp is None:
        return None, f"partial {name!r} not found"
    res.partials.append(comp)
    model = args[1] if len(args) == 2 else "Model"
    return f"<{comp}{_component_attr('ModelArg', model)} />"


def _child(raw: str, ctx: ViewCtx, res: ViewOut) -> str | tuple[None, str]:
    args = split_args(raw) if raw.strip() else []
    if not args or len(args) > 2:
        return None, "route values for a child action"
    action = string_lit(args[0])
    controller = string_lit(args[1]) if len(args) == 2 else None
    if action is None or (len(args) == 2 and controller is None):
        return None, "action / controller is not a literal"
    comp = ctx.child(action, controller or ctx.controller)
    if comp is None:
        return None, f"no child component for {controller or ctx.controller}.{action}"
    res.children.append(comp)
    return f"<{comp} />"


def _line_text(text: str, pos: int) -> str:
    s = text.rfind("\n", 0, pos) + 1
    e = text.find("\n", pos)
    return text[s : e if e != -1 else len(text)].strip()[:160]
