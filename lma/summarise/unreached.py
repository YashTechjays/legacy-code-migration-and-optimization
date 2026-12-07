"""Why a function is not reached from any entry point. Deterministic; the reason is a
fact a reader can check, never a guessed call target.

Kinds, first match wins:
- third_party: its file is vendored code (File.is_third_party).
- magic_method: PHP calls it implicitly (__get, __toString, ...).
- named_in_text: its name appears as a string elsewhere (a callback passed by name, a
  configuration row's set_function, session handlers). Needs the source text.
- untyped_dispatch: a method whose name reached code calls on an object of unknown type
  (`$obj->name()` with several classes defining `name`). A candidate, not an edge.
- called_by_unreached: only other unreached code calls it; `root` is the reason of the code
  at the top of that chain.
- no_reference: nothing found. Dead code, or called from outside the code base, or through a
  name built at runtime that is not visible in the code (`$fn = 'quote_' . $svc`).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from lma.summarise.graphview import ProjectGraph

TEXT_EXTENSIONS = {".php", ".inc", ".phtml", ".sql", ".cs", ".vb", ".aspx", ".ascx", ".cshtml",
                   ".config", ".xml", ".tpl"}  # fmt: skip
MAX_TEXT_BYTES = 2_000_000
MIN_NAME = 5  # shorter names match too much text
_SKIP_DIRS = {".git", "node_modules", "bin", "obj"}


@dataclass(frozen=True)
class Why:
    kind: str
    detail: str
    cite: str | None = None
    root: str | None = None  # for called_by_unreached: the kind at the top of the chain


def disk_texts(g: ProjectGraph) -> list[tuple[str, str, str]]:
    """(repo, path, text) of the project's source and data files (read-only, from disk)."""
    roots = {r: Path(p) for r, p in g.repo_roots().items()}
    out = []
    for repo, root in sorted(roots.items()):
        if not root.is_dir():
            continue
        nested = [p for p in roots.values() if p != root and p.is_relative_to(root)]
        for f in sorted(root.rglob("*")):
            if f.suffix.lower() not in TEXT_EXTENSIONS or not f.is_file():
                continue
            if any(f.is_relative_to(n) for n in nested) or _SKIP_DIRS & set(f.parts):
                continue
            if f.stat().st_size > MAX_TEXT_BYTES:
                continue
            out.append((repo, f.relative_to(root).as_posix(), f.read_text(errors="replace")))
    return out


def _short(fid: str) -> str:
    return fid.split(":", 2)[-1]


def named_in_text(
    names: dict[str, list[str]], texts: Iterable[tuple[str, str, str]]
) -> dict[str, str]:
    """name -> first cite where it appears quoted: 'name' or 'name( (a call written as data)."""
    if not names:
        return {}
    alt = "|".join(sorted((re.escape(n) for n in names), key=len, reverse=True))
    rx = re.compile(rf"""(?<![\w$])['"]({alt})(?:['"]|\()""")
    found: dict[str, str] = {}
    for repo, path, text in texts:
        for i, line in enumerate(text.splitlines(), start=1):
            for m in rx.finditer(line):
                found.setdefault(m.group(1), f"[{repo}/{path}:L{i}-L{i}]")
    return found


def classify(
    g: ProjectGraph,
    unreached: list[str],
    reached: set[str],
    texts: Iterable[tuple[str, str, str]] | None = None,
) -> dict[str, Why]:
    out: dict[str, Why] = {}
    called_untyped: dict[str, str] = {}
    for fid in sorted(reached):
        for name in g.nodes.get(fid, {}).get("external_calls") or []:
            called_untyped.setdefault(str(name).rsplit("::", 1)[-1].lower(), fid)
    names: dict[str, list[str]] = {}
    for fid in unreached:
        if "::" not in _short(fid) and len(_short(fid)) >= MIN_NAME:
            names.setdefault(_short(fid), []).append(fid)
    in_text = named_in_text(names, texts) if texts is not None else {}
    pending = []
    for fid in unreached:
        n = g.nodes.get(fid) or {}
        file = g.nodes.get(f"File:{n.get('repo')}:{n.get('path')}") or {}
        short = _short(fid)
        method = short.rsplit("::", 1)[-1]
        if file.get("is_third_party"):
            out[fid] = Why("third_party", "vendored file")
        elif "::" in short and method.startswith("__"):
            out[fid] = Why("magic_method", f"{method} is called implicitly by PHP")
        elif short in in_text:
            out[fid] = Why("named_in_text", "its name is written as a string", in_text[short])
        elif "::" in short and method.lower() in called_untyped:
            src = called_untyped[method.lower()]
            out[fid] = Why(
                "untyped_dispatch",
                f"{src} calls ->{method}() on an object of unknown type (candidate)",
                g.node_cite(src),
            )
        elif any(e.src != fid for e in g.incoming(fid, "CALLS")):
            pending.append(fid)
        else:
            out[fid] = Why("no_reference", "no call, no string use, no loader found")
    changed = True
    while changed and pending:
        changed = False
        for fid in list(pending):
            callers = sorted(e.src for e in g.incoming(fid, "CALLS") if e.src in out)
            if callers:
                top = out[callers[0]]
                out[fid] = Why(
                    "called_by_unreached",
                    f"only unreached code calls it, e.g. {callers[0]}",
                    g.node_cite(callers[0]),
                    top.root or top.kind,
                )
                pending.remove(fid)
                changed = True
    for fid in pending:  # cycles of unreached code with nothing on top
        out[fid] = Why("called_by_unreached", "only a cycle of unreached code calls it",
                       None, "no_reference")  # fmt: skip
    return out
