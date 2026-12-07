"""Web Forms (.aspx / .ascx / .master) -> a behaviour spec and a Razor Pages DRAFT.

Never migrated automatically (CLAUDE.md "Do not"): the spec lists every server control,
event handler, data binding, ViewState / postback / session use with its line, so a person
can port the page; the draft is a starting point for that person (same layout, inputs
bound to a PageModel, one handler per button event, everything else marked TODO with the
legacy line). Deterministic, no model.
"""

from __future__ import annotations

import html
import posixpath
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from lma.paths.f2_razor.convert import rules
from lma.paths.f2_razor.razor import line_of

MARKUP_EXT = (".aspx", ".ascx", ".master")
_DIRECTIVE = re.compile(r"<%@\s*(\w+)((?:[^%]|%(?!>))*)%>", re.S)
_ATTR = re.compile(r"([\w:.-]+)\s*=\s*(\"[^\"]*\"|'[^']*')", re.S)
_SERVER_TAG = re.compile(r"<(\w+):(\w+)\b((?:[^>\"']|\"[^\"]*\"|'[^']*')*?)(/?)>", re.S)
_HTML_SERVER = re.compile(
    r"<(\w+)(?![\w:])((?:[^>\"']|\"[^\"]*\"|'[^']*')*\brunat\s*=\s*[\"']server[\"'](?:[^>\"']|\"[^\"]*\"|'[^']*')*?)(/?)>",
    re.S | re.I,
)
_BINDING = re.compile(r"<%(#:|#|:|=|\$)\s*(.*?)\s*%>", re.S)
_CODE_BLOCK = re.compile(r"<%(?![@#:=$-])(.*?)%>", re.S)
_HANDLER = re.compile(
    r"\b(?:protected|public|private|internal)\s+(?:override\s+|virtual\s+|async\s+)*"
    r"(?:void|Task)\s+(\w+)\s*\(\s*object\s+\w+\s*,\s*[\w.]*EventArgs\s+\w+\s*\)"
)


_TEXTBOX_VALUE = re.compile(
    r"(<asp:TextBox\b(?:[^>\"']|\"[^\"]*\"|'[^']*')*?)>([^<\n]*)</asp:TextBox\s*>", re.I
)


def _inline_values(text: str) -> str:
    """`<asp:TextBox ...>0.00</asp:TextBox>` -> `<asp:TextBox ... Text="0.00" />` (same lines)."""

    def sub(m: re.Match[str]) -> str:
        v = m.group(2).strip()
        if not v:
            return m.group(1) + " />"
        return m.group(1) + f' Text="{html.escape(v, quote=True)}" />'

    return _TEXTBOX_VALUE.sub(sub, text)


def _attrs(raw: str) -> dict[str, str]:
    return {k: v[1:-1] for k, v in _ATTR.findall(raw)}


@dataclass
class Control:
    tag: str  # asp:TextBox, uc:Header, input (HTML server control)
    id: str | None
    line: int
    category: str  # input | button | display | data | validator | datasource | layout | other
    attrs: dict[str, str] = field(default_factory=dict)
    events: dict[str, str] = field(default_factory=dict)  # OnClick -> handler


@dataclass
class Handler:
    name: str
    file: str
    line_start: int
    line_end: int
    wired_by: list[str] = field(default_factory=list)  # control ids / page lifecycle


@dataclass
class PageSpec:
    path: str
    kind: str  # page | control | master
    directive: dict[str, str] = field(default_factory=dict)
    code_behind: str | None = None
    controls: list[Control] = field(default_factory=list)
    bindings: list[dict[str, Any]] = field(default_factory=list)
    code_blocks: list[int] = field(default_factory=list)
    handlers: list[Handler] = field(default_factory=list)
    markers: dict[str, list[str]] = field(default_factory=dict)  # kind -> ["file:line", ...]
    registered: list[dict[str, str]] = field(default_factory=list)  # <%@ Register %>
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _category(name: str, wf: dict[str, Any]) -> str:
    if name in wf["inputs"]:
        return "input"
    if name in wf["buttons"]:
        return "button"
    if name in wf["display"]:
        return "display"
    if name in wf["data"]:
        return "data"
    if name in wf["validators"]:
        return "validator"
    if name in wf["datasources"]:
        return "datasource"
    if name in ("Content", "ContentPlaceHolder", "ScriptManager", "UpdatePanel"):
        return "layout"
    return "other"


