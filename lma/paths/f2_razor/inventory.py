"""What a page must offer the user: form fields, forms, the anti-forgery token, validation
messages, link texts, submit buttons. Read from a Razor view (MVC 5 HtmlHelper syntax and
ASP.NET Core tag-helper syntax alike) and from rendered HTML, so the two can be compared.

Used twice: a static guard (legacy view vs converted view, source level) and the render
check (legacy view vs the HTML the migrated app serves). Only literal names and texts are
compared; anything computed at run time is counted as `dynamic` and not compared.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any

from lma.paths.f2_razor.csharp import lambda_path, string_lit
from lma.paths.f2_razor.razor import blank_comments, line_of

KINDS = ("form", "antiforgery", "field", "valmsg", "submit", "link")
_FIELD_FOR = re.compile(
    r"\bHtml\.(?:TextBox|Hidden|Password|TextArea|CheckBox|DropDownList|ListBox|RadioButton"
    r"|Editor|EnumDropDownList)For\s*\(\s*([^,)]+?=>[^,)]+)"
)
_FIELD_NAME = re.compile(
    r"\bHtml\.(?:TextBox|Hidden|Password|TextArea|CheckBox|DropDownList|ListBox|RadioButton"
    r"|Editor)\s*\(\s*(\"[^\"]*\")"
)
_VALMSG_FOR = re.compile(r"\bHtml\.ValidationMessageFor\s*\(\s*([^,)]+?=>[^,)]+)")
_VALMSG = re.compile(r"\bHtml\.ValidationMessage\s*\(\s*(\"[^\"]*\")")
_ACTION_LINK = re.compile(r"\bHtml\.(?:ActionLink|RouteLink)\s*\(\s*(\"(?:[^\"\\]|\\.)*\")")
_FORM_HELPER = re.compile(r"\bHtml\.Begin(?:Route)?Form\s*\(")
_ANTIFORGERY = re.compile(r"\bHtml\.AntiForgeryToken\s*\(\s*\)|<AntiforgeryToken\s*/>")
_EDIT_FORM = re.compile(r"<EditForm\b")  # Blazor: a form that always carries the token
_TAG = re.compile(
    r"<(input|select|textarea|button|form|span|a)\b((?:[^>\"']|\"[^\"]*\"|'[^']*')*)>", re.I
)
_ATTR = re.compile(r"([\w:@.-]+)\s*=\s*(\"[^\"]*\"|'[^']*')")
_A_TEXT = re.compile(r"<a\b(?:[^>\"']|\"[^\"]*\"|'[^']*')*>([^<]*)</a>", re.I)
_BUTTON_TEXT = re.compile(r"<button\b(?:[^>\"']|\"[^\"]*\"|'[^']*')*>([^<]*)</button>", re.I)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _model_name(expr: str) -> str | None:
    e = expr.strip().lstrip("@")
    for p in ("Model.",):
        if e.startswith(p):
            e = e[len(p) :]
    return e if re.fullmatch(r"[A-Za-z_][\w.]*(?:\[\d+\])?", e) else None


@dataclass
class Inventory:
    items: dict[str, dict[str, int]] = field(default_factory=dict)  # kind -> key -> line
    forms: int = 0
    dynamic: int = 0  # names / texts computed at run time (not compared)

    def add(self, kind: str, key: str, line: int) -> None:
        self.items.setdefault(kind, {}).setdefault(key, line)

    def keys(self, kind: str) -> set[str]:
        return set(self.items.get(kind, {}))

    def merge(self, other: Inventory) -> Inventory:
        out = Inventory({k: dict(v) for k, v in self.items.items()}, self.forms, self.dynamic)
        for k, v in other.items.items():
            for key, line in v.items():
                out.add(k, key, line)
        out.forms += other.forms
        out.dynamic += other.dynamic
        return out

    def as_dict(self) -> dict[str, Any]:
        return {
            "forms": self.forms,
            "dynamic": self.dynamic,
            **{k: sorted(v) for k, v in self.items.items()},
        }


def view_inventory(text: str) -> Inventory:
    """Inventory of one .cshtml (comments ignored). Lines are 1-based in `text`."""
    src = blank_comments(text)
    inv = Inventory()

    def ln(pos: int) -> int:
        return line_of(text, pos)

    for m in _FIELD_FOR.finditer(src):
        p = lambda_path(m.group(1))
        if p is None:
            inv.dynamic += 1
        else:
            inv.add("field", p, ln(m.start()))
    for m in _FIELD_NAME.finditer(src):
        v = string_lit(m.group(1))
        if v:
            inv.add("field", v, ln(m.start()))
    for m in _VALMSG_FOR.finditer(src):
        p = lambda_path(m.group(1))
        if p is None:
            inv.dynamic += 1
        else:
            inv.add("valmsg", p, ln(m.start()))
    for m in _VALMSG.finditer(src):
        v = string_lit(m.group(1))
        if v:
            inv.add("valmsg", v, ln(m.start()))
    for m in _ACTION_LINK.finditer(src):
        v = string_lit(m.group(1))
        if v:
            inv.add("link", _norm(v), ln(m.start()))
    for m in _FORM_HELPER.finditer(src):
        inv.forms += 1
        inv.add("form", f"form#{inv.forms}", ln(m.start()))
    for m in _ANTIFORGERY.finditer(src):
        inv.add("antiforgery", "__RequestVerificationToken", ln(m.start()))
    for m in _EDIT_FORM.finditer(src):
        inv.forms += 1
        inv.add("form", f"form#{inv.forms}", ln(m.start()))
        inv.add("antiforgery", "__RequestVerificationToken", ln(m.start()))
    for m in _TAG.finditer(src):
        tag = m.group(1).lower()
        attrs = {k.lower(): v[1:-1] for k, v in _ATTR.findall(m.group(2))}
        line = ln(m.start())
        if tag == "form":
            inv.forms += 1
            inv.add("form", f"form#{inv.forms}", line)
            continue
        if tag == "span" and "asp-validation-for" in attrs:
            n = _model_name(attrs["asp-validation-for"])
            if n:
                inv.add("valmsg", n, line)
            continue
        if tag in ("input", "button") and attrs.get("type", "").lower() in ("submit", "image"):
            v = attrs.get("value")
            if v is not None and "@" not in v:
                inv.add("submit", _norm(v), line)
            elif v is not None:
                inv.dynamic += 1
            continue
        if tag in ("input", "select", "textarea"):
            if "asp-for" in attrs:
                n = _model_name(attrs["asp-for"])
                if n:
                    inv.add("field", n, line)
                else:
                    inv.dynamic += 1
            elif "name" in attrs:
                if "@" in attrs["name"]:
                    inv.dynamic += 1
                else:
                    inv.add("field", attrs["name"], line)
    for m in _A_TEXT.finditer(src):
        t = m.group(1)
        if "@" in t:
            inv.dynamic += 1
        elif _norm(t):
            inv.add("link", _norm(t), ln(m.start()))
    for m in _BUTTON_TEXT.finditer(src):
        t = m.group(1)
        if t.strip() and "@" not in t:
            inv.add("submit", _norm(t), ln(m.start()))
    return inv


class _HtmlInv(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.inv = Inventory()
        self.scripts: list[str] = []
        self.styles: list[str] = []
        self.hrefs: list[str] = []
        self._a: list[str] | None = None
        self._button: list[str] | None = None

    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        a = {k.lower(): (v or "") for k, v in attrs_list}
        line = self.getpos()[0]
        if tag == "form":
            self.inv.forms += 1
            self.inv.add("form", f"form#{self.inv.forms}", line)
        elif tag in ("input", "select", "textarea"):
            typ = a.get("type", "").lower()
            name = a.get("name", "")
            if name == "__RequestVerificationToken":
                self.inv.add("antiforgery", name, line)
            elif tag == "input" and typ in ("submit", "image"):
                self.inv.add("submit", _norm(a.get("value", "")), line)
            elif name:
                self.inv.add("field", name, line)
            if a.get("data-valmsg-for"):
                self.inv.add("valmsg", a["data-valmsg-for"], line)
        elif tag == "a":
            self._a = []
            if a.get("href"):
                self.hrefs.append(a["href"])
        elif tag == "button":
            self._button = []
        elif tag == "script" and a.get("src"):
            self.scripts.append(a["src"])
        elif tag == "link" and "stylesheet" in a.get("rel", "").lower() and a.get("href"):
            self.styles.append(a["href"])
        if tag != "input" and a.get("data-valmsg-for"):
            self.inv.add("valmsg", a["data-valmsg-for"], line)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag == "a":
            self.handle_endtag("a")

    def handle_data(self, data: str) -> None:
        if self._a is not None:
            self._a.append(data)
        if self._button is not None:
            self._button.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._a is not None:
            t = _norm("".join(self._a))
            if t:
                self.inv.add("link", t, self.getpos()[0])
            self._a = None
        elif tag == "button" and self._button is not None:
            t = _norm("".join(self._button))
            if t:
                self.inv.add("submit", t, self.getpos()[0])
            self._button = None


@dataclass
class HtmlPage:
    inv: Inventory
    scripts: list[str]
    styles: list[str]
    hrefs: list[str]


def html_inventory(body: str) -> HtmlPage:
    p = _HtmlInv()
    try:
        p.feed(body)
        p.close()
    except Exception:  # noqa: S110 - malformed HTML: keep what was read
        pass
    return HtmlPage(p.inv, p.scripts, p.styles, p.hrefs)


def missing(expected: Inventory, actual: Inventory) -> list[dict[str, Any]]:
    """Items the expected inventory has and the actual one lacks. A field counts as present
    when a rendered name equals it or starts with it (EditorFor on a complex type)."""
    out: list[dict[str, Any]] = []
    for kind in KINDS:
        have = actual.keys(kind)
        for key, line in sorted(expected.items.get(kind, {}).items(), key=lambda kv: kv[1]):
            if kind == "form":
                continue
            ok = key in have or (
                kind in ("field", "valmsg") and any(h.startswith(key + ".") for h in have)
            )
            if kind == "link" and not ok:
                ok = any(key.lower() == h.lower() for h in have)
            if not ok:
                out.append({"kind": kind, "key": key, "line": line})
    if actual.forms < expected.forms:
        out.append({"kind": "form", "key": f"{expected.forms} form(s)", "line": 0,
                    "detail": f"found {actual.forms}"})  # fmt: skip
    return out
