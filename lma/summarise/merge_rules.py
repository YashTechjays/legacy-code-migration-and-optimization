"""Merge evidence for the feature mapper. Deterministic; no model here.

Two entry groups are one feature when they share code that is *theirs*. Code that every page
loads, or a library several pages include, says nothing about the feature: an e-mail class
used by the order page and the mailing page does not make them one feature. So:

- Library file: a file (not an entry page) that the bootstrap loads for many groups, or that
  two or more files include. Its functions are never merge evidence (`library_cutoff`).
- Distinctive signature: the handlers, the code few groups reach (<= RARE_MAX) that is not
  library code, and the tables that code writes. Jaccard >= MERGE_JACCARD merges.
- File-name prefix (`prefix_merge`): pages in one directory whose names start with the same
  word (checkout_shipping.php, checkout_payment.php) are one feature when they also share
  code that only pages with that prefix reach, or write the same table. Naming alone never
  merges.
"""

from __future__ import annotations

import posixpath
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from lma.summarise.graphview import ProjectGraph

RARE_MAX = 3  # a function reached by at most this many groups is distinctive for merging
MERGE_JACCARD = 0.5
MERGE_MIN_COMMON = 2
LIBRARY_MIN_INCLUDERS = 2
_TOKEN = re.compile(r"[a-z0-9]{3,}")


@dataclass(frozen=True)
class Group:
    """What the merge rules need to know about one entry group."""

    repo: str
    handlers: frozenset[str]
    functions: frozenset[str]
    prefix: tuple[str, str] | None
    classes: frozenset[str] = frozenset()  # classes the handlers are methods of


def file_of(g: ProjectGraph, fid: str) -> str | None:
    n = g.nodes.get(fid) or {}
    if not n.get("repo") or not n.get("path"):
        return None
    return f"File:{n['repo']}:{n['path']}"


def prefix_key(kind: str, name: str) -> tuple[str, str] | None:
    """(directory, first word of the file name) of an HTTP page entry, else None."""
    if kind != "Endpoint":
        return None
    path = re.sub(r"^(?:ANY|GET|POST|PUT|DELETE|PATCH)\s+/?", "", name.strip())
    if " " in path:  # CRON / CLI entries
        return None
    base = posixpath.basename(path).split(".", 1)[0].lower()
    m = _TOKEN.match(re.split(r"[_\-]", base)[0])
    if not m or m.group(0) != re.split(r"[_\-]", base)[0]:
        return None
    return posixpath.dirname(path).lower(), m.group(0)


def library_files(g: ProjectGraph, groups: Sequence[Group], threshold: int) -> set[str]:
    """Files loaded by the bootstrap of >= threshold groups, or included by >= 2 files."""
    entry_files = {f for gr in groups for h in gr.handlers if (f := file_of(g, h))}
    loaded_by: Counter[str] = Counter()
    for gr in groups:
        seen = {f for h in gr.handlers if (f := file_of(g, h))}
        frontier = list(seen)
        while frontier:
            nxt = []
            for f in frontier:
                for e in g.outgoing(f, "INCLUDES"):
                    if e.dst not in seen:
                        seen.add(e.dst)
                        nxt.append(e.dst)
            frontier = nxt
        loaded_by.update(seen)
    out = set()
    for f, n in loaded_by.items():
        if f in entry_files:
            continue
        includers = {e.src for e in g.incoming(f, "INCLUDES")}
        if len(includers) >= LIBRARY_MIN_INCLUDERS or n >= threshold:
            out.add(f)
    return out


def _writes(g: ProjectGraph, functions: set[str]) -> set[str]:
    out = set()
    for fid in functions:
        for e in g.outgoing(fid, "WRITES"):
            if g.nodes[e.dst].get("kind") == "DbTable":
                out.add(f"W:{g.name(e.dst)}")
    return out


def merge_pairs(
    g: ProjectGraph,
    groups: Sequence[Group],
    reach: dict[str, set[int]],
    shared: set[str],
    library: set[str] | None,
    prefix_merge: bool,
) -> list[tuple[int, int, str]]:
    """Pairs (i, j, reason) to merge. `library=None` turns the library cut-off off (the
    D27 rule: any rarely reached code counts, and so does any written table)."""
    common_tables: set[str] = set()
    if library is not None:  # a table many groups write is no more distinctive than a helper
        written = Counter(t for gr in groups for t in _writes(g, set(gr.functions - shared)))
        common_tables = {t for t, n in written.items() if n > RARE_MAX}
    sigs = []
    for gr in groups:
        rare = set(gr.handlers) | {
            f
            for f in gr.functions - gr.handlers - shared
            if len(reach.get(f, ())) <= RARE_MAX
            and (library is None or file_of(g, f) not in library)
        }
        sigs.append(rare | (_writes(g, rare) - common_tables))
    families: dict[tuple[str, tuple[str, str]], set[int]] = {}
    for i, gr in enumerate(groups):
        if gr.prefix is not None:
            families.setdefault((gr.repo, gr.prefix), set()).add(i)
    out: list[tuple[int, int, str]] = []
    for i in range(len(groups)):
        for j in range(i + 1, len(groups)):
            a, b = groups[i], groups[j]
            if a.repo != b.repo:
                continue
            if a.classes & b.classes:
                out.append((i, j, "handlers in the same class"))
                continue
            inter = len(sigs[i] & sigs[j])
            if inter >= MERGE_MIN_COMMON and inter / len(sigs[i] | sigs[j]) >= MERGE_JACCARD:
                out.append((i, j, f"shared code/written tables (Jaccard >= {MERGE_JACCARD})"))
                continue
            if not prefix_merge or a.prefix is None or a.prefix != b.prefix:
                continue
            fam = families[(a.repo, a.prefix)]
            own = {
                f
                for f in (a.functions & b.functions) - shared - a.handlers - b.handlers
                if reach.get(f, set()) <= fam
            }
            tables = (
                _writes(g, set(a.functions - shared)) & _writes(g, set(b.functions - shared))
            ) - common_tables
            if own or tables:
                why = f"same file-name prefix '{a.prefix[1]}' + code only those pages use"
                out.append((i, j, why))
    return out
