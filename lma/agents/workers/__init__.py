"""Interchangeable worker backends behind one interface (see base.Worker)."""

from __future__ import annotations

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
    backend: str, settings: Settings, *, model: str | None = None, cwd: Path | None = None
) -> Worker:
    """Build a worker. `model` overrides the backend's default model."""
    if backend == "claude_sdk":
        from lma.agents.workers.claude_sdk import ClaudeSDKWorker

        return ClaudeSDKWorker(settings, model=model, cwd=cwd)
    if backend == "generic":
        from lma.agents.workers.generic import GenericWorker

        name = model or settings.lma_generic_model
        if not name:
            raise WorkerUnavailable(
                "generic worker needs a model: --model provider:name or LMA_GENERIC_MODEL"
            )
        return GenericWorker(name)
    raise WorkerUnavailable(f"unknown worker backend {backend!r}; choose from {BACKENDS}")


__all__ = ["BACKENDS", "Worker", "WorkerResult", "WorkerTask", "WorkerUnavailable", "make_worker"]
