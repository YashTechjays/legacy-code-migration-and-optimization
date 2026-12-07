"""Web Forms (.aspx / .ascx / .master) -> a Blazor component DRAFT for a person.

Same rule as the Razor-views target: Web Forms are never migrated automatically
(CLAUDE.md "Do not"). The spec is the F2 one (lma/paths/f2_razor/webforms.py). The draft
is a static-SSR component: the markup with server controls mapped to Blazor input
components inside an EditForm, a form model with the validators as attributes, one submit
handler per button event and a TODO with the legacy line for everything else. It is
written next to the app, never built, and the unit is always gated. Deterministic, no model.
"""

from __future__ import annotations

import posixpath
import re
from pathlib import Path

from lma.paths.f2_razor.convert import rules as razor_rules
from lma.paths.f2_razor.webforms import (
    _DIRECTIVE,
    PageSpec,
    _class_name,
    _convert_markup,
    _inline_values,
    _namespace,
    _prop,
    _validation_attr,
)

DRAFT_DIR = "Components/Drafts"
_INPUT = re.compile(r'<input asp-for="(\w+)" type="(\w+)"([^>]*)/>')
_TEXTAREA = re.compile(r'<textarea asp-for="(\w+)"([^>]*)></textarea>')
_SELECT = re.compile(r'<select asp-for="(\w+)" asp-items="Model\.(\w+)"([^>]*)></select>')
_VALMSG = re.compile(r'<span asp-validation-for="(\w+)"([^>]*)></span>')
_VALSUM = re.compile(r'<div asp-validation-summary="All"([^>]*)></div>')
_HANDLER_BTN = re.compile(r'<button type="submit" asp-page-handler="(\w+)"')
_FORM_OPEN = re.compile(r'<form method="post"[^>]*>')
_FORM_CLOSE = re.compile(r"</form\s*>", re.I)


def to_blazor_markup(razor: str, form_name: str) -> str:
    """The Razor-Pages draft markup (lma/paths/f2_razor/webforms.py) -> component markup."""
    out = _TEXTAREA.sub(r'<InputTextArea @bind-Value="Form.\1"\2 />', razor)

    def inp(m: re.Match[str]) -> str:
        prop, typ, rest = m.group(1), m.group(2), m.group(3)
        if typ == "checkbox":
            return f'<InputCheckbox @bind-Value="Form.{prop}"{rest}/>'
        if typ == "hidden":
            return f'<input type="hidden" name="Form.{prop}" value="@Form.{prop}" />'
        return f'<InputText @bind-Value="Form.{prop}" type="{typ}"{rest}/>'

    out = _INPUT.sub(inp, out)
    out = _SELECT.sub(
        r'<InputSelect @bind-Value="Form.\1"\3>@foreach (var i in \2) '
        r'{ <option value="@i.Value">@i.Text</option> }</InputSelect>',
        out,
    )
    out = _VALMSG.sub(r'<ValidationMessage For="() => Form.\1"\2 />', out)
    out = _VALSUM.sub(r"<ValidationSummary\1 />", out)
    out = _HANDLER_BTN.sub(r'<button type="submit" name="Form.Handler" value="\1"', out)
    out = out.replace("@Model.", "@")
    out = out.replace("@RenderBody()", "@Body")
    out = re.sub(
        r'@await RenderSectionAsync\("(\w+)", required: false\)',
        r'<SectionOutlet SectionName="\1" />',
        out,
    )
    if _FORM_OPEN.search(out):
        out = _FORM_OPEN.sub(
            f'<EditForm Model="Form" FormName="{form_name}" OnValidSubmit="SubmitAsync" '
            'method="post">\n<DataAnnotationsValidator />',
            out,
            count=1,
        )
        out = _FORM_CLOSE.sub("</EditForm>", out, count=1)
    return out


def _header(spec: PageSpec) -> str:
    return (
        f"@* DRAFT from {spec.path} (Web Forms, lma ui-port F2 Blazor). A person ports and "
        "reviews it; it is not built. Every TODO names the legacy line. *@\n"
    )


