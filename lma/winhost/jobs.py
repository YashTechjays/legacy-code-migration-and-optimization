"""What runs on the Windows host, behind the WindowsHost interface:

  build        nuget restore + MSBuild of a .NET Framework solution (legacy rung 1)
  legacy tests the legacy test projects under vstest, one TRX each: the baseline that
               makes Mode A rung 2 "existing PROVEN tests" (they passed on .NET Framework)
  serve        the legacy web project under IIS on the VM, reached through an SSH tunnel
               and a loopback forwarder container (F2 rung 6, B2 recording)

Outputs are pulled back and parsed with the same parsers as the Linux sandbox
(MSBuild diagnostics, TRX). Nothing here decides a verdict on the remote side's word:
exit codes, logs and TRX files are read locally.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lma.migrate.sandbox import Diagnostic, TestCaseResult, parse_diagnostics, parse_trx
from lma.winhost.base import HostError, Session, WindowsHost, host_session
from lma.winhost.scripts import SITE_PORT, build_job, serve_job, tests_job, trx_name

REMOTE_SRC = "C:\\lma\\src"
REMOTE_OUT = "C:\\lma\\out"
_SRC_PREFIX = re.compile(r"C:[\\/]lma[\\/]src[\\/]", re.I)


def assembly_of(repo_root: Path, csproj: str) -> str:
    text = (repo_root / csproj).read_text(encoding="utf-8-sig", errors="replace")
    m = re.search(r"<AssemblyName>\s*([^<]+?)\s*<", text)
    return m.group(1) if m else Path(csproj).stem


def _rc(out: Path, name: str) -> int | None:
    p = out / f"{name}.rc"
    if not p.is_file():
        return None
    txt = p.read_text(encoding="utf-8-sig", errors="replace").strip()
    return int(txt) if re.fullmatch(r"-?\d+", txt) else None


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8-sig", errors="replace") if p.is_file() else ""


@dataclass
class NetfxBuild:
    ok: bool
    host: str
    restore_rc: int | None = None
    build_rc: int | None = None
    errors: list[Diagnostic] = field(default_factory=list)
    warnings: int = 0
    log_tail: str = ""
    seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "host": self.host, "restore_rc": self.restore_rc,
                "build_rc": self.build_rc, "errors": [str(e) for e in self.errors[:50]],
                "warnings": self.warnings, "log_tail": self.log_tail[-3000:],
                "seconds": self.seconds}  # fmt: skip


def build(host: WindowsHost, s: Session, repo_root: Path, solution: str) -> NetfxBuild:
    """Push the legacy checkout, restore + build on the VM, read the results here."""
    host.push(s, repo_root, REMOTE_SRC)
    r = host.run(s, build_job(solution), name="build")
    out = host.pull(s, REMOTE_OUT, s.work / "out")
    log = _SRC_PREFIX.sub("", _read(out / "build.log"))
    errors, warnings = parse_diagnostics(log, Path("/nonexistent"))
    restore_rc, build_rc = _rc(out, "restore"), _rc(out, "build")
    ok = build_rc == 0 and not errors
    tail = log[-3000:] or (r.stdout + r.stderr)[-3000:]
    return NetfxBuild(ok, host.label, restore_rc, build_rc, errors, len(warnings), tail,
                      r.seconds)  # fmt: skip


@dataclass
class LegacyTests:
    build: NetfxBuild
    runs: dict[str, list[TestCaseResult]] = field(default_factory=dict)
    missing: dict[str, str] = field(default_factory=dict)  # project -> why no result

    @property
    def ran(self) -> bool:
        return bool(self.runs)

    def summary(self, name: str) -> dict[str, Any]:
        cases = self.runs.get(name)
        if cases is None:
            return {"ran": False, "reason": self.missing.get(name, "not run")}
        return {"ran": True, "host": self.build.host, "total": len(cases),
                "passed": sum(c.outcome == "Passed" for c in cases),
                "failed": sum(c.outcome == "Failed" for c in cases)}  # fmt: skip

    def as_dict(self) -> dict[str, Any]:
        return {"build": self.build.as_dict(),
                "projects": {n: self.summary(n) for n in sorted({*self.runs, *self.missing})},
                "cases": {n: [c.__dict__ for c in cs][:500]
                          for n, cs in self.runs.items()}}  # fmt: skip


def run_legacy_tests(
    host: WindowsHost, repo_root: Path, solution: str, tests: dict[str, tuple[str, str]]
) -> LegacyTests:
    """Build the legacy solution and run each test project (name -> (folder, assembly))
    on one VM, deleted afterwards."""
    with host_session(host, "legacy-tests") as s:
        b = build(host, s, repo_root, solution)
        res = LegacyTests(b)
        if not b.ok:
            res.missing = dict.fromkeys(tests, "the legacy solution did not build on the host")
            return res
        host.run(s, tests_job(tests), name="tests")
        out = host.pull(s, REMOTE_OUT, s.work / "out")
        for name in tests:
            safe = trx_name(name)
            rc = _rc(out, f"test-{safe}")
            trx = out / "trx" / f"{safe}.trx"
            if rc == 404:
                res.missing[name] = "test assembly not found in the build output"
            elif not trx.is_file():
                res.missing[name] = f"no TRX written (vstest exit {rc})"
            else:
                res.runs[name] = parse_trx(trx)
        return res


def compare_baseline(
    legacy: list[TestCaseResult], migrated: list[TestCaseResult]
) -> dict[str, Any]:
    """Every test that passed on .NET Framework must pass, by name, on the migrated build.
    Tests that already failed on legacy are listed, not counted against the port."""
    now = {c.name: c.outcome for c in migrated}
    proven = [c.name for c in legacy if c.outcome == "Passed"]
    lost = [n for n in proven if n not in now]
    broken = [n for n in proven if n in now and now[n] != "Passed"]
    return {"proven": len(proven), "still_pass": len(proven) - len(lost) - len(broken),
            "missing": lost[:50], "now_failing": broken[:50],
            "failed_on_legacy": [c.name for c in legacy if c.outcome == "Failed"][:50],
            "ok": bool(proven) and not lost and not broken}  # fmt: skip


@dataclass
class ServedApp:
    local_port: int  # the SSH tunnel's port on this machine (127.0.0.1)
    build: NetfxBuild
    session: Session
    status: str = ""


@contextmanager
def served_legacy_app(
    host: WindowsHost,
    repo_root: Path,
    solution: str,
    project_dir: str,
    settings: dict[str, str],
    local_port: int,
    purpose: str = "serve",
) -> Iterator[ServedApp]:
    """The legacy web project built and served under IIS on the VM, reachable on this
    machine at 127.0.0.1:<local_port> for the duration of the block."""
    with host_session(host, purpose) as s:
        b = build(host, s, repo_root, solution)
        if not b.ok:
            raise HostError("the legacy solution did not build on the Windows host: "
                            + "; ".join(str(e) for e in b.errors[:3]))  # fmt: skip
        r = host.run(s, serve_job(project_dir, settings), name="serve")
        out = host.pull(s, REMOTE_OUT, s.work / "out")
        status = _read(out / "serve.status").strip()
        if not r.ok:
            raise HostError(f"the legacy app did not serve under IIS (status {status or '?'})")
        t = host.tunnel(s, SITE_PORT, local_port)
        try:
            yield ServedApp(local_port, b, s, status)
        finally:
            t.close()
