"""What runs on the Windows host, behind the WindowsHost interface:

  build        nuget restore + MSBuild of a .NET Framework solution (legacy rung 1)
  legacy tests the legacy test projects under vstest, one TRX each: the baseline that
               makes Mode A rung 2 "existing PROVEN tests" (they passed on .NET Framework)
  serve        the legacy web project under IIS on the VM, reached through an SSH tunnel
               and a loopback forwarder container (F2 rung 6, B2 recording); with
               `database`, against SQL Server on the VM (snapshots: tables, rows, checksums)

Outputs are pulled back and parsed with the same parsers as the Linux sandbox
(MSBuild diagnostics, TRX). Nothing here decides a verdict on the remote side's word:
exit codes, logs and TRX files are read locally.
"""

from __future__ import annotations

import json
import re
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lma.adapters.dotnet.projects import parse_project, parse_solution, repo_index
from lma.migrate.sandbox import Diagnostic, TestCaseResult, parse_diagnostics, parse_trx
from lma.winhost.base import HostError, Session, Tunnel, WindowsHost, host_session
from lma.winhost.scripts import (
    ADAPTER_MISSING_RC,
    SITE_PORT,
    SQL_PORT,
    build_job,
    db_snapshot_job,
    serve_job,
    sql_login_job,
    tests_job,
    trx_name,
)
from lma.winhost.testadapters import Adapter, adapter_for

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
    txt = _read(p).strip()
    return int(txt) if re.fullmatch(r"-?\d+", txt) else None


def _read(p: Path) -> str:
    """Text of a file written on the host. Windows PowerShell writes UTF-16 by default."""
    if not p.is_file():
        return ""
    raw = p.read_bytes()
    enc = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    return raw.decode(enc, errors="replace")


@dataclass
class BuildPlan:
    """What the host builds, read from the checkout (no model, nothing guessed).

    The host has .NET Framework tooling only. A solution that also lists SDK-style projects
    cannot be built as a whole there, so its legacy projects are built one by one and the
    SDK-style ones are reported as skipped. A legacy project with PackageReference items
    needs an MSBuild restore on top of `nuget restore`."""

    targets: list[str] = field(default_factory=list)  # empty = the solution itself
    package_restore: dict[str, bool] = field(default_factory=dict)  # project -> force style
    skipped: list[str] = field(default_factory=list)  # SDK-style projects, not built here
    no_configurations: bool = False  # the .sln lists no configurations: projects built singly


def build_plan(repo_root: Path, solution: str) -> BuildPlan:
    plan = BuildPlan()
    try:
        index = repo_index(repo_root)
        paths = parse_solution(repo_root, solution, index)
    except ValueError:
        return plan  # no readable solution here: MSBuild reports that itself
    legacy: list[str] = []
    for path in paths:
        info = parse_project(repo_root, path, index)
        if info.sdk_style:
            plan.skipped.append(path)
            continue
        legacy.append(path)
        if any(p.via == "PackageReference" for p in info.packages):
            beside = (repo_root / path).parent / "packages.config"
            plan.package_restore[path] = beside.is_file()
    sln = _read(repo_root / solution)
    # MSBuild builds nothing (exit code 0) from a solution without project configurations
    plan.no_configurations = "GlobalSection(ProjectConfigurationPlatforms)" not in sln
    if plan.skipped or plan.no_configurations:
        plan.targets = legacy
    return plan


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
    outputs: list[str] = field(default_factory=list)  # assemblies this build wrote
    msbuild: str = ""
    plan: BuildPlan = field(default_factory=BuildPlan)

    @property
    def why(self) -> str:
        """One line on why the build does not count (empty when it does)."""
        if self.ok:
            return ""
        if self.errors:
            return "; ".join(str(e) for e in self.errors[:3])
        if self.build_rc != 0:
            return f"MSBuild exit code {self.build_rc}"
        if self.restore_rc != 0:
            return f"package restore exit code {self.restore_rc}"
        return "MSBuild exit code 0 but the build wrote no assemblies"

    def as_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "why": self.why, "host": self.host, "restore_rc": self.restore_rc,
                "build_rc": self.build_rc, "errors": [str(e) for e in self.errors[:50]],
                "warnings": self.warnings, "outputs": self.outputs[:200],
                "msbuild": self.msbuild,
                "built_projects": self.plan.targets or "solution",
                "package_restore": self.plan.package_restore,
                "skipped_sdk_projects": self.plan.skipped,
                "solution_without_configurations": self.plan.no_configurations,
                "log_tail": self.log_tail[-3000:],
                "seconds": self.seconds}  # fmt: skip