def _block_end(text: str, prefix: str, name: str, start: int) -> int:
    """End of `<prefix:name ...> ... </prefix:name>` (nesting counted)."""
    open_rx = re.compile(rf"<{prefix}:{name}\b", re.I)
    close_rx = re.compile(rf"</{prefix}:{name}\s*>", re.I)
    depth, pos = 0, start
    while True:
        o = open_rx.search(text, pos)
        c = close_rx.search(text, pos)
        if c is None:
            return len(text)
        if o is not None and o.start() < c.start():
            tag_end = text.find(">", o.start())
            if tag_end != -1 and text[tag_end - 1] != "/":
                depth += 1
            pos = (tag_end if tag_end != -1 else o.end()) + 1
            continue
        depth -= 1
        pos = c.end()
        if depth <= 0:
            return c.end()


def parse_markup(repo: Path, rel: str) -> PageSpec:
    wf = rules()["webforms"]
    text = _inline_values((repo / rel).read_text(encoding="utf-8-sig", errors="replace"))
    ext = posixpath.splitext(rel)[1].lower()
    spec = PageSpec(rel, {".aspx": "page", ".ascx": "control", ".master": "master"}[ext])
    for m in _DIRECTIVE.finditer(text):
        d, attrs = m.group(1), _attrs(m.group(2))
        if d.lower() in ("page", "control", "master"):
            spec.directive = attrs
        elif d.lower() == "register":
            spec.registered.append(attrs)
    cb = spec.directive.get("CodeBehind") or spec.directive.get("CodeFile")
    if cb:
        spec.code_behind = posixpath.normpath(posixpath.join(posixpath.dirname(rel), cb))
    for m in _SERVER_TAG.finditer(text):
        prefix, name, raw = m.group(1), m.group(2), m.group(3)
        if prefix.lower() in ("html", "xml"):
            continue
        a = _attrs(raw)
        events = {k: v for k, v in a.items() if k in wf["events"] or k.startswith("On")}
        spec.controls.append(
            Control(
                f"{prefix}:{name}",
                a.get("ID"),
                line_of(text, m.start()),
                _category(name, wf) if prefix.lower() == "asp" else "user-control",
                {k: v for k, v in a.items() if k not in events and k.lower() != "runat"},
                events,
            )
        )
    for m in _HTML_SERVER.finditer(text):
        tag = m.group(1)
        if ":" in tag:
            continue
        a = _attrs(m.group(2))
        spec.controls.append(
            Control(tag, a.get("id") or a.get("ID"), line_of(text, m.start()), "html-server",
                    {k: v for k, v in a.items() if k.lower() != "runat"})
        )  # fmt: skip
    spec.controls.sort(key=lambda c: c.line)
    for m in _BINDING.finditer(text):
        spec.bindings.append(
            {"line": line_of(text, m.start()), "kind": m.group(1), "expr": m.group(2)[:200]}
        )
    spec.code_blocks = [line_of(text, m.start()) for m in _CODE_BLOCK.finditer(text)]
    for kind, pat in wf["code_markers"].items():
        for mm in re.finditer(pat, text):
            spec.markers.setdefault(kind, []).append(f"{rel}:{line_of(text, mm.start())}")
    if spec.code_behind and (repo / spec.code_behind).is_file():
        code = (repo / spec.code_behind).read_text(encoding="utf-8-sig", errors="replace")
        wired: dict[str, list[str]] = {}
        for c in spec.controls:
            for ev, h in c.events.items():
                wired.setdefault(h, []).append(f"{c.id or c.tag}.{ev}")
        for m in _HANDLER.finditer(code):
            name = m.group(1)
            start = line_of(code, m.start())
            spec.handlers.append(
                Handler(name, spec.code_behind, start, _method_end(code, m.end(), start),
                        wired.get(name, ["page lifecycle"] if name.startswith("Page_") else []))
            )  # fmt: skip
        for kind, pat in wf["code_markers"].items():
            for mm in re.finditer(pat, code):
                spec.markers.setdefault(kind, []).append(
                    f"{spec.code_behind}:{line_of(code, mm.start())}"
                )
        for h, by in wired.items():
            if not any(x.name == h for x in spec.handlers):
                spec.notes.append(
                    f"handler {h} (wired by {', '.join(by)}) not found in code-behind"
                )
    elif spec.code_behind:
        spec.notes.append(f"code-behind {spec.code_behind} not found")
    return spec


