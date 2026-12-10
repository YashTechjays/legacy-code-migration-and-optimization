"""HTML structure comparison: the Blazor page vs the ASP.NET Core MVC (Razor views) page for
the same URL, with the same stand-in data. Both sides are the NEW side (.NET 10); this is
not UI parity with the legacy app (rung 6), which needs the Windows host.

Each page is parsed into a tree and flattened to one line per element and text run:
`html>body>form>div>input  <input class="form-control" id="Email" name="Email" ...>`. The
two line lists are aligned (difflib) and every difference is reported. Normalised first,
and listed as allowed in the evidence:
- attribute order, whitespace between tags, `<x/>` vs `<x>`, HTML comments;
- class names compared as a set;
- the anti-forgery token: its value and its position inside the form (Razor writes it at
  the end, Blazor at the start); the form must still carry one;
- Blazor's `_handler` hidden field (the SSR form name);
- a form `action` that is missing on one side and equal to the page URL on the other;
- timestamps (dates / times in text) replaced by a placeholder.
Everything else (a field, a link, a text, a class, a route) must be identical.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlsplit

VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
TOKEN = "__RequestVerificationToken"  # noqa: S105 - a form field name, not a secret
HANDLER = "_handler"
ALLOWED = [
    "attribute order, whitespace between tags, self-closing syntax, HTML comments",
    "class names compared as a set",
    "anti-forgery token value and its position in the form (the form must carry one)",
    "Blazor's `_handler` hidden field (SSR form name)",
    "form `action` missing on one side and equal to the page URL on the other",
    "dates and times in text",
]
_TIME = re.compile(  # dates with a 4-digit year and clock times; not version numbers
    r"\b(?:\d{1,2}[/.]\d{1,2}[/.]\d{4}|\d{4}-\d{2}-\d{2})(?:[ T]\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?"
    r"(?:\s?[AP]M)?)?(?:Z|[+-]\d{2}:?\d{2})?|\b\d{1,2}:\d{2}:\d{2}(?:\s?[AP]M)?\b"
)


@dataclass
class _El:
    tag: str
    attrs: dict[str, str]
    children: list[_El | str] = field(default_factory=list)


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _El("#root", {})
        self.stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        el = _El(tag, {k.lower(): (v or "") for k, v in attrs})
        self.stack[-1].children.append(el)
        if tag not in VOID:
            self.stack.append(el)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.stack[-1].children.append(_El(tag, {k.lower(): (v or "") for k, v in attrs}))

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data: str) -> None:
        self.stack[-1].children.append(data)


def parse(body: str) -> _El:
    t = _Tree()
    try:
        t.feed(body)
        t.close()
    except Exception:  # noqa: S110 - malformed HTML: keep what was read
        pass
    return t.root


def _ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _norm_text(s: str) -> str:
    return _TIME.sub("<time>", re.sub(r"\s+", " ", s).strip())


def _norm_url(u: str) -> str:
    p = urlsplit(u)
    return p.path + (f"?{p.query}" if p.query else "")


def lines(body: str, page_url: str, text_norm: Callable[[str], str] | None = None) -> list[str]:
    """The page as one line per element / text run, normalised. `text_norm` replaces the
    default text normalisation (whitespace + every date and time masked)."""
    norm = text_norm or _norm_text
    out: list[str] = []

    def walk(el: _El, path: str) -> None:
        for c in el.children:
            if isinstance(c, str):
                t = norm(c)
                if t:
                    out.append(f"{path}  {t!r}")
                continue
            a = dict(c.attrs)
            if c.tag == "input" and a.get("name") in (TOKEN, HANDLER):
                continue  # counted on the form below
            if c.tag == "form":
                a["action"] = _norm_url(a.get("action") or page_url)
                a["method"] = (a.get("method") or "get").lower()
                if _has_token(c):
                    a["antiforgery"] = "yes"
            if "class" in a:
                a["class"] = " ".join(sorted(a["class"].split()))
            attrs = " ".join(f'{k}="{_ws(v)}"' for k, v in sorted(a.items()))
            p = f"{path}>{c.tag}" if path else c.tag
            out.append(f"{p}  <{c.tag}{' ' + attrs if attrs else ''}>")
            walk(c, p)

    walk(parse(body), "")
    return out


def _has_token(el: _El) -> bool:
    for c in el.children:
        if isinstance(c, _El):
            if c.tag == "input" and c.attrs.get("name") == TOKEN:
                return True
            if _has_token(c):
                return True
    return False


@dataclass
class PageDiff:
    url: str
    ref_status: int
    new_status: int
    ok: bool
    diffs: list[str] = field(default_factory=list)
    ref_lines: int = 0
    new_lines: int = 0


@dataclass
class StructureResult:
    ran: bool
    reason: str = ""
    reference: str = ""
    pages: list[PageDiff] = field(default_factory=list)
    allowed: list[str] = field(default_factory=lambda: list(ALLOWED))

    @property
    def ok(self) -> bool:
        return self.ran and bool(self.pages) and all(p.ok for p in self.pages)

    def failures(self) -> list[str]:
        if not self.ran:
            return [f"structure check did not run: {self.reason}"]
        out = []
        for p in self.pages:
            if p.ok:
                continue
            if p.ref_status and p.ref_status != p.new_status:
                out.append(f"{p.url}: HTTP {p.new_status} (Razor views: {p.ref_status})")
            for d in p.diffs[:6]:
                out.append(f"{p.url}: {d}")
        return out

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["ok"] = self.ok
        d["failures"] = self.failures()
        return d


def compare_page(url: str, ref: tuple[int, str], new: tuple[int, str], limit: int = 40) -> PageDiff:
    a, b = lines(ref[1], url), lines(new[1], url)
    pd = PageDiff(url, ref[0], new[0], True, ref_lines=len(a), new_lines=len(b))
    if ref[0] != new[0]:
        pd.ok = False
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        pd.ok = False
        if op in ("replace",) and i2 - i1 == j2 - j1:
            for x, y in zip(a[i1:i2], b[j1:j2], strict=True):
                pd.diffs.append(f"changed: {x}  ->  {y.split('  ', 1)[1]}")
        else:
            pd.diffs += [f"missing: {x}" for x in a[i1:i2]]
            pd.diffs += [f"extra: {y}" for y in b[j1:j2]]
        if len(pd.diffs) >= limit:
            pd.diffs = [*pd.diffs[:limit], "..."]
            break
    return pd


def compare(
    pages: dict[str, tuple[int, str]], reference: dict[str, tuple[int, str]], ref_name: str
) -> StructureResult:
    """Every URL requested on the new side against the same URL on the reference."""
    res = StructureResult(True, reference=ref_name)
    for url, new in pages.items():
        ref = reference.get(url)
        if ref is None:
            res.pages.append(PageDiff(url, 0, new[0], False, ["not requested on the reference"]))
            continue
        res.pages.append(compare_page(url, ref, new))
    if not res.pages:
        res.ran, res.reason = False, "no pages to compare"
    return res
