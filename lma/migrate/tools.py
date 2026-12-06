"""Tools the migration agent gets for one unit: confined to the unit's worktree.

Framework-neutral: plain methods returning JSON-able dicts. The Claude fix worker
(lma/agents/workers/claude_fix.py) serves them as an in-process MCP server; any other
backend can wrap the same methods.

- read: any file in the worktree (repo checkout), and the legacy original of any file;
  every text is secret-redacted before it is returned (it goes to a model).
- write: only inside the unit's scope (its project folder, plus extra folders the loop
  allows, e.g. a dependency a failing test points at); only source / project / config
  text files; no deletes, no renames, nothing under bin/ obj/ .git/.
- build / run_tests: the sandbox (no network except restore).
Every call is recorded for the evidence report.
"""

from __future__ import annotations

import fnmatch
import posixpath
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lma.gateway.injection import annotate, mark_line
from lma.gateway.redact import redact
from lma.migrate.sandbox import DotnetSandbox, StepResult, TestRun

WRITABLE_EXT = {
    ".cs",
    ".csproj",
    ".json",
    ".config",
    ".cshtml",
    ".razor",
    ".xml",
    ".resx",
    ".settings",
    ".props",
    ".targets",
    ".txt",
    ".sql",
    ".css",
    ".js",
    ".html",
}
FORBIDDEN_PARTS = {"bin", "obj", ".git", ".vs", ".lma", "packages", "node_modules"}
MAX_READ_LINES = 400
MAX_FILE_BYTES = 400_000
MAX_SEARCH_HITS = 60
MAX_ERRORS_SHOWN = 40


class ToolError(ValueError):
    """A tool call the agent made wrongly (bad path, no match): returned as an error text."""


