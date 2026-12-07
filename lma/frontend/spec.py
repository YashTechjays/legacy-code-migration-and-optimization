"""Screen spec per page (F1): deterministic facts from the graph and the source, the
cases the UI parity check runs (some hidden from the agent), and the data variants.

Facts, no model:
- route, legacy script, files it runs (static includes), tables read / written (the
  graph's READS / WRITES edges, via the Mode B endpoint spec), session use, request inputs;
- markup parsed from the source: forms + fields (+ required), links, script files,
  jQuery behaviours (`$("sel").click(...)`, `.on("change", ...)`, widgets such as
  `.button()`), inline handlers (`onchange=`, `onclick=`, `onsubmit=`);
- for Web Forms (.aspx) and Razor (.cshtml): server controls mapped to the fields and links
  they render (asp:TextBox -> input, RequiredFieldValidator -> required, ...).

The recording (a real browser on the legacy runtime) is the authority on what the page
shows; the source parse lists what the code says, so a reviewer can see both.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from lma.ir import IRGraph
from lma.modeb.spec import EndpointSpec, build_spec

PHP_KINDS = {".php", ".phtml", ".inc"}
WEBFORMS = {".aspx", ".ascx", ".master"}
RAZOR = {".cshtml", ".vbhtml"}

_TAG = re.compile(r"<(form|input|select|textarea|button|a|script)\b([^>]*)>", re.I | re.S)
_ATTR = re.compile(r"([\w:-]+)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)|([\w:-]+)", re.S)
_ASP = re.compile(r"<asp:(\w+)\b([^>]*?)/?>", re.I | re.S)
_INLINE_PHP = re.compile(r"<\?(?:php\b|=)[^\n]{0,200}?\?>")  # `<?php echo $a; ?>` in an attribute
_INLINE = re.compile(r"\bon(click|change|submit|keyup|keydown|blur|focus|load)\s*=", re.I)
_JQ = re.compile(
    r"(?:\$|jQuery)\(\s*(['\"])(?P<sel>[^'\"]+)\1\s*\)(?P<chain>\s*\.[^;\n]*)"
)  # the chain runs to the end of the statement: `.button({...}).addClass("x")`
_JQ_EVENTS = {
    "click", "dblclick", "change", "submit", "keyup", "keydown", "keypress", "focus", "blur",
    "hover", "mouseenter", "mouseleave", "toggle", "on", "bind", "live", "delegate",
}  # fmt: skip
_JQ_WIDGETS = {
    "button", "buttonset", "dialog", "tabs", "accordion", "datepicker", "autocomplete",
    "colorbox", "slidetoggle", "show", "hide", "fadein", "fadeout", "addclass",
    "removeclass", "toggleclass", "photosetgrid", "sortable", "draggable",
}  # fmt: skip
TEXT_TYPES = {"text", "search", "email", "password", "tel", "url", "number", "date", "textarea"}
FILL = {
    "email": "user@example.test",
    "password": "Secret-123",
    "number": "7",
    "tel": "5550100",
    "url": "http://example.test/",
    "date": "2026-01-15",
    "textarea": "lma test text",
}
VARIANT_SUFFIX = " Zq&ü"  # changes the text and exercises HTML escaping
MAX_FORMS = 3


def _attrs(s: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in _ATTR.finditer(s):
        if m.group(1):
            out[m.group(1).lower()] = m.group(2).strip("\"'")
        elif m.group(3):
            out[m.group(3).lower()] = ""
    return out


def _line(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def parse_markup(text: str, path: str) -> dict[str, Any]:
    """Forms, fields, links, scripts and behaviours written literally in a template.
    Markup built by helper functions at runtime is only in the recording."""
    forms: list[dict[str, Any]] = []
    loose: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []
    scripts: list[dict[str, Any]] = []
    text = _INLINE_PHP.sub("{php}", text)
    for m in _TAG.finditer(text):
        tag, a = m.group(1).lower(), _attrs(m.group(2))
        at = f"{path}:{_line(text, m.start())}"
        if tag == "form":
            forms.append(
                {"name": a.get("name") or a.get("id", ""), "action": a.get("action", ""),
                 "method": a.get("method", "get").lower(), "at": at, "fields": []}
            )  # fmt: skip
        elif tag in ("input", "select", "textarea", "button"):
            fld = {
                "tag": tag,
                "type": a.get("type", "text" if tag == "input" else tag).lower(),
                "name": a.get("name", ""),
                "required": "required" in a,
                "at": at,
            }
            (forms[-1]["fields"] if forms else loose).append(fld)
        elif tag == "a" and "href" in a:
            links.append({"href": a["href"], "at": at})
        elif tag == "script" and a.get("src"):
            scripts.append({"src": a["src"], "at": at})
    return {"forms": forms, "fields_outside_forms": loose, "links": links, "scripts": scripts}


def parse_aspx(text: str, path: str) -> dict[str, Any]:
    """Web Forms server controls -> the fields, buttons and links they render. Rendered
    names are mangled by the page at runtime (ctl00$...), so names here are the control IDs."""
    out = parse_markup(_ASP.sub("", text), path)
    server_forms = re.findall(r"<form\b[^>]*runat\s*=\s*[\"']?server", text, re.I)
    for f in out["forms"][: len(server_forms)]:
        f["method"] = "post"  # ASP.NET renders a server form as a post back to the page
    required = {
        _attrs(m.group(2)).get("controltovalidate", "")
        for m in _ASP.finditer(text)
        if m.group(1).lower() == "requiredfieldvalidator"
    }
    controls: list[dict[str, Any]] = []
    for m in _ASP.finditer(text):
        kind, a = m.group(1).lower(), _attrs(m.group(2))
        cid, at = a.get("id", ""), f"{path}:{_line(text, m.start())}"
        if kind == "textbox":
            mode = a.get("textmode", "").lower()
            typ = {"multiline": "textarea", "password": "password"}.get(mode, "text")
            controls.append({"control": kind, "tag": "textarea" if typ == "textarea" else
                             "input", "type": typ, "name": cid, "required": cid in required,
                             "at": at})  # fmt: skip
        elif kind in ("dropdownlist", "listbox"):
            controls.append({"control": kind, "tag": "select", "type": "select", "name": cid,
                             "required": cid in required, "at": at})  # fmt: skip
        elif kind in ("checkbox", "radiobutton"):
            controls.append({"control": kind, "tag": "input", "type": kind.replace("button", ""),
                             "name": cid, "required": False, "at": at})  # fmt: skip
        elif kind in ("button", "imagebutton", "linkbutton"):
            controls.append({"control": kind, "tag": "input", "type": "submit", "name": cid,
                             "text": a.get("text", ""), "at": at})  # fmt: skip
        elif kind == "hyperlink":
            out["links"].append({"href": a.get("navigateurl", ""), "text": a.get("text", ""),
                                 "at": at})  # fmt: skip
        elif kind in ("label", "literal", "gridview", "repeater", "listview", "datalist"):
            controls.append({"control": kind, "name": cid, "at": at, "renders": "data/text"})
    out["server_controls"] = controls
    out["master"] = (re.search(r'MasterPageFile\s*=\s*"~?/?([^"]+)"', text) or [None, None])[1]
    out["code_behind"] = (
        re.search(r'(?:CodeBehind|CodeFile)\s*=\s*"([^"]+)"', text) or [None, None]
    )[1]
    return out


def behaviours(text: str, path: str) -> list[dict[str, Any]]:
    """jQuery event handlers and widgets, and inline on* handlers, with their location."""
    out: list[dict[str, Any]] = []
    for m in _JQ.finditer(text):
        methods = [x.lower() for x in re.findall(r"\.\s*(\w+)\s*\(", m.group("chain"))]
        events = [x for x in methods if x in _JQ_EVENTS]
        widgets = [x for x in methods if x in _JQ_WIDGETS]
        if events or widgets:
            out.append(
                {"selector": m.group("sel"), "events": events, "widgets": widgets,
                 "at": f"{path}:{_line(text, m.start())}"}
            )  # fmt: skip
    for m in _INLINE.finditer(text):
        out.append(
            {"selector": "(inline)", "events": [m.group(1).lower()], "widgets": [],
             "at": f"{path}:{_line(text, m.start())}"}
        )  # fmt: skip
    return out[:60]


@dataclass
class UiCase:
    id: str
    variant: str = "base"  # data variant the database is in for this case
    path: str = "/"
    query: dict[str, str] = field(default_factory=dict)
    steps: list[dict[str, Any]] = field(default_factory=list)  # scripted interaction
    hidden: bool = False  # never shown to the agent; replayed afterwards
    why: str = ""


@dataclass
class DataVariant:
    name: str
    sql: list[str]
    why: str


@dataclass
class ScreenSpec:
    project: str
    repo: str
    route: str
    script: str
    pattern: str
    source_kind: str  # php | webforms | razor
    files: list[str] = field(default_factory=list)
    reads: list[str] = field(default_factory=list)
    writes: list[str] = field(default_factory=list)
    inputs: dict[str, list[str]] = field(default_factory=dict)
    session: bool = False
    externals: list[str] = field(default_factory=list)
    database: str = "app"
    markup: dict[str, Any] = field(default_factory=dict)
    behaviours: list[dict[str, Any]] = field(default_factory=list)
    form_targets: list[dict[str, Any]] = field(default_factory=list)  # + backend status
    data_values: list[dict[str, str]] = field(default_factory=list)  # DB values on screen
    variants: list[DataVariant] = field(default_factory=list)
    cases: list[UiCase] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)

    @property
    def slug(self) -> str:
        return re.sub(r"[^a-z0-9]+", "-", f"{self.repo}-{self.route}".lower()).strip("-")

    @property
    def needs_windows(self) -> bool:
        return self.source_kind in ("webforms", "razor")

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def source_kind(script: str) -> str:
    ext = Path(script).suffix.lower()
    if ext in WEBFORMS:
        return "webforms"
    if ext in RAZOR:
        return "razor"
    return "php" if ext in PHP_KINDS else "other"


def pages(g: IRGraph, repo: str) -> list[tuple[str, str, str]]:
    """(route, page file, rewrite pattern) per page of the repo: PHP HTTP endpoints, Web
    Forms pages (the .aspx next to the code-behind) and MVC actions with a Razor view."""
    from lma.modeb.spec import endpoints

    out = [e for e in endpoints(g, repo) if source_kind(e[1]) == "php"]
    for nid, n in g.nodes.items():
        if not nid.startswith("Endpoint:") or n.repo != repo:
            continue
        kind = n.props.get("route_kind")
        route = n.name.split(" ", 1)[1]
        path = n.path or ""
        if kind == "page" and path.endswith(".aspx.cs"):
            out.append((route, path[: -len(".cs")], "^" + re.escape(route.lstrip("/")) + "$"))
    return sorted(set(out))


def build_screen_spec(
    project: str, repo: str, root: Path, g: IRGraph, route: str, script: str, pattern: str
) -> ScreenSpec:
    kind = source_kind(script)
    s = ScreenSpec(project, repo, route, script, pattern, kind)
    if kind == "php":
        e: EndpointSpec = build_spec(project, repo, root, g, route, script, pattern)
        s.files, s.reads, s.writes = e.files, e.reads, e.writes
        s.inputs, s.session, s.externals, s.database = e.inputs, e.session, e.externals, e.database
        texts = {f: (root / f).read_text(encoding="utf-8", errors="replace") for f in s.files}
        merged: dict[str, Any] = {"forms": [], "fields_outside_forms": [], "links": [],
                                  "scripts": []}  # fmt: skip
        for f, t in texts.items():
            for k, v in parse_markup(t, f).items():
                merged[k] += v
            s.behaviours += behaviours(t, f)
        s.markup = merged
        if s.session:
            s.notes.append(
                "the page starts a session: recorded as a first-time visitor (empty session); "
                "signed-in views need session priming"
            )
    else:
        text = (root / script).read_text(encoding="utf-8-sig", errors="replace")
        s.markup = parse_aspx(text, script) if kind == "webforms" else parse_markup(text, script)
        s.behaviours = behaviours(text, script)
        s.files = [script]
        for extra in (s.markup.get("code_behind"), s.markup.get("master")):
            if extra:
                p = (Path(script).parent / extra).as_posix()
                if (root / p).is_file():
                    s.files.append(p)
        fn_ids = {nid for nid, n in g.nodes.items() if n.repo == repo and n.path in
                  {f"{script}.cs", *s.files}}  # fmt: skip
        for ed in g.edges.values():
            if ed.src in fn_ids and ed.kind.value in ("READS", "WRITES"):
                (s.reads if ed.kind.value == "READS" else s.writes).append(ed.dst.split(":")[-1])
        s.reads, s.writes = sorted(set(s.reads)), sorted(set(s.writes))
        s.unsupported.append(
            f"{'Web Forms' if kind == 'webforms' else 'Razor'} page: the legacy page runs only "
            "on IIS / .NET Framework (needs the Windows host, not provisioned): no recording, "
            "UI parity not run"
        )
    return s


def backend_status(workspace: Path, project: str, routes: list[str]) -> dict[str, str]:
    """Mode B status of the routes a page's forms post to (from the Mode B evidence)."""
    out: dict[str, str] = {}
    ev = workspace / project / "modeb" / "evidence"
    for p in sorted(ev.glob("*.json")) if ev.is_dir() else []:
        try:
            d = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        name = (d.get("unit") or {}).get("name")
        if name in routes:
            out[name] = str(d.get("status"))
    return out