def draft_component(repo: Path, spec: PageSpec, project_dir: str, root_ns: str) -> dict[str, str]:
    """{draft path (repo-relative): content}: a page component for an .aspx, a component
    for an .ascx, a layout for a .master. Drafts sit under Components/Drafts, unbuilt."""
    wf = razor_rules()["webforms"]
    text = _inline_values((repo / spec.path).read_text(encoding="utf-8-sig", errors="replace"))
    rel = posixpath.relpath(spec.path, project_dir) if project_dir else spec.path
    stem, _ = posixpath.splitext(rel)
    cls = _class_name(spec)
    out_dir = posixpath.join(project_dir, DRAFT_DIR) if project_dir else DRAFT_DIR
    body = _convert_markup(_DIRECTIVE.sub("", text), spec, wf)
    body = to_blazor_markup(body, form_name=cls).strip()
    if "<EditForm" not in body and "@bind-Value" in body:
        body = (
            "@* TODO(person): the inputs post through the master page's <form runat=server>; "
            f'wrap them in <EditForm Model="Form" FormName="{cls}" OnValidSubmit="SubmitAsync" '
            'method="post"> with <DataAnnotationsValidator />. *@\n' + body
        )
    name = _prop(posixpath.basename(stem))
    if spec.kind == "master":
        return {
            posixpath.join(out_dir, f"{name}Layout.razor"): _header(spec)
            + "@inherits LayoutComponentBase\n\n"
            + body
            + "\n"
        }
    path = posixpath.join(out_dir, f"{name}{'Control' if spec.kind == 'control' else 'Page'}.razor")
    head = _header(spec)
    if spec.kind == "page":
        url = "/" + stem.replace("\\", "/")
        head += f'@page "{url}"\n@page "{url}.aspx"\n'
    code = _code_block(spec, cls, _namespace(spec, root_ns), wf)
    return {path: head + "\n" + body + "\n\n" + code}


def _code_block(spec: PageSpec, cls: str, legacy_ns: str, wf: dict[str, object]) -> str:
    inputs = [c for c in spec.controls if c.category == "input" and c.id]
    labels = [c for c in spec.controls if c.tag in ("asp:Label", "asp:Literal") and c.id]
    buttons = [c for c in spec.controls if c.category == "button"]
    validators = [c for c in spec.controls if c.category == "validator"]
    by_handler = {h.name: h for h in spec.handlers}
    types: dict[str, dict[str, str]] = wf["inputs"]  # type: ignore[assignment]
    lines = [
        "@code {",
        f"    // legacy class: {legacy_ns}.{cls}"
        + (f" (code-behind {spec.code_behind})" if spec.code_behind else ""),
        f'    [SupplyParameterFromForm(FormName = "{cls}")]',
        "    public FormModel Form { get; set; } = new();",
        "",
    ]
    for c in labels:
        lines.append(
            f'    public string {_prop(c.id or "")} {{ get; set; }} = "";'
            f"  // {c.tag}, {spec.path}:{c.line}"
        )
    for c in inputs:
        if c.tag in ("asp:DropDownList", "asp:ListBox", "asp:RadioButtonList", "asp:CheckBoxList"):
            src = c.attrs.get("SelectMethod") or c.attrs.get("DataSourceID") or "code-behind"
            lines.append(
                f"    public List<(string Value, string Text)> {_prop(c.id or '')}Items {{ get; "
                f"set; }} = new();  // TODO(person): items from {src}"
            )
    lines += ["", "    protected override void OnInitialized()", "    {"]
    for h in [h for h in spec.handlers if h.name.startswith("Page_")]:
        lines.append(
            f"        // TODO(person): port {h.name} ({h.file}:{h.line_start}-"
            f"{h.line_end}); IsPostBack branches belong in SubmitAsync"
        )
    lines += [
        "    }",
        "",
        "    private Task SubmitAsync()",
        "    {",
        "        switch (Form.Handler)",
        "        {",
    ]
    seen: set[str] = set()
    for b in buttons:
        hn = next(iter(b.events.values()), None)
        hname = _prop(hn or b.id or "Submit")
        if hname in seen:
            continue
        seen.add(hname)
        legacy = by_handler.get(hn or "")
        src = (
            f"legacy handler {hn} ({legacy.file}:{legacy.line_start}-{legacy.line_end})"
            if legacy
            else f"legacy handler {hn or '(none wired: a plain postback)'}"
        )
        lines += [
            f'            case "{hname}":  // {b.tag} {b.id or ""} {spec.path}:{b.line}',
            f"                // TODO(person): port {src}",
            "                break;",
        ]
    lines += [
        "        }",
        "        return Task.CompletedTask;",
        "    }",
        "",
        "    public class FormModel",
        "    {",
        "        public string? Handler { get; set; }",
    ]
    for c in inputs:
        kind = types[c.tag.split(":")[1]]["type"]
        for v in validators:
            if v.attrs.get("ControlToValidate") == c.id:
                lines.append(f"        {_validation_attr(v)}  // {spec.path}:{v.line}")
        init = c.attrs.get("Text") if kind == "string" else None
        default = f' = "{init}";' if init else (' = "";' if kind == "string" else "")
        lines.append(
            f"        public {kind} {_prop(c.id or '')} {{ get; set; }}{default}"
            f"  // {c.tag} {c.id}, {spec.path}:{c.line}"
        )
    lines += ["    }", "}", ""]
    return "\n".join(lines)
