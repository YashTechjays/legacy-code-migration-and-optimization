"""The Windows host interface: one VM per run, driven over SSH.

Lifecycle: up (key, firewall, VM, wait for SSH) -> run / push / pull / tunnel -> down
(VM + disk + firewall + key deleted). `host_session` makes down() unconditional: it runs
on success, on an exception, on Ctrl-C and on SIGTERM. The VM also carries a server-side
maximum lifetime, and `cleanup` deletes any lma=run VM past it.
"""

from __future__ import annotations

import signal
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from types import FrameType
from typing import Any, Protocol


class HostError(RuntimeError):
    pass


@dataclass
class RemoteResult:
    name: str
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    seconds: float = 0.0

    @property
    def ok(self) -> bool:
        return self.exit_code == 0


@dataclass
class Session:
    run_id: str
    vm: str
    purpose: str
    work: Path  # local folder for this run: key, scripts, pulled outputs
    ip: str = ""
    key: Path | None = None
    firewall: list[str] = field(default_factory=list)
    created: bool = False
    image: str = ""
    labels: dict[str, str] = field(default_factory=dict)
    log: list[dict[str, Any]] = field(default_factory=list)


def save_session(s: Session) -> Path:
    """session.json in the run folder (names and paths only; the key stays a file there)."""
    import json

    s.work.mkdir(parents=True, exist_ok=True)
    p = s.work / "session.json"
    data = {k: (str(v) if isinstance(v, Path) else v) for k, v in s.__dict__.items()}
    p.write_text(json.dumps(data, indent=1))
    return p


def load_session(path: Path) -> Session:
    import json

    d = json.loads(path.read_text())
    d["work"] = Path(d["work"])
    d["key"] = Path(d["key"]) if d.get("key") else None
    return Session(**d)


@dataclass
class CleanupReport:
    deleted_vms: list[str] = field(default_factory=list)
    kept_vms: list[str] = field(default_factory=list)
    deleted_firewall: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


class Tunnel(Protocol):
    local_port: int

    def close(self) -> None: ...


class WindowsHost(Protocol):
    label: str  # e.g. "gcp:my-project/us-central1-a e2-standard-4"

    def plan(self, purpose: str) -> dict[str, Any]: ...

    def up(self, purpose: str) -> Session: ...

    def run(self, s: Session, script: str, *, name: str, timeout: int = 3600) -> RemoteResult: ...

    def push(self, s: Session, local: Path, remote: str) -> None: ...

    def pull(self, s: Session, remote: str, local: Path) -> Path: ...

    def tunnel(self, s: Session, remote_port: int, local_port: int) -> Tunnel: ...

    def down(self, s: Session) -> list[str]: ...

    def cleanup(self, *, all_runs: bool = False) -> CleanupReport: ...

    def bake_image(self) -> str: ...


@contextmanager
def sigterm_raises() -> Iterator[None]:
    """SIGTERM becomes SystemExit inside the block, so `finally` teardown runs (a plain
    SIGTERM would kill the process and leave the VM to the server-side deadline)."""
    previous: Any = None
    installed = False

    def _term(_sig: int, _frame: FrameType | None) -> None:
        raise SystemExit("terminated: deleting the Windows host")

    try:
        previous = signal.signal(signal.SIGTERM, _term)
        installed = True
    except ValueError:  # not the main thread: the caller's finally still runs
        pass
    try:
        yield
    finally:
        if installed:
            signal.signal(signal.SIGTERM, previous)


@contextmanager
def host_session(host: WindowsHost, purpose: str) -> Iterator[Session]:
    """A VM for the duration of the block, deleted afterwards whatever happens."""
    with sigterm_raises():
        s: Session | None = None
        failed = False
        try:
            s = host.up(purpose)
            yield s
        except BaseException:
            failed = True
            raise
        finally:
            problems = host.down(s) if s is not None else []
            if s is not None:
                s.log.append({"event": "down", "problems": problems})
            if problems and not failed:  # never hide the original error
                raise HostError("teardown incomplete: " + "; ".join(problems))
