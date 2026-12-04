"""Apache .htaccess adapter: RewriteRule lines become pretty-URL routes (Section 25 #2).

Only simple, literal patterns become static routes (e.g. ``^api/invoice/?$``). Patterns
with captures or alternation are kept with their raw regex and flagged dynamic.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass

_RULE = re.compile(r"^\s*RewriteRule\s+(\S+)\s+(\S+)(?:\s+\[([^\]]*)\])?", re.IGNORECASE)
_META = re.compile(r"[()\[\]{}|*+?\\.]")


@dataclass(frozen=True)
class RewriteRoute:
    route: str | None  # "/api/invoice" when the pattern is a plain literal, else None
    pattern: str
    target: str  # repo-relative path of the script the rule rewrites to
    line: int


def _literal_route(pattern: str) -> str | None:
    p = pattern.removeprefix("^").removesuffix("$").removesuffix("/?")
    p = p.replace(r"\.", ".")
    if _META.search(p.replace(".", "")):
        return None
    return "/" + p.lstrip("/")


def parse_htaccess(text: str, htaccess_path: str) -> list[RewriteRoute]:
    base = posixpath.dirname(htaccess_path)
    out: list[RewriteRoute] = []
    for i, raw in enumerate(text.splitlines(), start=1):
        m = _RULE.match(raw)
        if not m or m.group(2) == "-":
            continue
        target = m.group(2).split("?", 1)[0].lstrip("/")
        if not target.endswith(".php"):
            continue
        out.append(
            RewriteRoute(
                route=_literal_route(m.group(1)),
                pattern=m.group(1),
                target=posixpath.normpath(posixpath.join(base, target)),
                line=i,
            )
        )
    return out
