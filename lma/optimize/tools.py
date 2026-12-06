"""Tools for the SQL rewrite agent: read the legacy SQL objects and the analysis, write a
candidate script, check it on a small sandbox. Nothing here reaches a real database."""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from lma.gateway.injection import annotate
from lma.gateway.redact import redact

# statements a rewrite may contain at the top level (bodies of procedures are free)
_FORBIDDEN = re.compile(
    r"^\s*(?:INSERT|UPDATE|DELETE|TRUNCATE|ALTER\s+TABLE|DROP\s+TABLE|CREATE\s+(?:UNIQUE\s+)?"
    r"INDEX|DROP\s+INDEX|GRANT|REVOKE|CREATE\s+TABLE|RENAME)\b",
    re.I | re.M,
)


class ToolError(ValueError):
    pass


def top_level(sql: str) -> str:
    """The script without procedure / function bodies (BEGIN ... END)."""
    return re.sub(r"(?is)\bBEGIN\b.*\bEND\b", "", sql)


@dataclass
class OptTools:
    objects: dict[str, str]  # name -> legacy SQL text
    analysis: dict[str, Any]
    check_fn: Callable[[str], dict[str, Any]]
    candidate: str = ""
    calls: list[dict[str, Any]] = field(default_factory=list)
    on_call: Callable[[dict[str, Any]], None] | None = None

    def call(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        t0 = time.perf_counter()
        fn = getattr(self, f"t_{tool}", None)
        try:
            res: dict[str, Any] = fn(**args) if fn else {"error": f"unknown tool {tool}"}
        except ToolError as e:
            res = {"error": str(e)}
        except TypeError as e:
            res = {"error": f"bad arguments: {e}"}
        c = {
            "tool": tool,
            "args": {
                k: v if len(str(v)) < 200 else f"<{len(str(v))} chars>" for k, v in args.items()
            },
            "ms": round((time.perf_counter() - t0) * 1000, 1),
            "error": res.get("error"),
        }
        self.calls.append(c)
        if self.on_call:
            self.on_call(c)
        return res

    def t_read_analysis(self) -> dict[str, Any]:
        return {"analysis": self.analysis}

    def t_read_object(self, name: str) -> dict[str, Any]:
        if name not in self.objects:
            raise ToolError(f"unknown object {name!r}; objects: {', '.join(self.objects)}")
        raw = self.objects[name]
        sql, suspect = annotate(raw, redact(raw).text)
        out = {"name": name, "sql": sql}
        return out | ({"untrusted_instruction_lines": suspect} if suspect else {})

    def t_write_candidate(self, sql: str) -> dict[str, Any]:
        bad = _FORBIDDEN.search(top_level(sql))
        if bad:
            raise ToolError(
                f"not allowed in a rewrite: {bad.group(0).strip()!r} (no data, table or index "
                "changes; indexes are evaluated separately)"
            )
        if "[REDACTED:" in sql:
            raise ToolError("never write [REDACTED:...] markers")
        missing = [n for n in self.objects if not re.search(rf"\b{re.escape(n)}\b", sql)]
        if len(missing) == len(self.objects):
            raise ToolError("the script must redefine an object of the chain, same name")
        self.candidate = sql
        return {"bytes": len(sql)}

    def t_check(self) -> dict[str, Any]:
        if not self.candidate:
            raise ToolError("write_candidate first")
        return self.check_fn(self.candidate)


TOOL_SPECS: list[tuple[str, str, dict[str, Any], list[str]]] = [
    (
        "read_analysis",
        "The report analysis: dependency chain, SQL smells with lines, query "
        "stats, the probes the check runs, and the sandbox data volume.",
        {},
        [],
    ),
    (
        "read_object",
        "The legacy SQL of one object in the chain (procedure or view).",
        {"name": {"type": "string"}},
        ["name"],
    ),
    (
        "write_candidate",
        "Set the candidate script (replaces any earlier one).",
        {"sql": {"type": "string"}},
        ["sql"],
    ),
    (
        "check",
        "Run the legacy SQL and the candidate on a fresh sandbox copy (synthetic data, "
        "NOW() frozen) for every probe: result differences and timings.",
        {},
        [],
    ),
]
