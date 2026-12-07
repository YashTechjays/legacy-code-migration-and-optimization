"""MVC 5 Razor view -> ASP.NET Core Razor view, one file, deterministic.

Every rewrite is an `Edit` at a legacy line; calls that cannot be converted exactly are
kept (they still exist on IHtmlHelper, or they are listed for the agent). Nothing here
calls a model.
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from lma.paths.f2_razor.bundles import Bundle
from lma.paths.f2_razor.csharp import (
    anon_obj,
    lambda_path,
    match_paren,
    named,
    split_args,
    string_lit,
)

_CALL = re.compile(r"@(Html|Scripts|Styles)\.(\w+)\s*\(")
_RENDER_PARTIAL_BLOCK = re.compile(r"@\{\s*Html\.RenderPartial\s*\(")
_RENDER_PARTIAL_STMT = re.compile(r"(?<![\w.@])Html\.RenderPartial\s*\(")
_USING = re.compile(r"^[ \t]*@using\s+(System\.Web(?:\.[\w.]+)?)\s*;?[ \t]*\r?\n", re.M)
_COMMENT = re.compile(r"@\*.*?\*@", re.S)


@dataclass
class Edit:
    start: int
    end: int
    new: str
    rule: str
    line: int
    before: str


@dataclass
class ViewResult:
    path: str
    text: str
    edits: list[Edit] = field(default_factory=list)
    kept: dict[str, int] = field(default_factory=dict)  # helper -> count kept as is
    skipped: list[dict[str, Any]] = field(default_factory=list)  # convertible, but not safe
    flags: list[dict[str, Any]] = field(default_factory=list)  # no mapping: agent / person
    missing_bundles: list[str] = field(default_factory=list)


def blank_comments(text: str) -> str:
    """Razor comments replaced by spaces (newlines kept), so offsets and lines still match."""
    return _COMMENT.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _inside_tag(text: str, pos: int) -> bool:
    lt, gt = text.rfind("<", 0, pos), text.rfind(">", 0, pos)
    return lt > gt and not text[lt + 1 : lt + 2].isspace()


def _indent(text: str, pos: int) -> str:
    start = text.rfind("\n", 0, pos) + 1
    m = re.match(r"[ \t]*", text[start:pos])
    return m.group(0) if m else ""


def _attr_name(key: str) -> str:
    return key.lstrip("@").replace("_", "-")


def _attr_value(expr: str) -> str | None:
    """A C# value as an HTML attribute value: literals escaped, expressions as @(...)."""
    lit = string_lit(expr)
    if lit is not None:
        return html.escape(lit, quote=True)
    if expr.strip() in ("null",):
        return None
    if '"' in expr:
        return None  # would end the attribute: not safe in a tag-helper attribute
    return f"@({expr.strip()})"


def _attrs(pairs: list[tuple[str, str]], reserved: set[str]) -> str | None:
    out = []
    for k, v in pairs:
        name = _attr_name(k)
        if name.lower() in reserved or name.lower().startswith("asp-"):
            return None
        val = _attr_value(v)
        if val is None:
            continue
        out.append(f' {name}="{val}"')
    return "".join(out)


class _Args:
    """Positional + named arguments of one call."""

    def __init__(self, raw: str) -> None:
        self.pos: list[str] = []
        self.named: dict[str, str] = {}
        for a in split_args(raw) if raw.strip() else []:
            k, v = named(a)
            if k is None:
                if self.named:
                    raise ValueError("positional after named")
                self.pos.append(v)
            else:
                self.named[k] = v

    def take(self, i: int, name: str) -> str | None:
        if name in self.named:
            return self.named.pop(name)
        return self.pos[i] if i < len(self.pos) else None


Conv = Callable[[_Args], "str | tuple[None, str]"]


def _model_for(a: _Args, name: str = "expression") -> str | None:
    e = a.take(0, name)
    return lambda_path(e) if e else None


def conv_label_for(a: _Args) -> str | tuple[None, str]:
    path = _model_for(a)
    if path is None:
        return None, "not a model lambda"
    rest = a.pos[1:]
    text: str | None = a.named.pop("labelText", None)
    attrs_expr = a.named.pop("htmlAttributes", None)
    if rest:
        lit = string_lit(rest[0])
        if lit is not None:
            text = rest[0]
            rest = rest[1:]
        if rest and attrs_expr is None:
            attrs_expr = rest[0]
            rest = rest[1:]
    if rest or a.named:
        return None, "unexpected arguments"
    attrs = _attrs(anon_obj(attrs_expr) or [], {"for"}) if attrs_expr else ""
    if attrs is None or (attrs_expr and anon_obj(attrs_expr) is None):
        return None, "htmlAttributes is not an anonymous object"
    content = ""
    if text is not None:
        lit = string_lit(text)
        if lit is None:
            return None, "label text is not a literal"
        content = html.escape(lit, quote=False)
    return f'<label asp-for="{path}"{attrs}>{content}</label>'


