"""The F2 agent's tools: the Mode A unit tools (read / search / write in scope / build),
plus `render`, which runs the render check and returns its failures."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from lma.gateway.redact import redact
from lma.migrate.tools import UnitTools
from lma.uiport.render import RenderResult

RenderFn = Callable[[], RenderResult]

_STR = {"type": "string"}
_INT = {"type": "integer"}
_BOOL = {"type": "boolean"}


@dataclass
class UiTools(UnitTools):
    render_fn: RenderFn | None = None
    renders: list[dict[str, Any]] = field(default_factory=list)

    def t_render(self) -> dict[str, Any]:
        if self.render_fn is None:
            return {"error": "the render check is off for this run"}
        b = self.build_now()
        if not b.ok:
            return {"ok": False, "error": "the project does not build: call build first"}
        r = self.render_fn()
        self.renders.append({"ok": r.ok, "pages": len(r.pages), "failures": len(r.failures())})
        out: dict[str, Any] = {
            "ok": r.ok,
            "pages": [{"url": p.url, "status": p.status, "view": p.view} for p in r.pages][:40],
            "failures": r.failures()[:30],
        }
        if not r.ok:
            out["log_tail"] = redact(r.log_tail[-2500:]).text
        return out


def ui_tool_specs(
    base: list[tuple[str, str, dict[str, Any], list[str]]],
) -> list[tuple[str, str, dict[str, Any], list[str]]]:
    """The Mode A tool specs without run_tests, plus render."""
    specs = [t for t in base if t[0] != "run_tests"]
    specs.append(
        (
            "render",
            "Build, run the app in Docker with stand-in data, request each page; returns "
            "HTTP status per page and failures (5xx, missing fields / links / buttons "
            "compared with the legacy view, assets not served).",
            {},
            [],
        )
    )
    return specs
