"""Plug-in families: code a core loader includes at runtime from a directory.

`include(DIR_WS_MODULES . 'payment/' . $file)` stays an UNRESOLVED edge: which file runs is
configuration. The resolver records the literal shape of the path (`path_pattern`,
e.g. `includes/modules/payment/*`). Here every file that fits the most specific pattern is
grouped by directory into one plug-in family, together with the code those files call that no
entry point reaches. A pattern whose candidates are mostly included statically elsewhere is a
general loader (e.g. any class file), not a plug-in directory, and is skipped. The family is
a fact about the code layout; the link from a feature to a family ("may load") is a
candidate, never a resolved call. Patterns without a named
directory (`*/*.php`) are too vague and are skipped.
"""

from __future__ import annotations

import posixpath
import re
from collections import defaultdict
from dataclasses import dataclass

from lma.summarise.graphview import ProjectGraph

MAX_FAMILY = 5000
_NAMED_DIR = re.compile(r"[A-Za-z][A-Za-z0-9_\-]+/")


@dataclass(frozen=True)
class Loader:
    file: str  # File node id holding the include
    raw: str
    pattern: str
    cite: str | None


def _regex(pattern: str) -> re.Pattern[str]:
    """`*` is one runtime value inside a path segment; a leading `*` is an unknown base."""
    parts = [re.escape(p) for p in pattern.split("*")]
    head = ""
    if pattern.startswith("*"):
        head, parts = "(?:.*/)?", parts[1:]
    return re.compile("^" + head + "[^/]*".join(parts) + "$")


def _literal(pattern: str) -> str:
    return pattern.replace("*", "")


def loaders(g: ProjectGraph) -> list[Loader]:
    out = []
    for edges in g.out.values():
        for e in edges:
            pat = e.props.get("path_pattern")
            if e.type != "UNRESOLVED" or not pat or not _NAMED_DIR.search(_literal(str(pat))):
                continue
            out.append(Loader(e.src, str(e.props.get("raw") or ""), str(pat), e.cite))
    return sorted(out, key=lambda x: (x.file, x.pattern, x.cite or ""))


def _candidates(pattern: str, repo: str, files: dict[str, list[str]]) -> list[tuple[str, str]]:
    """(repo, path) of files the pattern may load. A literal absolute deploy path
    (/var/www/shop/includes/...) is matched by dropping leading segments; an unknown base
    (`*` first) may sit in any repo of the project."""
    pats = [pattern]
    if not pattern.startswith("*"):
        segs = pattern.split("/")
        pats += ["/".join(segs[i:]) for i in range(1, len(segs) - 1)]
    for p in pats:
        if not _NAMED_DIR.search(_literal(p)):
            break
        rx = _regex(p)
        repos = [repo] if not p.startswith("*") else [repo, *sorted(set(files) - {repo})]
        for r in repos:
            hits = [(r, f) for f in files.get(r, []) if rx.match(f)]
            if hits:
                return hits
    return []


def _defined_in(g: ProjectGraph) -> dict[tuple[str, str], list[str]]:
    out: dict[tuple[str, str], list[str]] = defaultdict(list)
    for n in g.by_kind("Function"):
        if g.is_real(n["id"]) and (not n.get("is_file_main") or g.outgoing(n["id"], "CALLS")):
            out[(str(n["repo"]), str(n["path"]))].append(n["id"])
    return out


@dataclass
class Family:
    repo: str
    dir: str
    files: list[str]
    seeds: set[str]
    loaders: list[Loader]


def families(g: ProjectGraph) -> list[Family]:
    files: dict[str, list[str]] = defaultdict(list)
    for n in g.by_kind("File"):
        if g.is_real(n["id"]):
            files[str(n["repo"])].append(str(n["path"]))
    best: dict[tuple[str, str], tuple[int, list[Loader]]] = {}
    for ld in loaders(g):
        repo = str(g.nodes[ld.file].get("repo"))
        spec = len(_literal(ld.pattern))
        cands = _candidates(ld.pattern, repo, files)
        static = sum(bool(g.incoming(f"File:{r}:{p}", "INCLUDES")) for r, p in cands)
        if static * 2 > len(cands):
            continue  # a general loader (most of its files are also included statically)
        for key in cands:
            cur = best.get(key)
            if cur is None or spec > cur[0]:
                best[key] = (spec, [ld])
            elif spec == cur[0] and ld not in cur[1]:
                cur[1].append(ld)
    defined = _defined_in(g)
    fams: dict[tuple[str, str], Family] = {}
    for (repo, path), (_, lds) in sorted(best.items()):
        seeds = defined.get((repo, path), [])
        if not seeds:
            continue  # language files, templates: nothing callable
        d = posixpath.dirname(path)
        fam = fams.setdefault((repo, d), Family(repo, d, [], set(), []))
        fam.files.append(path)
        fam.seeds.update(seeds)
        for ld in lds:
            if ld not in fam.loaders:
                fam.loaders.append(ld)
    return [fams[k] for k in sorted(fams)]