def build(host: WindowsHost, s: Session, repo_root: Path, solution: str) -> NetfxBuild:
    """Push the legacy checkout, restore + build on the VM, read the results here."""
    plan = build_plan(repo_root, solution)
    host.push(s, repo_root, REMOTE_SRC)
    job = build_job(solution, targets=plan.targets, package_restore=plan.package_restore)
    r = host.run(s, job, name="build")
    out = host.pull(s, REMOTE_OUT, s.work / "out")
    log = _SRC_PREFIX.sub("", _read(out / "build.log"))
    errors, warnings = parse_diagnostics(log, Path("/nonexistent"))
    restore_rc, build_rc = _rc(out, "restore"), _rc(out, "build")
    outputs = [
        _SRC_PREFIX.sub("", ln.strip()).replace("\\", "/")
        for ln in _read(out / "build.outputs").splitlines()
        if ln.strip()
    ]
    # exit code 0 alone is not a build: it only counts with assemblies written by this run
    ok = build_rc == 0 and restore_rc == 0 and not errors and bool(outputs)
    tail = log[-3000:] or (r.stdout + r.stderr)[-3000:]
    return NetfxBuild(ok, host.label, restore_rc, build_rc, errors, len(warnings), tail,
                      r.seconds, outputs, _read(out / "msbuild.version").strip(), plan)  # fmt: skip