# ------------------------------------------------------------------ cases
def _form_sel(f: dict[str, Any], i: int) -> str:
    return f'form[name="{f["name"]}"]' if f.get("name") else f"form >> nth={i}"


def _fill(fld: dict[str, Any]) -> dict[str, Any] | None:
    typ = str(fld.get("type") or "text").lower()
    name = str(fld.get("name") or "")
    if not name:
        return None
    sel = f'[name="{name}"]'
    if fld.get("tag") == "select":
        opts = fld.get("options") or []
        return {"kind": "select", "selector": sel, "index": 1 if len(opts) > 1 else 0}
    if typ in ("checkbox", "radio"):
        return {"kind": "check", "selector": sel}
    if typ in TEXT_TYPES or fld.get("tag") == "textarea":
        return {"kind": "fill", "selector": sel, "value": FILL.get(typ, f"lma {name}")}
    return None


def interaction_cases(route: str, forms: list[dict[str, Any]]) -> list[UiCase]:
    """From the legacy page's real forms (recorded): fill + submit, submit empty, and
    selects that submit on change. What is compared is what the browser sends."""
    out: list[UiCase] = []
    for i, f in enumerate(forms[:MAX_FORMS]):
        fsel = _form_sel(f, i)
        label = f.get("name") or f"form{i}"
        skip = ("hidden", "image", "submit", "button", "reset")
        flds = [x for x in f.get("fields", []) if x.get("type") not in skip]
        auto = [x for x in flds if x.get("tag") == "select" and x.get("onchange")]
        for x in auto:
            st = _fill(x)
            if st:
                why = "a select that submits its form on change"
                steps = [{**st, "form": fsel}]
                out.append(UiCase(f"{label}-{x['name']}-change", path=route, steps=steps, why=why))
        typed = [x for x in flds if x not in auto]
        fills = [st | {"form": fsel} for st in (_fill(x) for x in typed) if st]
        if not typed and not f.get("fields"):
            continue
        if fills or not auto:
            submit = {"kind": "submit", "form": fsel}
            why = "fill every field and submit"
            out.append(UiCase(f"{label}-fill-submit", path=route, steps=[*fills, submit], why=why))
            if fills:
                why = "submit without filling (client-side validation)"
                out.append(UiCase(f"{label}-empty-submit", path=route, steps=[submit], why=why))
    return out