def _input(kind: str) -> Conv:
    def conv(a: _Args) -> str | tuple[None, str]:
        path = _model_for(a)
        if path is None:
            return None, "not a model lambda"
        rest = a.pos[1:]
        fmt = a.named.pop("format", None)
        attrs_expr = a.named.pop("htmlAttributes", None)
        if kind == "text" and rest and string_lit(rest[0]) is not None:
            fmt, rest = rest[0], rest[1:]
        if rest and attrs_expr is None:
            attrs_expr, rest = rest[0], rest[1:]
        if rest or a.named:
            return None, "unexpected arguments"
        pairs = anon_obj(attrs_expr) if attrs_expr else []
        if pairs is None:
            return None, "htmlAttributes is not an anonymous object"
        if any(k.lstrip("@").lower() == "htmlattributes" for k, _ in pairs):
            return None, "EditorFor-style nested htmlAttributes"
        attrs = _attrs(pairs, {"type", "name"})
        if attrs is None:
            return None, "htmlAttributes sets type/name"
        f = ""
        if fmt is not None:
            lit = string_lit(fmt)
            if lit is None:
                return None, "format is not a literal"
            f = f' asp-format="{html.escape(lit, quote=True)}"'
        return f'<input asp-for="{path}" type="{kind}"{f}{attrs} />'

    return conv


def conv_valmsg_for(a: _Args) -> str | tuple[None, str]:
    path = _model_for(a)
    if path is None:
        return None, "not a model lambda"
    msg = a.take(1, "validationMessage")
    attrs_expr = a.take(2, "htmlAttributes")
    if len(a.pos) > 3 or a.named:
        return None, "custom tag or extra arguments"
    if msg is not None and string_lit(msg) != "":
        return None, "custom validation message"
    pairs = anon_obj(attrs_expr) if attrs_expr else []
    if pairs is None:
        return None, "htmlAttributes is not an anonymous object"
    attrs = _attrs(pairs, set())
    if attrs is None:
        return None, "unsupported attribute"
    return f'<span asp-validation-for="{path}"{attrs}></span>'


def conv_valsummary(a: _Args) -> str | tuple[None, str]:
    excl = a.take(0, "excludePropertyErrors")
    msg = a.take(1, "message")
    attrs_expr = a.take(2, "htmlAttributes")
    if len(a.pos) > 3 or a.named:
        return None, "extra arguments"
    if excl is not None and excl.strip() not in ("true", "false"):
        if string_lit(excl) is not None:
            return None, "message-only overload"
        return None, "excludePropertyErrors is not a literal"
    if msg is not None and string_lit(msg) != "":
        return None, "summary message"
    pairs = anon_obj(attrs_expr) if attrs_expr else []
    if pairs is None:
        return None, "htmlAttributes is not an anonymous object"
    attrs = _attrs(pairs, set())
    if attrs is None:
        return None, "unsupported attribute"
    mode = "ModelOnly" if (excl or "").strip() == "true" else "All"
    return f'<div asp-validation-summary="{mode}"{attrs}></div>'