@dataclass
class LegacyTests:
    build: NetfxBuild
    runs: dict[str, list[TestCaseResult]] = field(default_factory=dict)
    missing: dict[str, str] = field(default_factory=dict)  # project -> why no result
    adapters: dict[str, Adapter] = field(default_factory=dict)
    logs: dict[str, str] = field(default_factory=dict)  # project -> end of the vstest log

    @property
    def ran(self) -> bool:
        return bool(self.runs)

    def summary(self, name: str) -> dict[str, Any]:
        cases = self.runs.get(name)
        if cases is None:
            return {"ran": False, "reason": self.missing.get(name, "not run")}
        return {"ran": True, "host": self.build.host, "total": len(cases),
                "passed": sum(c.outcome == "Passed" for c in cases),
                "failed": sum(c.outcome == "Failed" for c in cases),
                "not_run": sum(c.outcome not in ("Passed", "Failed") for c in cases)}  # fmt: skip

    def as_dict(self) -> dict[str, Any]:
        return {"build": self.build.as_dict(),
                "projects": {n: self.summary(n) for n in sorted({*self.runs, *self.missing})},
                "adapters": {n: a.as_dict() for n, a in sorted(self.adapters.items())},
                "log_tails": {n: t[-1500:] for n, t in sorted(self.logs.items())},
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
        res.adapters = {n: adapter_for(repo_root, folder) for n, (folder, _) in tests.items()}
        runnable = {n: t for n, t in tests.items() if res.adapters[n].runnable}
        res.missing = {n: a.note for n, a in res.adapters.items() if not a.runnable}
        if not runnable:
            return res
        install = {n: a.install for n, a in res.adapters.items() if a.install and a.runnable}
        host.run(s, tests_job(runnable, install), name="tests")
        out = host.pull(s, REMOTE_OUT, s.work / "out")
        for name in runnable:
            safe = trx_name(name)
            rc = _rc(out, f"test-{safe}")
            trx = out / "trx" / f"{safe}.trx"
            res.logs[name] = _SRC_PREFIX.sub("", _read(out / f"test-{safe}.log"))[-1500:]
            if rc == 404:
                res.missing[name] = "test assembly not found in the build output"
            elif rc == ADAPTER_MISSING_RC:
                res.missing[name] = ("no .NET Framework test adapter in the installed package "
                                     f"({res.adapters[name].note})")  # fmt: skip
            elif not trx.is_file():
                res.missing[name] = f"no TRX written (vstest exit {rc})"
            else:
                cases = parse_trx(trx)
                if cases:
                    res.runs[name] = cases
                else:
                    res.missing[name] = f"vstest found no tests (exit {rc})"
        return res


_NUM_SUFFIX = re.compile(r"(?<=[\d.])(?:[mMdDfF]|[uU]?[lL]|[lL][uU])(?=[,)\s])")


def _loose(key: str) -> str:
    """A parameterised test's name without numeric type suffixes: NUnit 2 prints a decimal
    argument as 2.5m, NUnit 3 prints the attribute's literal, 2.5d (measured 9 Dec 2026)."""
    head, sep, args = key.partition("(")
    return head + sep + _NUM_SUFFIX.sub("", args) if sep else key


def compare_baseline(
    legacy: list[TestCaseResult], migrated: list[TestCaseResult]
) -> dict[str, Any]:
    """Every test that passed on .NET Framework must pass, by name, on the migrated build.
    Tests that already failed on legacy are listed, not counted against the port.

    A parameterised case whose argument text changed with the test framework version is
    matched in two further steps, each counted in the result: the same name without numeric
    type suffixes; then per test method, only when it has the same number of cases on both
    sides (all of them must pass). Anything else is missing."""
    # by class + test name when both runs give the class (two classes may share a test name)
    by_class = bool(legacy) and all(c.cls for c in [*legacy, *migrated])

    def key(c: TestCaseResult) -> str:
        return c.qualified if by_class else c.name

    now = {key(c): c.outcome for c in migrated}
    proven = [key(c) for c in legacy if c.outcome == "Passed"]
    legacy_keys = {key(c) for c in legacy}
    spare = {k: o for k, o in now.items() if k not in legacy_keys}  # not matched exactly
    loose: dict[str, list[str]] = {}
    for k in spare:
        loose.setdefault(_loose(k), []).append(k)
    lost, broken, by_suffix, by_method = [], [], 0, 0
    for n in proven:
        if n in now:
            if now[n] != "Passed":
                broken.append(n)
            continue
        hits = loose.get(_loose(n), [])
        if len(hits) == 1 and "(" in n:
            by_suffix += 1
            if spare[hits[0]] != "Passed":
                broken.append(n)
            continue
        method = n.partition("(")[0]
        theirs = [o for k, o in spare.items() if "(" in k and k.partition("(")[0] == method]
        ours = [k for k in legacy_keys if "(" in k and k.partition("(")[0] == method]
        if "(" in n and theirs and len(theirs) == len(ours) and not any(k in now for k in ours):
            by_method += 1
            if any(o != "Passed" for o in theirs):
                broken.append(n)
            continue
        lost.append(n)
    return {"proven": len(proven), "still_pass": len(proven) - len(lost) - len(broken),
            "missing": lost[:50], "now_failing": broken[:50],
            "failed_on_legacy": [key(c) for c in legacy if c.outcome == "Failed"][:50],
            "matched_by": "class and test name" if by_class else "test name",
            "matched_without_numeric_suffix": by_suffix,
            "matched_by_method_and_case_count": by_method,
            "ok": bool(proven) and not lost and not broken}  # fmt: skip


@dataclass
class ServedApp:
    local_port: int  # the SSH tunnel's port on this machine (127.0.0.1)
    build: NetfxBuild
    session: Session
    status: str = ""
    machine: str = ""  # the VM's computer name, as the app prints it
    host: WindowsHost | None = None
    # connection string name -> database on the VM's SQL Server (with database=True)
    databases: dict[str, str] = field(default_factory=dict)
    db_notes: list[str] = field(default_factory=list)

    def db_snapshot(self, name: str = "db") -> dict[str, Any]:
        """Tables, row counts and checksums of the app's databases, read on the VM."""
        if self.host is None or not self.databases:
            return {}
        return db_snapshot(self.host, self.session, sorted(set(self.databases.values())), name)


def db_snapshot(
    host: WindowsHost, s: Session, databases: list[str], name: str = "db"
) -> dict[str, Any]:
    r = host.run(s, db_snapshot_job(databases, name), name=f"snapshot-{name}")
    out = host.pull(s, REMOTE_OUT, s.work / "out")
    text = _read(out / f"{name}.snapshot.json").strip()
    if not r.ok or not text:
        if host_is_dry(host):
            return {}
        raise HostError(f"database snapshot failed on the Windows host: {r.stderr[-300:]}")
    data: dict[str, Any] = json.loads(text)
    return data


SQL_LOGIN = "lma_run"


@dataclass
class SqlAccess:
    """The served app's database, reachable on this machine through a tunnel with a SQL
    login made for this run (db_owner on that database only)."""

    database: str
    user: str
    password: str = field(repr=False)
    local_port: int = 0
    tunnel: Tunnel | None = None

    def close(self) -> None:
        if self.tunnel is not None:
            self.tunnel.close()


def sql_access(app: ServedApp, local_port: int) -> SqlAccess:
    """Create the run's SQL login on the VM and open the tunnel to SQL Server. The app
    must have exactly one SQL Server database, and it must exist (the app's first page
    creates it for EF code-first apps)."""
    if app.host is None:
        raise HostError("no Windows host behind this app")
    dbs = sorted(set(app.databases.values()))
    if len(dbs) != 1:
        raise HostError("recording needs exactly one SQL Server database in the app's "
                        f"connection strings (found: {', '.join(dbs) or 'none'})")  # fmt: skip
    host, s = app.host, app.session
    password = secrets.token_hex(24)
    try:
        r = host.run(s, sql_login_job(dbs, SQL_LOGIN, password), name="sql-login")
    finally:  # the script holds the password: no copy stays in the run folder
        (s.work / "scripts" / "sql-login.ps1").unlink(missing_ok=True)
    if not r.ok:
        out = host.pull(s, REMOTE_OUT, s.work / "out")
        missing = _read(out / "sql.login").strip()
        why = (f"database {missing} does not exist after the app's first page" if missing
               else (r.stderr.strip().splitlines() or ["no error text"])[0][:300])  # fmt: skip
        raise HostError(f"no SQL login on the Windows host: {why.replace(password, '[REDACTED]')}")
    return SqlAccess(dbs[0], SQL_LOGIN, password, local_port,
                     host.tunnel(s, SQL_PORT, local_port))  # fmt: skip


def host_is_dry(host: WindowsHost) -> bool:
    return bool(getattr(getattr(host, "runner", None), "dry", False))


def changed_tables(before: dict[str, Any], after: dict[str, Any]) -> dict[str, list[str]]:
    """Per database, the tables whose row count or checksum differs between two snapshots
    (added and removed tables included)."""
    out: dict[str, list[str]] = {}
    for db in sorted(set(before) | set(after)):
        b = (before.get(db) or {}).get("tables") or {}
        a = (after.get(db) or {}).get("tables") or {}
        diff = sorted(t for t in set(a) | set(b) if a.get(t) != b.get(t))
        if diff:
            out[db] = diff
    return out


@contextmanager
def served_legacy_app(
    host: WindowsHost,
    repo_root: Path,
    solution: str,
    project_dir: str,
    settings: dict[str, str],
    local_port: int,
    purpose: str = "serve",
    site_port: int = SITE_PORT,
    database: bool = False,
) -> Iterator[ServedApp]:
    """The legacy web project built and served under IIS on the VM, reachable on this
    machine at 127.0.0.1:<local_port> for the duration of the block.

    site_port is the IIS port on the VM. ASP.NET builds absolute links from the server
    port, not the Host header (measured 8 Dec: eShop picture links pointed at the IIS
    port), so a caller that browses the app must use the same port on its side."""
    with host_session(host, purpose) as s:
        b = build(host, s, repo_root, solution)
        if not b.ok:
            raise HostError(f"the legacy solution did not build on the Windows host: {b.why}")
        r = host.run(s, serve_job(project_dir, settings, site_port, database=database),
                     name="serve")  # fmt: skip
        out = host.pull(s, REMOTE_OUT, s.work / "out")
        status = _read(out / "serve.status").strip()
        dbs: dict[str, Any] = {}
        if database and _read(out / "serve.databases").strip():
            dbs = json.loads(_read(out / "serve.databases"))
        if not r.ok:
            why = f"status {status or '?'}"
            if not status and r.stderr.strip():  # failed before the first request
                why = r.stderr.strip().splitlines()[0][:300]
            raise HostError(f"the legacy app did not serve under IIS ({why})")
        t = host.tunnel(s, site_port, local_port)
        try:
            names, notes = dict(dbs.get("databases") or {}), list(dbs.get("notes") or [])
            machine = _read(out / "serve.host").strip()
            yield ServedApp(local_port, b, s, status, machine, host, names, notes)
        finally:
            t.close()