def _method_end(code: str, pos: int, start_line: int) -> int:
    o = code.find("{", pos)
    if o == -1:
        return start_line
    depth = 0
    for j in range(o, len(code)):
        if code[j] == "{":
            depth += 1
        elif code[j] == "}":
            depth -= 1
            if depth == 0:
                return line_of(code, j)
    return line_of(code, len(code))


def find_markup(repo: Path, project_dir: str) -> list[str]:
    base = repo / project_dir if project_dir else repo
    out = []
    for p in sorted(base.rglob("*")):
        rel = p.relative_to(repo).as_posix()
        if (
            p.is_file()
            and p.suffix.lower() in MARKUP_EXT
            and not {"bin", "obj"} & set(rel.lower().split("/"))
        ):
            out.append(rel)
    return out


# ---------------------------------------------------------------------------- draft
def _class_name(spec: PageSpec) -> str:
    inh = spec.directive.get("Inherits", "")
    name = inh.rsplit(".", 1)[-1] if inh else posixpath.splitext(posixpath.basename(spec.path))[0]
    return re.sub(r"\W", "_", name).strip("_") or "Page"


def _namespace(spec: PageSpec, default: str) -> str:
    inh = spec.directive.get("Inherits", "")
    return inh.rsplit(".", 1)[0] if "." in inh else default


def _prop(cid: str) -> str:
    p = re.sub(r"\W", "_", cid)
    return p[0].upper() + p[1:] if p else "Value"


