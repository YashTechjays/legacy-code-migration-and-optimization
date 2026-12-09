"""Build and test sandbox for .NET 10 targets: `mcr.microsoft.com/dotnet/sdk:10.0` in Docker.

- restore: the only step with network (NuGet feed), into a shared package-cache volume.
- build / test: `--network none`, the worktree mounted read-write (bin/obj), the package
  cache read-only, memory / CPU / process limits, a timeout.
- The image is never pulled implicitly (`--pull never`); `make sdk` pulls it once.

Output is parsed into structured diagnostics (file, line, code, message) and test results
(from a TRX file), with paths made repo-relative. Raw logs are kept for the evidence report.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

SDK_IMAGE = "mcr.microsoft.com/dotnet/sdk:10.0"
CACHE_VOLUME = "lma-nuget-cache"
MOUNT = "/w"
LIMITS = ["--memory", "4g", "--cpus", "2", "--pids-limit", "1024"]
ENV = [
    "-e",
    "DOTNET_CLI_TELEMETRY_OPTOUT=1",
    "-e",
    "DOTNET_NOLOGO=1",
    "-e",
    "DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1",
    "-e",
    "NUGET_PACKAGES=/nuget",
    "-e",
    "MSBUILDDISABLENODEREUSE=1",
]
_DIAG = re.compile(
    r"^\s*(?P<file>[^\s(][^(]*?)\((?P<line>\d+),(?P<col>\d+)(?:,\d+,\d+)?\): "
    r"(?P<sev>error|warning) (?P<code>[A-Z]+\d+): (?P<msg>.*?)(?: \[(?P<proj>[^\]]+)\])?\s*$"
)
_DIAG_NOFILE = re.compile(
    r"^\s*(?P<file>[^:]+?)\s*: (?P<sev>error|warning) (?P<code>[A-Z]+\d+): (?P<msg>.*?)"
    r"(?: \[(?P<proj>[^\]]+)\])?\s*$"
)
TRX_NS = "{http://microsoft.com/schemas/VisualStudio/TeamTest/2010}"


class SandboxUnavailable(RuntimeError):
    pass


@dataclass
class Diagnostic:
    file: str
    line: int
    col: int
    severity: str
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.file}({self.line},{self.col}): {self.severity} {self.code}: {self.message}"


@dataclass
class StepResult:
    step: str
    ok: bool
    exit_code: int
    seconds: float
    errors: list[Diagnostic] = field(default_factory=list)
    warnings: list[Diagnostic] = field(default_factory=list)
    log: str = ""
    timed_out: bool = False

    def as_dict(self, log_chars: int = 4000) -> dict[str, Any]:
        d = asdict(self)
        d["log"] = self.log[-log_chars:]
        return d


@dataclass
class TestCaseResult:
    __test__ = False  # not a pytest class
    name: str
    outcome: str  # Passed | Failed | NotExecuted
    message: str = ""
    cls: str = ""  # the test class (full name), when the TRX gives it

    @property
    def qualified(self) -> str:
        if not self.cls or self.name.startswith(self.cls + "."):
            return self.name
        return f"{self.cls}.{self.name}"


@dataclass
class TestRun:
    __test__ = False
    step: StepResult
    ran: bool
    total: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    cases: list[TestCaseResult] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {**asdict(self), "step": self.step.as_dict()}


def parse_diagnostics(log: str, tree: Path) -> tuple[list[Diagnostic], list[Diagnostic]]:
    """MSBuild output -> (errors, warnings), de-duplicated, paths relative to the tree."""
    seen: set[tuple[str, int, int, str, str]] = set()
    errors: list[Diagnostic] = []
    warnings: list[Diagnostic] = []
    for raw in log.splitlines():
        m = _DIAG.match(raw)
        line = col = 0
        if m:
            line, col = int(m.group("line")), int(m.group("col"))
        else:
            m = _DIAG_NOFILE.match(raw)
            if not m:
                continue
        f = _rel(m.group("file").strip(), tree)
        key = (f, line, col, m.group("code"), m.group("msg"))
        if key in seen:
            continue
        seen.add(key)
        d = Diagnostic(f, line, col, m.group("sev"), m.group("code"), m.group("msg").strip())
        (errors if d.severity == "error" else warnings).append(d)
    return errors, warnings


def _rel(path: str, tree: Path) -> str:
    p = path.replace("\\", "/")
    for prefix in (f"{MOUNT}/", str(tree).rstrip("/") + "/"):
        if p.startswith(prefix):
            return p[len(prefix) :]
    return p


def parse_trx(path: Path) -> list[TestCaseResult]:
    root = ET.parse(path).getroot()  # noqa: S314 - written by our own test run
    classes: dict[str, str] = {}
    for d in root.iter(f"{TRX_NS}UnitTest"):
        method = d.find(f"{TRX_NS}TestMethod")
        if method is not None and d.get("id"):
            # old adapters write "Namespace.Class, Assembly, Version=..."
            classes[d.get("id", "")] = (method.get("className") or "").split(",")[0].strip()
    out = []
    for r in root.iter(f"{TRX_NS}UnitTestResult"):
        msg = ""
        for m in r.iter(f"{TRX_NS}Message"):
            msg = (m.text or "").strip()
            break
        out.append(TestCaseResult(r.get("testName", "?"), r.get("outcome", "?"), msg[:500],
                                  classes.get(r.get("testId", ""), "")))  # fmt: skip
    return sorted(out, key=lambda c: (c.name, c.cls))


class DotnetSandbox:
    def __init__(
        self, image: str = SDK_IMAGE, timeout_s: int = 900, name_prefix: str | None = None
    ) -> None:
        self.image = image
        self.timeout_s = timeout_s
        # containers are anonymous unless a prefix is given (then <prefix>-<random>)
        self.name_prefix = name_prefix

    def available(self) -> str | None:
        """None if usable, else why not."""
        if shutil.which("docker") is None:
            return "docker not found"
        out = subprocess.run(  # noqa: S603
            ["docker", "image", "inspect", self.image],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if out.returncode != 0:
            return f"image {self.image} not present: run `make sdk` (docker pull)"
        return None

    def _argv(self, tree: Path, network: bool, cache_ro: bool, cmd: list[str]) -> list[str]:
        cache = f"{CACHE_VOLUME}:/nuget" + (":ro" if cache_ro else "")
        return [
            "docker",
            "run",
            "--rm",
            *(
                ["--name", f"{self.name_prefix}-{uuid.uuid4().hex[:10]}"]
                if self.name_prefix
                else []
            ),
            "--pull",
            "never",
            *LIMITS,
            *ENV,
            *(["--network", "none"] if not network else []),
            "-v",
            f"{tree.resolve()}:{MOUNT}",
            "-v",
            cache,
            "-w",
            MOUNT,
            self.image,
            *cmd,
        ]

    def _run(
        self, step: str, tree: Path, cmd: list[str], *, network: bool = False, cache_ro: bool = True
    ) -> StepResult:
        t0 = time.monotonic()
        try:
            out = subprocess.run(  # noqa: S603 - fixed docker argv, no shell
                self._argv(tree, network, cache_ro, cmd),
                capture_output=True,
                text=True,
                timeout=self.timeout_s,
                check=False,
            )
        except subprocess.TimeoutExpired as e:
            log = (
                (e.stdout or b"").decode(errors="replace")
                if isinstance(e.stdout, bytes)
                else (e.stdout or "")
            )
            return StepResult(
                step, False, -1, round(time.monotonic() - t0, 1), log=log, timed_out=True
            )
        log = out.stdout + ("\n" + out.stderr if out.stderr else "")
        errors, warnings = parse_diagnostics(log, tree)
        return StepResult(
            step,
            out.returncode == 0,
            out.returncode,
            round(time.monotonic() - t0, 1),
            errors,
            warnings,
            log,
        )

    def restore(self, tree: Path, project: str) -> StepResult:
        return self._run(
            "restore", tree, ["dotnet", "restore", project, "-nologo"], network=True, cache_ro=False
        )

    def build(self, tree: Path, project: str) -> StepResult:
        return self._run(
            "build",
            tree,
            [
                "dotnet",
                "build",
                project,
                "--no-restore",
                "-nologo",
                "-clp:NoSummary",
                "-v",
                "q",
                "-p:TreatWarningsAsErrors=false",
            ],
        )

    def test(self, tree: Path, project: str, results_dir: str = ".lma/test") -> TestRun:
        trx = f"{results_dir}/results.trx"
        local = tree / trx
        if local.exists():
            local.unlink()
        step = self._run(
            "test",
            tree,
            [
                "dotnet",
                "test",
                project,
                "--no-restore",
                "-nologo",
                "--logger",
                "trx;LogFileName=results.trx",
                "--results-directory",
                f"{MOUNT}/{results_dir}",
            ],
        )
        if not local.is_file():
            return TestRun(step, ran=False)
        cases = parse_trx(local)
        run = TestRun(step, ran=True, cases=cases, total=len(cases))
        run.passed = sum(c.outcome == "Passed" for c in cases)
        run.failed = sum(c.outcome == "Failed" for c in cases)
        run.skipped = run.total - run.passed - run.failed
        return run