def conv_action_link(a: _Args) -> str | tuple[None, str]:
    text = a.take(0, "linkText")
    action = a.take(1, "actionName")
    if text is None or action is None:
        return None, "missing link text or action"
    controller = a.named.pop("controllerName", None)
    routes = a.named.pop("routeValues", None)
    attrs_expr = a.named.pop("htmlAttributes", None)
    rest = a.pos[2:]
    if rest and string_lit(rest[0]) is not None and controller is None:
        controller, rest = rest[0], rest[1:]
    if rest and routes is None:
        routes, rest = rest[0], rest[1:]
    if rest and attrs_expr is None:
        attrs_expr, rest = rest[0], rest[1:]
    if rest or a.named:
        return None, "protocol/host/fragment overload"
    lit = string_lit(text)
    if lit == "":
        return None, "empty link text (MVC 5 throws)"
    content = html.escape(lit, quote=False) if lit is not None else f"@({text.strip()})"
    out = ["<a"]
    for name, expr in (("asp-action", action), ("asp-controller", controller)):
        if expr is None:
            continue
        v = _attr_value(expr)
        if v is None:
            return None, f"{name} value cannot be an attribute"
        out.append(f' {name}="{v}"')
    rpairs = anon_obj(routes) if routes else []
    if rpairs is None:
        return None, "routeValues is not an anonymous object"
    for k, v in rpairs:
        key = k.lstrip("@")
        if key.lower() in ("controller", "action"):
            return None, "routeValues override controller/action"
        val = _attr_value(v)
        if val is None and v.strip() != "null":
            return None, "route value cannot be an attribute"
        if val is None:
            continue
        out.append(f' {"asp-area" if key.lower() == "area" else "asp-route-" + key}="{val}"')
    pairs = anon_obj(attrs_expr) if attrs_expr else []
    if pairs is None:
        return None, "htmlAttributes is not an anonymous object"
    attrs = _attrs(pairs, {"href"})
    if attrs is None:
        return None, "htmlAttributes sets href"
    out.append(attrs)
    return "".join(out) + f">{content}</a>"


def conv_partial(a: _Args) -> str | tuple[None, str]:
    name = a.take(0, "partialViewName")
    model = a.take(1, "model")
    if name is None or len(a.pos) > 2 or a.named:
        return None, "ViewDataDictionary overload"
    lit = string_lit(name)
    if lit is None:
        return None, "partial name is not a literal"
    out = f'<partial name="{html.escape(lit, quote=True)}"'
    if model is not None:
        m = model.strip()
        if '"' in m and "'" in m:
            return None, "model expression has quotes"
        q = "'" if '"' in m else '"'
        out += f" model={q}{m}{q}"
    return out + " />"


CONVERTERS: dict[str, Conv] = {
    "LabelFor": conv_label_for,
    "TextBoxFor": _input("text"),
    "HiddenFor": _input("hidden"),
    "PasswordFor": _input("password"),
    "ValidationMessageFor": conv_valmsg_for,
    "ValidationSummary": conv_valsummary,
    "ActionLink": conv_action_link,
    "Partial": conv_partial,
}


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
            files = [p]  # Scripts.Render("~/Scripts/x.js") renders the file itself
        if not files:
            missing.append(p)
            continue
        for f in files:
            if kind == "Scripts":
                tags.append(f'<script src="{html.escape(f, quote=True)}"></script>')
            else:
                tags.append(f'<link href="{html.escape(f, quote=True)}" rel="stylesheet" />')
    if missing:
        return None, missing
    return ("\n" + indent).join(tags), []