def draft_page(repo: Path, spec: PageSpec, project_dir: str, root_ns: str) -> dict[str, str]:
    """{draft path (repo-relative): content}: a Razor Page (+ PageModel) for an .aspx, a
    partial for an .ascx, a _Layout for a .master. Drafts are never built into the app."""
    wf = rules()["webforms"]
    text = _inline_values((repo / spec.path).read_text(encoding="utf-8-sig", errors="replace"))
    rel_in_proj = posixpath.relpath(spec.path, project_dir) if project_dir else spec.path
    stem, _ = posixpath.splitext(rel_in_proj)
    cls = _class_name(spec)
    ns = _namespace(spec, root_ns)
    page_ns = f"{root_ns}.Pages" + (
        "." + ".".join(_prop(x) for x in posixpath.dirname(stem).split("/"))
        if posixpath.dirname(stem)
        else ""
    )
    inputs = [c for c in spec.controls if c.category == "input" and c.id]
    labels = [c for c in spec.controls if c.tag in ("asp:Label", "asp:Literal") and c.id]
    buttons = [c for c in spec.controls if c.category == "button"]
    validators = [c for c in spec.controls if c.category == "validator"]
    by_handler = {h.name: h for h in spec.handlers}

    body = _DIRECTIVE.sub("", text)
    body = _convert_markup(body, spec, wf)
    if spec.kind == "master":
        out_path = posixpath.join(
            project_dir, "Pages", "Shared", f"_{_prop(posixpath.basename(stem))}Layout.cshtml"
        )
        return {out_path: _header(spec) + body.strip() + "\n"}
    if spec.kind == "control":
        out_path = posixpath.join(
            project_dir, "Pages", "Shared", f"_{_prop(posixpath.basename(stem))}.cshtml"
        )
        return {out_path: _header(spec) + body.strip() + "\n"}

    page_path = posixpath.join(project_dir, "Pages", f"{stem}.cshtml")
    model = f"{page_ns}.{cls}Model"
    page = "@page\n" + f"@model {model}\n" + _header(spec) + body.strip() + "\n"
    lines = [
        "// DRAFT generated by lma ui-port (F2) from a Web Forms page: a person ports and reviews",
        f"// it; it is not part of the build. Legacy: {spec.path}"
        + (f", code-behind {spec.code_behind}" if spec.code_behind else ""),
        "using System.Collections.Generic;",
        "using System.ComponentModel.DataAnnotations;",
        "using Microsoft.AspNetCore.Mvc;",
        "using Microsoft.AspNetCore.Mvc.RazorPages;",
        "using Microsoft.AspNetCore.Mvc.Rendering;",
        "",
        f"namespace {page_ns}",
        "{",
        f"    // legacy class: {ns}.{cls}",
        f"    public class {cls}Model : PageModel",
        "    {",
    ]
    for c in inputs:
        kind = wf["inputs"][c.tag.split(":")[1]]["type"]
        for v in validators:
            if v.attrs.get("ControlToValidate") == c.id:
                lines.append(f"        {_validation_attr(v)}  // {spec.path}:{v.line}")
        lines.append(f"        [BindProperty]  // {c.tag} {c.id}, {spec.path}:{c.line}")
        init = c.attrs.get("Text") if kind == "string" else None
        default = f' = "{init}";' if init else ""
        lines.append(f"        public {kind} {_prop(c.id or '')} {{ get; set; }}{default}")
        if c.tag in ("asp:DropDownList", "asp:ListBox", "asp:RadioButtonList", "asp:CheckBoxList"):
            src = c.attrs.get("SelectMethod") or c.attrs.get("DataSourceID") or "code-behind"
            lines.append(
                f"        public IEnumerable<SelectListItem> {_prop(c.id or '')}Items"
                " { get; set; }"
                f" = new List<SelectListItem>();  // TODO(person): items from {src}"
            )
        lines.append("")
    for c in labels:
        lines.append(
            f"        public string {_prop(c.id or '')} {{ get; set; }}"
            f"  // {c.tag}, {spec.path}:{c.line}"
        )
    if labels:
        lines.append("")
    lifecycle = [h for h in spec.handlers if h.name.startswith("Page_")]
    lines.append("        public void OnGet()")
    lines.append("        {")
    for h in lifecycle:
        lines.append(f"            // TODO(person): port {h.name} "
                     f"({h.file}:{h.line_start}-{h.line_end}); "
                     "IsPostBack branches belong in the POST handlers")  # fmt: skip
    lines.append("        }")
    seen: set[str] = set()
    for b in buttons:
        hn = next(iter(b.events.values()), None)
        hname = _prop(hn or b.id or "Submit")
        if hname in seen:
            continue
        seen.add(hname)
        legacy = by_handler.get(hn or "")
        if hn is None:
            src = "no server event wired (a plain postback: check Page_Load / IsPostBack)"
        elif legacy:
            src = f"legacy handler {hn} ({legacy.file}:{legacy.line_start}-{legacy.line_end})"
        else:
            src = f"legacy handler {hn} (not found in the code-behind)"
        lines += [
            "",
            f"        // {b.tag} {b.id or ''} {spec.path}:{b.line} -> {src}",
            f"        public IActionResult OnPost{hname}()",
            "        {",
            "            if (!ModelState.IsValid)",
            "            {",
            "                return Page();",
            "            }",
            f"            // TODO(person): port {hn or 'the postback logic'} here"
            " (ViewState / Session / redirects are listed in the spec)",
            "            return Page();",
            "        }",
        ]
    lines += ["    }", "}", ""]
    return {page_path: page, page_path + ".cs": "\n".join(lines)}


