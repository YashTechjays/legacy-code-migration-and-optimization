"""Append-only JSONL run trace (runs/<timestamp>.jsonl) with an optional live printer."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class RunTrace:
    def __init__(self, runs_dir: Path, printer: Callable[[dict[str, Any]], None] | None) -> None:
        runs_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        self.path = runs_dir / f"{stamp}.jsonl"
        self.run_id = stamp
        self.printer = printer

    def emit(self, event: str, **data: Any) -> dict[str, Any]:
        rec = {"ts": datetime.now(UTC).isoformat(timespec="milliseconds"), "event": event, **data}
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, default=str) + "\n")
        if self.printer is not None:
            self.printer(rec)
        return rec