def query_cases(route: str, inputs: dict[str, list[str]]) -> list[UiCase]:
    names = inputs.get("GET", []) + inputs.get("REQUEST", [])
    if not names:
        return []
    name = names[0]
    vals = (
        [("2025", "a year"), ("1999", "a year with no data"), ("abc", "not a number")]
        if "year" in name.lower()
        else [("1", "first row"), ("2", "second row"), ("999", "no such row"), ("abc", "text")]
    )
    return [UiCase(f"q-{name}-{v}", path=route, query={name: v}, why=w) for v, w in vals]


def make_cases(spec: ScreenSpec, forms: list[dict[str, Any]]) -> list[UiCase]:
    """Visible / hidden split: the base view and the first case of each kind are visible;
    every second interaction and query case and every data variant is hidden."""
    cases = [UiCase("base", path=spec.route, why="the page as a first-time visitor sees it")]
    for group in (query_cases(spec.route, spec.inputs), interaction_cases(spec.route, forms)):
        for i, c in enumerate(group):
            c.hidden = i % 2 == 1
            cases.append(c)
    for v in spec.variants:
        cases.append(UiCase(v.name, variant=v.name, path=spec.route, hidden=True, why=v.why))
    return cases


# ------------------------------------------------------------------ data variants
_NOT_DATA = re.compile(r"^(?:true|false|null|none|yes|no|-?\d+(?:\.\d+)?)$", re.I)