def _validation_attr(v: Control) -> str:
    msg = v.attrs.get("ErrorMessage", "")
    m = f'ErrorMessage = "{msg.replace(chr(34), chr(39))}"' if msg else ""
    t = v.tag.split(":")[1]
    if t == "RequiredFieldValidator":
        return f"[Required({m})]"
    if t == "RangeValidator":
        lo, hi = v.attrs.get("MinimumValue", "0"), v.attrs.get("MaximumValue", "0")
        typ = {
            "Currency": "decimal",
            "Double": "double",
            "Integer": "int",
            "Date": "System.DateTime",
        }.get(v.attrs.get("Type", "String"), "string")
        return f'[Range(typeof({typ}), "{lo}", "{hi}"{", " + m if m else ""})]'
    if t == "RegularExpressionValidator":
        rx = v.attrs.get("ValidationExpression", "").replace("\\", "\\\\").replace('"', '\\"')
        return f'[RegularExpression("{rx}"{", " + m if m else ""})]'
    return f"// TODO(person): {t} has no attribute equivalent"


def _header(spec: PageSpec) -> str:
    return (
        f"@* DRAFT from {spec.path} (Web Forms, lma ui-port F2). A person ports and reviews it;"
        " every TODO names the legacy line. *@\n"
    )


def _convert_markup(text: str, spec: PageSpec, wf: dict[str, Any]) -> str:
    """Server controls -> tag helpers where the mapping is plain; everything else kept in
    a Razor comment with a TODO."""
    out = text
    held: list[str] = []  # commented-out blocks, kept away from the conversions below
    # data controls (whole blocks) first: kept verbatim in a comment
    for name in wf["data"] + wf["datasources"]:
        pos = 0
        rx = re.compile(rf"<asp:{name}\b", re.I)
        while True:
            m = rx.search(out, pos)
            if not m:
                break
            end = _block_end(out, "asp", name, m.start())
            block = out[m.start() : end].replace("*@", "* @")
            held.append(
                f"@* TODO(person): asp:{name} -> a Razor loop / table over the PageModel"
                f"\n{block}\n*@"
            )
            repl = f"\x00{len(held) - 1}\x00"
            out = out[: m.start()] + repl + out[end:]
            pos = m.start() + len(repl)

    def tag(m: re.Match[str]) -> str:
        prefix, name, raw = m.group(1), m.group(2), m.group(3)
        if prefix.lower() != "asp":
            return f"@* TODO(person): user control {prefix}:{name} -> partial / view component *@"
        a = _attrs(raw)
        cid = a.get("ID", "")
        css = f' class="{a["CssClass"]}"' if a.get("CssClass") else ""
        p = _prop(cid) if cid else ""
        if name == "Content":
            return ""
        if name == "ContentPlaceHolder":
            return (
                "@RenderBody()"
                if cid.lower() in ("maincontent", "body")
                else (f'@await RenderSectionAsync("{cid}", required: false)')
            )
        if name == "TextBox" and cid:
            if a.get("TextMode", "").lower() == "multiline":
                return f'<textarea asp-for="{p}"{css}></textarea>'
            t = {"password": "password", "email": "email", "number": "number"}.get(
                a.get("TextMode", "").lower(), "text"
            )
            return f'<input asp-for="{p}" type="{t}"{css} />'
        if name in ("DropDownList", "ListBox") and cid:
            return f'<select asp-for="{p}" asp-items="Model.{p}Items"{css}></select>'
        if name == "CheckBox" and cid:
            return f'<input asp-for="{p}" type="checkbox"{css} />'
        if name == "HiddenField" and cid:
            return f'<input asp-for="{p}" type="hidden" />'
        if name in ("Label", "Literal") and cid:
            return f"<span{css}>@Model.{p}</span>"
        if name in ("Button", "LinkButton", "ImageButton"):
            h = next((v for k, v in a.items() if k == "OnClick" or k == "OnCommand"), None)
            hp = f' asp-page-handler="{_prop(h)}"' if h else ""
            return f'<button type="submit"{hp}{css}>{html.escape(a.get("Text", cid))}</button>'
        if name == "HyperLink":
            return (
                f'<a href="{a.get("NavigateUrl", "#")}"{css}>{html.escape(a.get("Text", ""))}</a>'
            )
        if name in ("RequiredFieldValidator", "RangeValidator", "RegularExpressionValidator"):
            ctl = a.get("ControlToValidate", "")
            return f'<span asp-validation-for="{_prop(ctl)}"{css}></span>' if ctl else ""
        if name == "ValidationSummary":
            return f'<div asp-validation-summary="All"{css}></div>'
        return f"@* TODO(person): asp:{name}{' ' + cid if cid else ''} *@"

    out = re.sub(r"</asp:\w+\s*>", "", re.sub(_SERVER_TAG, tag, out))
    out = re.sub(r"\s+runat\s*=\s*[\"']server[\"']", "", out, flags=re.I)
    out = re.sub(r"<form\b([^>]*)>", r'<form method="post"\1>', out, count=1)
    out = _BINDING.sub(lambda m: f"@* TODO(person): <%{m.group(1)} {m.group(2)} %> *@", out)
    out = _CODE_BLOCK.sub(lambda m: "@* TODO(person): inline code block *@", out)
    return re.sub("\x00(\\d+)\x00", lambda m: held[int(m.group(1))], out)


