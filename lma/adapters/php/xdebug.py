"""Parser for Xdebug function traces in the computerized format (trace_format=1), Xdebug 2
and 3. Deterministic; reads only the fields LMA needs (never the argument values).

Entry record (tab-separated):
    level, function #, "0", time, memory, function name, user-defined (1|0),
    include/require file, call-site file, call-site line[, arg count, args...]
Exit ("1") and return ("R") records and the header / footer lines are skipped.

Each entry becomes an ObservedCall: who was called, from which file and line. The callee's
own file is known when it ran code that called something: the call site of its first
child (`def_file`). Include frames (`require_once` ...) carry the included file.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

INCLUDES = {"include", "include_once", "require", "require_once"}
SRC_PREFIX = "/src/"  # where Mode B mounts the legacy repo


@dataclass
class ObservedCall:
    trace: str  # trace file name
    trace_line: int  # 1-based line of the entry record in the trace file
    level: int
    fn_no: int
    name: str  # as Xdebug writes it: f, Cls->m, Cls::m, {main}, require_once, {closure:...}
    user: bool  # user-defined (True) or internal
    call_file: str  # repo-relative if under /src/, else the absolute path
    call_line: int
    include_file: str = ""  # include frames: the included file
    parent: int | None = None  # index of the calling frame in the parsed list
    def_file: str = ""  # file the callee's own code ran in (from its first child)

    @property
    def in_repo(self) -> bool:
        return not self.call_file.startswith("/")

    @property
    def is_include(self) -> bool:
        """include / require frames and eval(): language constructs, not calls."""
        return self.name in INCLUDES or self.name == "eval"

    @property
    def normal_name(self) -> str:
        """Graph-style name: `Cls->m` and `Cls::m` both become `Cls::m`."""
        return self.name.replace("->", "::")


def _rel(path: str, prefix: str) -> str:
    return path[len(prefix) :] if path.startswith(prefix) else path


def parse_trace(text: str, name: str = "", prefix: str = SRC_PREFIX) -> list[ObservedCall]:
    """Every entry record of one computerized trace, with parents and callee files."""
    calls: list[ObservedCall] = []
    open_at: dict[int, int] = {}  # level -> index of the frame open at that level
    for n, raw in enumerate(text.splitlines(), start=1):
        f = raw.split("\t")
        if len(f) < 10 or f[2] != "0" or not f[0].isdigit():
            continue  # header, footer, exit / return records, truncated line
        try:
            level, fn_no, line = int(f[0]), int(f[1]), int(f[9])
        except ValueError:
            continue
        parent = open_at.get(level - 1)
        call = ObservedCall(
            trace=name,
            trace_line=n,
            level=level,
            fn_no=fn_no,
            name=f[5],
            user=f[6] == "1",
            call_file=_rel(f[8], prefix),
            call_line=line,
            include_file=_rel(f[7], prefix) if f[7] else "",
            parent=parent,
        )
        if parent is not None and not calls[parent].def_file:
            calls[parent].def_file = call.call_file
        open_at[level] = len(calls)
        for deeper in [k for k in open_at if k > level]:
            del open_at[deeper]
        calls.append(call)
    return calls


def parse_trace_file(path: Path, prefix: str = SRC_PREFIX) -> list[ObservedCall]:
    return parse_trace(path.read_text(encoding="utf-8", errors="replace"), path.name, prefix)
