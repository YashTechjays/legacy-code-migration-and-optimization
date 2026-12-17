"""Interchangeable worker backends behind one interface (see base.Worker)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from lma.agents.workers.base import (
    Worker,
    WorkerResult,
    WorkerTask,
    WorkerUnavailable,
)
from lma.config import Settings

BACKENDS = ("claude_sdk", "generic")


def make_worker(
    backend: str, settings: Settings, *, model: str | None = None, cwd: Path | None = None,
    without_tools: Sequence[str] = (),
) -> Worker:  # fmt: skip
    """Build a worker. `model` overrides the backend's default model. `without_tools` takes
    tools away from it (the weakened-agent eval); an unknown name is an error."""
    from lma.mcp_server.server import DEMO_TOOLS

    unknown = sorted(set(without_tools) - set(DEMO_TOOLS))
    if unknown:
        raise ValueError(f"unknown tools: {unknown}; the worker's tools are {list(DEMO_TOOLS)}")
    tools = tuple(t for t in DEMO_TOOLS if t not in without_tools)
    if backend == "claude_sdk":
        from lma.agents.workers.claude_sdk import ClaudeSDKWorker

        return ClaudeSDKWorker(settings, model=model, cwd=cwd, tools=tools)
    if backend == "generic":
        from lma.agents.workers.generic import GenericWorker

        name = model or settings.lma_generic_model
        if not name:
            raise WorkerUnavailable(
                "generic worker needs a model: --model provider:name or LMA_GENERIC_MODEL"
            )
        return GenericWorker(name, tools=tools)
    raise WorkerUnavailable(f"unknown worker backend {backend!r}; choose from {BACKENDS}")


__all__ = ["BACKENDS", "Worker", "WorkerResult", "WorkerTask", "WorkerUnavailable", "make_worker"]