def spec_markdown(specs: list[PageSpec]) -> str:
    out = ["# Web Forms spec (for a person; the agent never migrates Web Forms)", ""]
    for s in specs:
        out += [f"## `{s.path}` ({s.kind})", ""]
        if s.directive:
            wanted = ("Title", "MasterPageFile", "Inherits", "CodeBehind", "EnableViewState")
            keep = {k: v for k, v in s.directive.items() if k in wanted}
            out.append("- directive: " + ", ".join(f"{k}={v}" for k, v in keep.items()))
        cats: dict[str, list[Control]] = {}
        for c in s.controls:
            cats.setdefault(c.category, []).append(c)
        for cat, cs in sorted(cats.items()):
            out.append(f"- {cat}: " + ", ".join(
                f"`{c.tag}{'#' + c.id if c.id else ''}` (line {c.line}"
                + (", " + ", ".join(f"{k}={v}" for k, v in c.events.items()) if c.events else "")
                + ")" for c in cs[:40]))  # fmt: skip
        hs = [
            f"`{h.name}` ({h.file}:{h.line_start}-{h.line_end}"
            + (f"; {', '.join(h.wired_by)}" if h.wired_by else "")
            + ")"
            for h in s.handlers
        ]
        if hs:
            out.append("- handlers: " + ", ".join(hs))
        if s.bindings:
            out.append(f"- data binding / inline expressions: {len(s.bindings)} (lines "
                       + ", ".join(str(b["line"]) for b in s.bindings[:30]) + ")")  # fmt: skip
        if s.code_blocks:
            out.append(f"- inline code blocks: lines {', '.join(map(str, s.code_blocks[:30]))}")
        for k, v in sorted(s.markers.items()):
            out.append(f"- {k}: " + ", ".join(f"`{x}`" for x in v[:20]))
        for n in s.notes:
            out.append(f"- note: {n}")
        out.append("")
    return "\n".join(out)
