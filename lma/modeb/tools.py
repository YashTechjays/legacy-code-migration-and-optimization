"""Tools for the Mode B generator agent: read the legacy repo and the spec, write only the
new app's code, check it, replay the VISIBLE recorded cases. Hidden cases never reach the
agent; they are replayed by the loop afterwards (overfitting check)."""

from __future__ import annotations

import fnmatch
import json
import posixpath
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lma.gateway.injection import annotate, mark_line
from lma.gateway.redact import redact

WRITABLE = ("app/",)
WRITABLE_EXT = {".py", ".txt", ".json", ".sql", ".html"}
MAX_LINES = 400


class ToolError(ValueError):
    pass


@dataclass
class ModeBTools:
    legacy: Path  # legacy repo root (read-only)
    out: Path  # output repo root (the new app)
    spec: dict[str, Any]  # spec with VISIBLE cases and recordings only
    check: Callable[[], dict[str, Any]]  # compile + import
    replay: Callable[[], dict[str, Any]]  # replay visible cases
    calls: list[dict[str, Any]] = field(default_factory=list)
    writes: list[str] = field(default_factory=list)
    on_call: Callable[[dict[str, Any]], None] | None = None

    @property
    def scope(self) -> list[str]:
        return list(WRITABLE)

    def call(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        t0 = time.perf_counter()
        fn = getattr(self, f"t_{tool}", None)
        try:
            res: dict[str, Any] = fn(**args) if fn else {"error": f"unknown tool {tool}"}
        except ToolError as e:
            res = {"error": str(e)}
        except TypeError as e:
            res = {"error": f"bad arguments: {e}"}
        call = {
            "tool": tool,
            "args": {
                k: v if len(str(v)) < 200 else f"<{len(str(v))} chars>" for k, v in args.items()
            },
            "ms": round((time.perf_counter() - t0) * 1000, 1),
            "error": res.get("error"),
        }
        self.calls.append(call)
        if self.on_call:
            self.on_call(call)
        return res

    def _path(self, root: Path, path: str) -> tuple[str, Path]:
        rel = posixpath.normpath(path.replace("\\", "/").lstrip("/"))
        if rel.startswith("..") or rel == "." or ".git" in rel.split("/"):
            raise ToolError(f"bad path {path!r}")
        full = (root / rel).resolve()
        if root.resolve() not in full.parents:
            raise ToolError(f"path escapes the repo: {path!r}")
        return rel, full

    # ------------------------------------------------------------------ read
    def t_read_spec(self) -> dict[str, Any]:
        return {"spec": self.spec}

    def t_list_files(self, where: str = "legacy", pattern: str = "*") -> dict[str, Any]:
        root = self.legacy if where == "legacy" else self.out
        files = [
            p.relative_to(root).as_posix()
            for p in sorted(root.rglob("*"))
            if p.is_file()
            and ".git" not in p.parts
            and "__pycache__" not in p.parts
            and fnmatch.fnmatch(p.name, pattern)
        ]
        return {"where": where, "files": files[:300]}

    def t_read_file(self, path: str, where: str = "legacy", start_line: int = 1) -> dict[str, Any]:
        rel, full = self._path(self.legacy if where == "legacy" else self.out, path)
        if not full.is_file():
            raise ToolError(f"no such file in {where}: {rel}")
        lines = full.read_text(encoding="utf-8", errors="replace").splitlines()
        chunk = lines[max(0, start_line - 1) : max(0, start_line - 1) + MAX_LINES]
        r = redact("\n".join(f"{i}: {ln}" for i, ln in enumerate(chunk, max(1, start_line))))
        text, suspect = annotate("\n".join(chunk), r.text, max(1, start_line))
        out = {"path": rel, "where": where, "lines": len(lines), "text": text}
        return out | ({"untrusted_instruction_lines": suspect} if suspect else {})

    def t_search(self, pattern: str, where: str = "legacy") -> dict[str, Any]:
        try:
            rx = re.compile(pattern)
        except re.error as e:
            raise ToolError(f"bad regex: {e}") from e
        root = self.legacy if where == "legacy" else self.out
        hits = []
        for p in sorted(root.rglob("*")):
            if not p.is_file() or ".git" in p.parts:
                continue
            for i, ln in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if rx.search(ln):
                    rel = p.relative_to(root).as_posix()
                    hits.append(mark_line(f"{rel}:{i}: {redact(ln.strip()[:200]).text}", ln))
        return {"hits": hits[:60]}

    # ------------------------------------------------------------------ write
    def _writable(self, rel: str) -> None:
        if not rel.startswith(WRITABLE) or posixpath.splitext(rel)[1] not in WRITABLE_EXT:
            raise ToolError(
                f"you may only write {', '.join(sorted(WRITABLE_EXT))} files under app/"
            )

    def t_write_file(self, path: str, content: str) -> dict[str, Any]:
        rel, full = self._path(self.out, path)
        self._writable(rel)
        if "[REDACTED:" in content:
            raise ToolError("never write [REDACTED:...] markers; read configuration from env")
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(content, encoding="utf-8")
        self.writes.append(rel)
        return {"path": rel, "bytes": len(content.encode())}

    def t_replace_in_file(self, path: str, old: str, new: str) -> dict[str, Any]:
        rel, full = self._path(self.out, path)
        self._writable(rel)
        if not full.is_file():
            raise ToolError(f"no such file: {rel}")
        text = full.read_text(encoding="utf-8")
        if text.count(old) != 1:
            raise ToolError(f"`old` must occur exactly once in {rel} (found {text.count(old)})")
        full.write_text(text.replace(old, new), encoding="utf-8")
        self.writes.append(rel)
        return {"path": rel, "replaced": 1}

    # ------------------------------------------------------------------ run
    def t_check(self) -> dict[str, Any]:
        return self.check()

    def t_replay(self) -> dict[str, Any]:
        res = self.replay()
        if res.get("passed") == res.get("total"):
            res.pop("logs", None)
        out: dict[str, Any] = json.loads(json.dumps(res, default=str))
        return out


TOOL_SPECS: list[tuple[str, str, dict[str, Any], list[str]]] = [
    (
        "read_spec",
        "The endpoint's behaviour spec: inputs, tables, response type, the seed, and "
        "the recorded legacy responses + database changes for the visible cases.",
        {},
        [],
    ),
    (
        "list_files",
        "List files. where = legacy (the legacy repo) | new (the FastAPI app).",
        {"where": {"type": "string"}, "pattern": {"type": "string"}},
        [],
    ),
    (
        "read_file",
        "Read a file with line numbers (where = legacy | new).",
        {
            "path": {"type": "string"},
            "where": {"type": "string"},
            "start_line": {"type": "integer"},
        },
        ["path"],
    ),
    (
        "search",
        "Regex search (where = legacy | new).",
        {"pattern": {"type": "string"}, "where": {"type": "string"}},
        ["pattern"],
    ),
    (
        "write_file",
        "Create or overwrite a file under app/ in the new app.",
        {"path": {"type": "string"}, "content": {"type": "string"}},
        ["path", "content"],
    ),
    (
        "replace_in_file",
        "Replace text that occurs exactly once in a file under app/.",
        {"path": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"}},
        ["path", "old", "new"],
    ),
    (
        "check",
        "Byte-compile and import the app (Python 3.12, FastAPI, SQLAlchemy 2, PyMySQL / pymssql).",
        {},
        [],
    ),
    (
        "replay",
        "Start the app against a fresh copy of the seeded database and replay the "
        "visible recorded cases; returns every mismatch.",
        {},
        [],
    ),
]