@dataclass
class ToolLog:
    calls: list[dict[str, Any]] = field(default_factory=list)
    writes: list[str] = field(default_factory=list)
    builds: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class UnitTools:
    tree: Path  # worktree root (mirror-relative paths)
    repo_prefix: str  # "" or the repo's subdir inside the mirror
    legacy_tree: Path  # read-only checkout of the legacy cutoff
    scope: list[str]  # repo-relative folders the agent may write in
    project: str  # repo-relative .csproj to build
    test_projects: list[str]  # repo-relative test .csproj files to run
    sandbox: DotnetSandbox
    log: ToolLog = field(default_factory=ToolLog)
    restore_needed: bool = True
    on_call: Callable[[dict[str, Any]], None] | None = None

    # ------------------------------------------------------------------ paths
    def _repo(self, tree: Path) -> Path:
        return tree / self.repo_prefix if self.repo_prefix else tree

    def _resolve(self, path: str, tree: Path | None = None) -> tuple[str, Path]:
        rel = posixpath.normpath(path.replace("\\", "/").lstrip("/"))
        if rel.startswith("..") or rel == ".":
            raise ToolError(f"path must be inside the repo: {path!r}")
        if FORBIDDEN_PARTS & {p.lower() for p in rel.split("/")}:
            raise ToolError(f"build output / VCS folders are off limits: {path!r}")
        root = self._repo(tree or self.tree).resolve()
        full = (root / rel).resolve()
        if root not in full.parents and full != root:
            raise ToolError(f"path escapes the repo: {path!r}")
        return rel, full

    def _writable(self, rel: str) -> None:
        if not any(rel == s or rel.startswith(s.rstrip("/") + "/") for s in self.scope):
            raise ToolError(
                f"{rel} is outside this unit; you may only change files under: "
                + ", ".join(self.scope)
            )
        if posixpath.splitext(rel)[1].lower() not in WRITABLE_EXT:
            raise ToolError(f"cannot write {rel}: only source / project / config text files")

    def _record(
        self, tool: str, args: dict[str, Any], t0: float, result: dict[str, Any]
    ) -> dict[str, Any]:
        call = {
            "tool": tool,
            "args": {
                k: (v if len(str(v)) < 200 else f"<{len(str(v))} chars>") for k, v in args.items()
            },
            "ms": round((time.perf_counter() - t0) * 1000, 1),
            "error": result.get("error"),
        }
        self.log.calls.append(call)
        if self.on_call:
            self.on_call(call)
        return result

    def call(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        """Dispatch by name; agent mistakes come back as {'error': ...}, never raise."""
        t0 = time.perf_counter()
        fn = getattr(self, f"t_{tool}", None)
        if fn is None:
            return self._record(tool, args, t0, {"error": f"unknown tool {tool}"})
        try:
            res: dict[str, Any] = fn(**args)
        except ToolError as e:
            res = {"error": str(e)}
        except TypeError as e:
            res = {"error": f"bad arguments: {e}"}
        return self._record(tool, args, t0, res)

    # ------------------------------------------------------------------ tools
    def t_list_files(self, folder: str = "", pattern: str = "*") -> dict[str, Any]:
        _, full = self._resolve(folder or ".") if folder else ("", self._repo(self.tree).resolve())
        if not full.is_dir():
            raise ToolError(f"not a folder: {folder}")
        root = self._repo(self.tree).resolve()
        out = []
        for p in sorted(full.rglob("*")):
            r = p.relative_to(root).as_posix()
            if (
                p.is_file()
                and not FORBIDDEN_PARTS & {x.lower() for x in r.split("/")[:-1]}
                and fnmatch.fnmatch(p.name, pattern)
            ):
                out.append(r)
            if len(out) >= 300:
                break
        return {"files": out, "truncated": len(out) >= 300}

    def t_read_file(
        self, path: str, start_line: int = 1, max_lines: int = MAX_READ_LINES, legacy: bool = False
    ) -> dict[str, Any]:
        rel, full = self._resolve(path, self.legacy_tree if legacy else None)
        if not full.is_file():
            raise ToolError(f"no such file{' in the legacy code' if legacy else ''}: {rel}")
        if full.stat().st_size > MAX_FILE_BYTES:
            raise ToolError(f"{rel} is too large to read here")
        lines = full.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        start = max(1, start_line)
        chunk = lines[start - 1 : start - 1 + max(1, min(max_lines, MAX_READ_LINES))]
        text = "\n".join(f"{i}: {ln}" for i, ln in enumerate(chunk, start))
        r = redact(text)
        shown, suspect = annotate("\n".join(chunk), r.text, start)
        out = {
            "path": rel,
            "legacy": legacy,
            "lines": len(lines),
            "from": start,
            "to": start + len(chunk) - 1,
            "text": shown,
            "redactions": r.count,
        }
        return out | ({"untrusted_instruction_lines": suspect} if suspect else {})

    def t_search(self, pattern: str, glob: str = "*.cs", legacy: bool = False) -> dict[str, Any]:
        try:
            rx = re.compile(pattern)
        except re.error as e:
            raise ToolError(f"bad regex: {e}") from e
        root = self._repo(self.legacy_tree if legacy else self.tree).resolve()
        hits = []
        for p in sorted(root.rglob(glob)):
            r = p.relative_to(root).as_posix()
            if not p.is_file() or FORBIDDEN_PARTS & {x.lower() for x in r.split("/")[:-1]}:
                continue
            for i, ln in enumerate(
                p.read_text(encoding="utf-8-sig", errors="replace").splitlines(), 1
            ):
                if rx.search(ln):
                    hits.append(mark_line(f"{r}:{i}: {redact(ln.strip()[:200]).text}", ln))
                    if len(hits) >= MAX_SEARCH_HITS:
                        return {"hits": hits, "truncated": True}
        return {"hits": hits, "truncated": False}

    def t_write_file(self, path: str, content: str) -> dict[str, Any]:
        rel, full = self._resolve(path)
        self._writable(rel)
        if "[REDACTED:" in content:
            raise ToolError(
                "content contains a [REDACTED:...] marker: edit around secrets with "
                "replace_in_file instead of rewriting the whole file"
            )
        full.parent.mkdir(parents=True, exist_ok=True)
        existed = full.exists()
        full.write_text(content, encoding="utf-8")
        self.log.writes.append(rel)
        if rel.endswith(".csproj"):
            self.restore_needed = True
        return {"path": rel, "created": not existed, "bytes": len(content.encode())}

    def t_replace_in_file(self, path: str, old: str, new: str, count: int = 1) -> dict[str, Any]:
        rel, full = self._resolve(path)
        self._writable(rel)
        if not full.is_file():
            raise ToolError(f"no such file: {rel}")
        if "[REDACTED:" in old or "[REDACTED:" in new:
            raise ToolError("do not copy [REDACTED:...] markers into edits")
        text = full.read_text(encoding="utf-8-sig", errors="replace")
        found = text.count(old)
        if found == 0:
            raise ToolError(
                f"text not found in {rel} (read the file again; match exactly, "
                "without the 'N: ' line prefixes)"
            )
        if count == 1 and found > 1:
            raise ToolError(
                f"text occurs {found} times in {rel}: include more context, or pass count"
            )
        full.write_text(text.replace(old, new, count if count > 0 else found), encoding="utf-8")
        self.log.writes.append(rel)
        if rel.endswith(".csproj"):
            self.restore_needed = True
        return {"path": rel, "replaced": min(found, count) if count > 0 else found}

    def t_build(self) -> dict[str, Any]:
        step = self.build_now()
        return summarize_build(step)

    def t_run_tests(self) -> dict[str, Any]:
        if not self.test_projects:
            return {"error": "no test project covers this unit"}
        out = []
        for tp in self.test_projects:
            run = self.test_now(tp)
            out.append(summarize_tests(tp, run))
        return {"runs": out}

    # ------------------------------------------------------------------ sandbox
    def build_now(self, project: str | None = None) -> StepResult:
        proj = self._mirror_rel(project or self.project)
        if self.restore_needed:
            r = self.sandbox.restore(self.tree, proj)
            self.log.builds.append({"step": "restore", "ok": r.ok, "seconds": r.seconds})
            if not r.ok:
                return r
            self.restore_needed = False
        b = self.sandbox.build(self.tree, proj)
        self.log.builds.append(
            {"step": "build", "ok": b.ok, "errors": len(b.errors), "seconds": b.seconds}
        )
        return b

    def test_now(self, project: str) -> TestRun:
        proj = self._mirror_rel(project)
        b = self.build_now(project)
        if not b.ok:
            return TestRun(b, ran=False)
        return self.sandbox.test(self.tree, proj)

    def _mirror_rel(self, repo_rel: str) -> str:
        return f"{self.repo_prefix}/{repo_rel}" if self.repo_prefix else repo_rel


def summarize_build(step: StepResult) -> dict[str, Any]:
    errs = step.errors
    out: dict[str, Any] = {
        "ok": step.ok,
        "step": step.step,
        "error_count": len(errs),
        "warning_count": len(step.warnings),
    }
    out["errors"] = [str(e) for e in errs[:MAX_ERRORS_SHOWN]]
    if len(errs) > MAX_ERRORS_SHOWN:
        out["errors"].append(f"... {len(errs) - MAX_ERRORS_SHOWN} more")
    if not step.ok and not errs:
        out["log_tail"] = redact(step.log[-3000:]).text
    if step.timed_out:
        out["timed_out"] = True
    return out


def summarize_tests(project: str, run: TestRun) -> dict[str, Any]:
    if not run.ran:
        return {"project": project, "ran": False, "build": summarize_build(run.step)}
    return {
        "project": project,
        "ran": True,
        "total": run.total,
        "passed": run.passed,
        "failed": run.failed,
        "skipped": run.skipped,
        "failures": [
            {"test": c.name, "message": redact(c.message).text}
            for c in run.cases
            if c.outcome == "Failed"
        ][:30],
    }
