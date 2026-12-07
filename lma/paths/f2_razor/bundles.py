"""System.Web.Optimization bundles -> the files they serve, read from BundleConfig.cs.

`bundles.Add(new ScriptBundle("~/bundles/jquery").Include("~/Scripts/jquery-{version}.js"))`
-> {"~/bundles/jquery": ["~/Scripts/jquery-3.3.1.js"]}, resolved against the files on disk
the way debug-mode bundling does: `{version}` and `*` wildcards, the ignore list, the
non-minified file when both exist, in include order. Unresolvable includes are reported,
never invented.
"""

from __future__ import annotations

import fnmatch
import posixpath
import re
from dataclasses import dataclass, field
from pathlib import Path

from lma.paths.f2_razor.csharp import match_paren, split_args, string_lit

_NEW_BUNDLE = re.compile(r"new\s+(Script|Style)Bundle\s*\(")
_INCLUDE = re.compile(r"\.\s*Include(?:Directory)?\s*\(")
_VERSION = r"(?:\d+(?:\.\d+)*(?:-[0-9A-Za-z.]+)?)"


@dataclass
class Bundle:
    path: str  # ~/bundles/jquery
    kind: str  # script | style
    includes: list[str] = field(default_factory=list)  # as written
    files: list[str] = field(default_factory=list)  # ~/-paths that exist
    unresolved: list[str] = field(default_factory=list)
    source: str = ""  # file:line of the definition


def find_bundle_configs(repo: Path, project_dir: str) -> list[str]:
    base = repo / project_dir if project_dir else repo
    out = []
    for p in sorted(base.rglob("*.cs")):
        rel = p.relative_to(repo).as_posix()
        if {"bin", "obj"} & set(rel.lower().split("/")):
            continue
        try:
            text = p.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        if "BundleCollection" in text and _NEW_BUNDLE.search(text):
            out.append(rel)
    return out


def parse_bundles(repo: Path, project_dir: str, ignore: list[str]) -> dict[str, Bundle]:
    """Bundles defined in the project's C# (repo-relative paths), resolved on disk."""
    out: dict[str, Bundle] = {}
    root = repo / project_dir if project_dir else repo
    for rel in find_bundle_configs(repo, project_dir):
        text = (repo / rel).read_text(encoding="utf-8-sig", errors="replace")
        for m in _NEW_BUNDLE.finditer(text):
            close = match_paren(text, m.end() - 1)
            if close is None:
                continue
            args = split_args(text[m.end() : close])
            path = string_lit(args[0]) if args else None
            if path is None:
                continue
            b = Bundle(path, "script" if m.group(1) == "Script" else "style")
            b.source = f"{rel}:{text.count(chr(10), 0, m.start()) + 1}"
            # the chained .Include(...) calls up to the end of the statement
            stmt_end = _statement_end(text, close)
            pos = close + 1
            while True:
                inc = _INCLUDE.search(text, pos, stmt_end)
                if not inc:
                    break
                c2 = match_paren(text, inc.end() - 1)
                if c2 is None:
                    break
                for a in split_args(text[inc.end() : c2]):
                    v = string_lit(a)
                    if v is not None and v.startswith("~/"):
                        b.includes.append(v)
                pos = c2 + 1
            for inc_path in b.includes:
                files = resolve_include(root, inc_path, ignore)
                if files:
                    b.files += [f for f in files if f not in b.files]
                else:
                    b.unresolved.append(inc_path)
            out[path.lower()] = b
    return out


def _statement_end(text: str, pos: int) -> int:
    depth = 0
    for j in range(pos, len(text)):
        c = text[j]
        if c in "({[":
            depth += 1
        elif c in ")}]":
            depth -= 1
        elif c == ";" and depth <= 0:
            return j
    return len(text)


def resolve_include(root: Path, include: str, ignore: list[str]) -> list[str]:
    """`~/Scripts/jquery-{version}.js` -> ['~/Scripts/jquery-3.3.1.js'] (files under the
    project folder `root`). Debug-mode rules: ignore list, prefer the non-minified file."""
    rel = include[2:]
    folder, pattern = posixpath.split(rel)
    d = root / folder if folder else root
    if not d.is_dir():
        return []
    rx = re.escape(pattern).replace(re.escape("{version}"), _VERSION).replace(r"\*", ".*")
    names = sorted(p.name for p in d.iterdir() if p.is_file())
    hits = [
        n
        for n in names
        if re.fullmatch(rx, n, re.I) and not any(fnmatch.fnmatch(n.lower(), i) for i in ignore)
    ]
    lower = {n.lower() for n in hits}
    keep = []
    for n in hits:
        stem, ext = posixpath.splitext(n)
        if stem.lower().endswith(".min") and (stem[:-4] + ext).lower() in lower:
            continue  # the non-minified sibling is served in debug mode
        keep.append(n)
    return [f"~/{folder}/{n}" if folder else f"~/{n}" for n in keep]
