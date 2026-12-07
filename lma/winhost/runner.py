"""How host commands run: for real (subprocess, no shell), or recorded for a dry run.

Every gcloud / ssh / scp / tar command goes through a Runner, so a dry run prints exactly
what a real run would execute, and tests can script the answers.
"""

from __future__ import annotations

import shlex
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass
class Completed:
    argv: list[str]
    returncode: int
    stdout: str = ""
    stderr: str = ""
    seconds: float = 0.0

    @property
    def ok(self) -> bool:
        return self.returncode == 0


class Background(Protocol):
    def stop(self) -> None: ...

    def alive(self) -> bool: ...


class Runner(Protocol):
    dry: bool

    def run(self, argv: list[str], *, timeout: int = 600) -> Completed: ...

    def start(self, argv: list[str]) -> Background: ...


def show(argv: list[str]) -> str:
    return shlex.join(argv)


class _Proc:
    def __init__(self, p: subprocess.Popen[bytes]) -> None:
        self.p = p

    def stop(self) -> None:
        if self.p.poll() is None:
            self.p.terminate()
            try:
                self.p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.p.kill()

    def alive(self) -> bool:
        return self.p.poll() is None


class SubprocessRunner:
    dry = False

    def run(self, argv: list[str], *, timeout: int = 600) -> Completed:
        t0 = time.monotonic()
        try:
            out = subprocess.run(  # noqa: S603 - argv built by lma.winhost, no shell
                argv, capture_output=True, text=True, timeout=timeout, check=False,
                errors="replace",
            )  # fmt: skip
        except subprocess.TimeoutExpired:
            return Completed(argv, -1, "", f"timed out after {timeout}s", timeout)
        except FileNotFoundError as e:
            return Completed(argv, 127, "", str(e), 0.0)
        return Completed(argv, out.returncode, out.stdout, out.stderr,
                         round(time.monotonic() - t0, 1))  # fmt: skip

    def start(self, argv: list[str]) -> Background:
        p = subprocess.Popen(  # noqa: S603 - argv built by lma.winhost, no shell
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
        )
        return _Proc(p)


Answer = Callable[[list[str]], Completed | None]


@dataclass
class _Bg:
    argv: list[str]
    stopped: bool = False

    def stop(self) -> None:
        self.stopped = True

    def alive(self) -> bool:
        return not self.stopped


@dataclass
class RecordingRunner:
    """Executes nothing. Records every command; answers come from `answers` (first one
    that returns a result wins), else exit 0 with no output. `dry=True` for a dry run."""

    answers: list[Answer] = field(default_factory=list)
    dry: bool = True
    commands: list[list[str]] = field(default_factory=list)
    background: list[_Bg] = field(default_factory=list)

    def run(self, argv: list[str], *, timeout: int = 600) -> Completed:
        self.commands.append(list(argv))
        for a in self.answers:
            got = a(argv)
            if got is not None:
                return got
        return Completed(argv, 0)

    def start(self, argv: list[str]) -> Background:
        self.commands.append(list(argv))
        bg = _Bg(list(argv))
        self.background.append(bg)
        return bg

    def lines(self) -> list[str]:
        return [show(c) for c in self.commands]


DRY_IP = "203.0.113.10"  # TEST-NET-3 (RFC 5737): never a real host
DRY_OPERATOR = "198.51.100.7"  # TEST-NET-2


def dry_answers() -> list[Answer]:
    """Plausible answers so a dry run walks the whole lifecycle without a cloud."""
    from lma.winhost.scripts import BAKE_DONE, READY

    def keygen(argv: list[str]) -> Completed | None:
        if argv[:1] == ["ssh-keygen"]:
            f = Path(argv[argv.index("-f") + 1])
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("dry-run private key placeholder\n")
            f.with_suffix(".pub").write_text("ssh-ed25519 AAAA-dry-run-public-key lma-dry\n")
            return Completed(argv, 0)
        return None

    def unpack(argv: list[str]) -> Completed | None:
        # `tar -xzf pulled.tgz -C dir`: simulated job outputs (all exit 0), marked as such
        if argv[:2] == ["tar", "-xzf"]:
            out = Path(argv[argv.index("-C") + 1])
            out.mkdir(parents=True, exist_ok=True)
            for name, text in (("restore.rc", "0"), ("build.rc", "0"),
                               ("serve.status", "200"), ("DRY-RUN.txt", "simulated")):  # fmt: skip
                (out / name).write_text(text + "\n")
            return Completed(argv, 0)
        return None

    def gcloud(argv: list[str]) -> Completed | None:
        if argv[:1] == ["curl"]:
            return Completed(argv, 0, DRY_OPERATOR + "\n")
        if argv[:1] != ["gcloud"]:
            return None
        if "get-serial-port-output" in argv:
            return Completed(argv, 0, f"windows-startup-script-ps1: {READY}\n{BAKE_DONE}\n")
        if "describe" in argv and any("natIP" in a for a in argv):
            return Completed(argv, 0, DRY_IP + "\n")
        if "describe" in argv and any("status" in a for a in argv):
            return Completed(argv, 0, "TERMINATED\n")
        if "list" in argv:
            return Completed(argv, 0, "[]")
        return None

    return [keygen, unpack, gcloud]
