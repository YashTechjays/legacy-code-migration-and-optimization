"""FakeHost: an in-memory Windows host for tests and wiring checks. Nothing leaves the
process. Scripted: results per job name, files that appear on `pull`, a step to fail at.
`alive` lists VMs that are up and not yet torn down (a leak if non-empty at the end)."""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lma.winhost.base import CleanupReport, HostError, RemoteResult, Session


@dataclass
class _FakeTunnel:
    local_port: int
    closed: bool = False

    def close(self) -> None:
        self.closed = True


@dataclass
class FakeHost:
    label: str = "fake:windows"
    results: dict[str, RemoteResult] = field(default_factory=dict)
    files: dict[str, dict[str, str]] = field(default_factory=dict)  # remote dir -> rel -> text
    fail_at: str | None = None  # up | run:<name> | push | pull | tunnel | down
    work_root: Path = Path("runs/winhost-fake")
    events: list[tuple[str, str]] = field(default_factory=list)
    alive: set[str] = field(default_factory=set)
    scripts: dict[str, str] = field(default_factory=dict)
    pushed: list[tuple[Path, str]] = field(default_factory=list)
    tunnels: list[_FakeTunnel] = field(default_factory=list)
    stale: list[str] = field(default_factory=list)  # VMs `cleanup` finds past expiry
    _n: itertools.count[int] = field(default_factory=lambda: itertools.count(1))

    def _maybe_fail(self, step: str) -> None:
        if self.fail_at == step:
            raise HostError(f"fake failure at {step}")

    def plan(self, purpose: str) -> dict[str, Any]:
        return {"host": self.label, "purpose": purpose, "commands": [], "cost": {}}

    def up(self, purpose: str) -> Session:
        n = next(self._n)
        s = Session(f"fake-{n}", f"lma-run-fake-{n}", purpose, self.work_root / f"fake-{n}",
                    ip="127.0.0.1", created=True)  # fmt: skip
        self.alive.add(s.vm)
        self.events.append(("up", s.vm))
        try:
            self._maybe_fail("up")
        except HostError:
            self.down(s)
            raise
        return s

    def run(self, s: Session, script: str, *, name: str, timeout: int = 3600) -> RemoteResult:
        self.events.append(("run", name))
        self.scripts[name] = script
        self._maybe_fail(f"run:{name}")
        return self.results.get(name, RemoteResult(name, 0))

    def push(self, s: Session, local: Path, remote: str) -> None:
        self.events.append(("push", remote))
        self._maybe_fail("push")
        self.pushed.append((local, remote))

    def pull(self, s: Session, remote: str, local: Path) -> Path:
        self.events.append(("pull", remote))
        self._maybe_fail("pull")
        local.mkdir(parents=True, exist_ok=True)
        for rel, text in self.files.get(remote, {}).items():
            p = local / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        return local

    def tunnel(self, s: Session, remote_port: int, local_port: int) -> _FakeTunnel:
        self.events.append(("tunnel", f"{local_port}->{remote_port}"))
        self._maybe_fail("tunnel")
        t = _FakeTunnel(local_port)
        self.tunnels.append(t)
        return t

    def down(self, s: Session) -> list[str]:
        self.events.append(("down", s.vm))
        self.alive.discard(s.vm)
        return ["fake teardown problem"] if self.fail_at == "down" else []

    def cleanup(self, *, all_runs: bool = False) -> CleanupReport:
        rep = CleanupReport(deleted_vms=list(self.stale))
        if all_runs:
            rep.deleted_vms += sorted(self.alive)
            self.alive.clear()
        self.stale.clear()
        return rep

    def bake_image(self) -> str:
        self.events.append(("bake", "lma-winhost-fake"))
        return "lma-winhost-fake"