def visible_values(
    values: dict[tuple[str, str], list[str]], text_lines: list[str], limit: int = 12
) -> list[dict[str, str]]:
    """(table, column, value) for text values from the database that the page shows."""
    text = "\n".join(text_lines)
    hits: list[dict[str, str]] = []
    for (t, c), vals in sorted(values.items()):
        for v in vals:
            v = v.strip()
            if len(v) >= 4 and not _NOT_DATA.match(v) and v in text:
                hits.append({"table": t, "column": c, "value": v})
    hits.sort(key=lambda h: (-len(h["value"]), h["table"], h["column"]))
    seen: set[str] = set()
    out = []
    for h in hits:
        if h["value"] not in seen:
            seen.add(h["value"])
            out.append(h)
    return out[:limit]


def _q(v: str) -> str:
    return "'" + v.replace("\\", "\\\\").replace("'", "''") + "'"


def data_variants(hits: list[dict[str, str]], numeric: list[tuple[str, str]]) -> list[DataVariant]:
    """Hidden data variants: database text shown on the page changes (rename), a shown row
    goes away (drop), or numbers the page reads change (bump). The legacy page, recorded on
    the same variant, decides what the right screen is."""
    out: list[DataVariant] = []
    by_col: dict[tuple[str, str], list[str]] = {}
    for h in hits:
        by_col.setdefault((h["table"], h["column"]), []).append(h["value"])
    if by_col:
        sql = [
            f"UPDATE `{t}` SET `{c}` = CONCAT(`{c}`, {_q(VARIANT_SUFFIX)}) "  # noqa: S608
            f"WHERE `{c}` IN ({', '.join(_q(v) for v in vals[:10])})"
            for (t, c), vals in list(by_col.items())[:3]
        ]
        out.append(DataVariant("data-rename", sql, "database text shown on the page changes"))
        multi = [(k, v) for k, v in by_col.items() if len(v) >= 2] or list(by_col.items())
        (t, c), vals = multi[0]
        out.append(
            DataVariant(
                "data-drop",
                [f"DELETE FROM `{t}` WHERE `{c}` = {_q(vals[-1])} LIMIT 1"],  # noqa: S608
                f"one {t} row shown on the page is gone",
            )
        )
    if numeric:
        sql = [f"UPDATE `{t}` SET `{c}` = `{c}` + 7" for t, c in numeric[:2]]  # noqa: S608
        out.append(DataVariant("data-bump", sql, "numbers the page reads change"))
    return out