def convert_view(
    path: str,
    text: str,
    *,
    convert: set[str],
    keep: set[str],
    replace: list[dict[str, str]],
    flags: list[dict[str, Any]],
    bundles: dict[str, Bundle],
    extension_helpers: set[str] | None = None,
) -> ViewResult:
    res = ViewResult(path, text)
    scan = blank_comments(text)
    edits: list[Edit] = []

    def add(start: int, end: int, new: str, rule: str) -> None:
        edits.append(Edit(start, end, new, rule, line_of(text, start), text[start:end]))

    # @using System.Web.* lines
    for m in _USING.finditer(scan):
        add(m.start(), m.end(), "", f"drop @using {m.group(1)}")

    # @{ Html.RenderPartial("x", m); }  -> <partial ... />
    for m in _RENDER_PARTIAL_BLOCK.finditer(scan):
        open_at = m.end() - 1
        close = match_paren(scan, open_at)
        if close is None:
            continue
        tail = re.match(r"\s*;\s*\}", scan[close + 1 :])
        if not tail or "RenderPartial" not in convert:
            continue
        conv = conv_partial(_Args(scan[open_at + 1 : close]))
        if isinstance(conv, tuple):
            res.skipped.append({"line": line_of(text, m.start()), "helper": "RenderPartial",
                                "why": conv[1]})  # fmt: skip
            continue
        add(m.start(), close + 1 + tail.end(), conv, "Html.RenderPartial -> <partial>")
    taken = [(e.start, e.end) for e in edits]

    # Html.RenderPartial(...) statements left inside larger code blocks
    for m in _RENDER_PARTIAL_STMT.finditer(scan):
        if any(s <= m.start() < e for s, e in taken):
            continue
        add(
            m.start(),
            m.end(),
            "await Html.RenderPartialAsync(",
            "Html.RenderPartial -> await Html.RenderPartialAsync",
        )

    # @Html.X(...), @Scripts.Render(...), @Styles.Render(...)
    for m in _CALL.finditer(scan):
        owner, helper = m.group(1), m.group(2)
        if any(s <= m.start() < e for s, e in taken):
            continue
        open_at = m.end() - 1
        close = match_paren(scan, open_at)
        if close is None:
            res.skipped.append({"line": line_of(text, m.start()), "helper": helper,
                                "why": "unbalanced parentheses"})  # fmt: skip
            continue
        raw = scan[open_at + 1 : close]
        line = line_of(text, m.start())
        if owner in ("Scripts", "Styles"):
            key = f"{owner}.{helper}"
            if helper != "Render" or key not in convert:
                continue
            new, missing = _bundle_tags(owner, split_args(raw), bundles, _indent(text, m.start()))
            if new is None:
                res.missing_bundles += missing
                res.flags.append({"id": "bundle-unresolved", "line": line, "human": False,
                                  "reason": f"bundle(s) not found in BundleConfig: {missing}",
                                  "text": text[m.start(): close + 1][:160]})  # fmt: skip
                continue
            add(m.start(), close + 1, new, f"{key} -> static tags")
            continue
        if extension_helpers and helper in extension_helpers:
            continue  # flagged by the extension scan below
        if helper in convert and helper in CONVERTERS:
            if _inside_tag(scan, m.start()):
                res.skipped.append({"line": line, "helper": helper, "why": "inside an HTML tag"})
                res.kept[helper] = res.kept.get(helper, 0) + 1
                continue
            try:
                out = CONVERTERS[helper](_Args(raw))
            except ValueError as e:
                out = (None, str(e))
            if isinstance(out, tuple):
                res.skipped.append({"line": line, "helper": helper, "why": out[1]})
                if helper == "Partial":
                    add(
                        m.start(),
                        m.start() + len("@Html.Partial"),
                        "@await Html.PartialAsync",
                        "Html.Partial -> await Html.PartialAsync",
                    )
                else:
                    res.kept[helper] = res.kept.get(helper, 0) + 1
                continue
            add(m.start(), close + 1, out, f"Html.{helper} -> tag helper")
        elif helper in keep:
            res.kept[helper] = res.kept.get(helper, 0) + 1

    # plain text rewrites
    for r in replace:
        for m in re.finditer(r["from"], scan):
            if any(s <= m.start() < e for s, e in ((x.start, x.end) for x in edits)):
                continue
            add(m.start(), m.end(), r["to"], f"{r['id']}: {m.group(0)} -> {r['to']}")

    # flags: no deterministic mapping (one per rule and line)
    seen: set[tuple[str, int]] = set()
    for f in flags:
        for m in re.finditer(f["pattern"], scan, re.M):
            if (f["id"], line_of(text, m.start())) in seen:
                continue
            seen.add((f["id"], line_of(text, m.start())))
            res.flags.append(
                {
                    "id": f["id"],
                    "line": line_of(text, m.start()),
                    "human": bool(f.get("human")),
                    "reason": f["reason"],
                    "text": _line_text(text, m.start()),
                }
            )
    for helper in sorted(extension_helpers or ()):
        for m in re.finditer(rf"\bHtml\.{re.escape(helper)}\s*\(", scan):
            res.flags.append(
                {
                    "id": "htmlhelper-extension-call",
                    "line": line_of(text, m.start()),
                    "human": True,
                    "reason": f"call to the project's HtmlHelper extension {helper}: port it to "
                    "IHtmlHelper with identical output",
                    "text": _line_text(text, m.start()),
                }
            )

    res.text, res.edits = apply_edits(text, edits)
    return res


def _line_text(text: str, pos: int) -> str:
    s = text.rfind("\n", 0, pos) + 1
    e = text.find("\n", pos)
    return text[s : e if e != -1 else len(text)].strip()[:160]


def apply_edits(text: str, edits: list[Edit]) -> tuple[str, list[Edit]]:
    """(new text, the edits applied). Overlapping edits: the earlier one wins."""
    out: list[str] = []
    applied: list[Edit] = []
    last = 0
    for e in sorted(edits, key=lambda x: (x.start, -x.end)):
        if e.start < last:
            continue
        out.append(text[last : e.start])
        out.append(e.new)
        applied.append(e)
        last = e.end
    out.append(text[last:])
    return "".join(out), applied
