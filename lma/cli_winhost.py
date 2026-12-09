"""CLI for the Windows host: `lma winhost plan|up|run|down|cleanup|bake-image`.

Every subcommand takes `--dry-run`: nothing is executed, every gcloud / ssh / scp / tar /
docker command is printed in order (answers are simulated: TEST-NET addresses, a placeholder
key). Without a configured host, a dry run uses the placeholder project below so the
commands can be reviewed before a project is chosen; a real run refuses.
"""

from __future__ import annotations

import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.markup import escape

from lma.config import get_settings
from lma.winhost.base import HostError, host_session, load_session, save_session
from lma.winhost.config import RUNBOOK, WinHostConfig
from lma.winhost.cost import image_storage_usd_per_month
from lma.winhost.gcp import GcpHost
from lma.winhost.runner import RecordingRunner, Runner, SubprocessRunner, dry_answers, show

console = Console()
REPO_ROOT = Path(__file__).resolve().parents[1]
WORK_ROOT = REPO_ROOT / "runs" / "winhost"
PLACEHOLDER_PROJECT = "your-gcp-project"
JOBS = ("build", "tests", "serve", "f2-capture")

winhost_app = typer.Typer(no_args_is_help=True, help="Windows host for .NET Framework runs")
DryRun = Annotated[bool, typer.Option("--dry-run", help="print every command, run nothing")]


def _cfg(dry: bool) -> WinHostConfig:
    cfg = WinHostConfig.from_settings(get_settings())
    if cfg.configured and not cfg.problems():
        return cfg
    if not dry:
        why = "; ".join(cfg.problems())
        console.print(f"[red]no usable Windows host: {escape(why)}[/] (see {RUNBOOK})")
        raise typer.Exit(2)
    console.print(f"# no Windows host configured: placeholder project {PLACEHOLDER_PROJECT}")
    return WinHostConfig(**{**cfg.__dict__, "provider": "gcp", "project": PLACEHOLDER_PROJECT})


def _host(dry: bool) -> tuple[GcpHost, Runner]:
    cfg = _cfg(dry)
    runner: Runner = RecordingRunner(dry_answers()) if dry else SubprocessRunner()
    host = GcpHost(cfg, runner, work_root=WORK_ROOT, sleep=_no_sleep if dry else time.sleep)
    return host, runner


def _no_sleep(_s: float) -> None:
    return None


def _print_commands(runner: Runner, title: str) -> None:
    if isinstance(runner, RecordingRunner):
        console.rule(f"dry run: {title}")
        for line in runner.lines():
            console.print("$ " + escape(_short(line)), soft_wrap=True)


def _short(line: str) -> str:
    """Local paths shown relative to the repo (evidence must not carry /Users/...)."""
    out = line.replace(str(REPO_ROOT) + "/", "")
    out = re.sub(r"(?:/[^/'\s][^/']*)+?/(?=(?:workspaces|real-targets)/)", "", out)
    return out.replace(str(Path.home()), "~")


@winhost_app.command("plan")
def plan(purpose: Annotated[str, typer.Option(help="label for the run")] = "run") -> None:
    """What a run would create and delete, and what it costs. Executes nothing."""
    host = GcpHost(_cfg(True), RecordingRunner(dry_answers()), work_root=WORK_ROOT)
    p = host.plan(purpose)
    console.print(f"host: {p['host']}\nvm: {p['vm']}  labels: {p['labels']}")
    console.print(f"image: {' '.join(p['image'])}  golden image: {p['golden_image']}")
    console.print(f"SSH allowed from: {p['operator_cidr']} (everything else denied)")
    for c in p["commands"]:
        console.print("$ " + escape(_short(c)), soft_wrap=True)
    console.print(p["cost_text"])
    gib = host.cfg.disk_gb
    console.print(f"golden image storage (if baked, {gib} GiB): "
                  f"${image_storage_usd_per_month(gib):.2f}/month")  # fmt: skip


@winhost_app.command("up")
def up(purpose: Annotated[str, typer.Option()] = "manual", dry_run: DryRun = False) -> None:
    """Create a VM and leave it running (it deletes itself after LMA_WINHOST_MAX_MINUTES).
    Prefer `run`, which deletes the VM when the job ends."""
    host, runner = _host(dry_run)
    try:
        s = host.up(purpose)
    except HostError as e:
        _print_commands(runner, "up (failed, rolled back)")
        console.print(f"[red]{escape(str(e))}[/]")
        raise typer.Exit(1) from e
    path = save_session(s)
    _print_commands(runner, "up")
    ssh = escape(_short(show(host.ssh(s, "hostname"))))
    console.print(f"session: {_short(str(path))}\nssh: {ssh}")
    console.print(f"down: lma winhost down {s.run_id}")


@winhost_app.command("down")
def down(run_id: str, dry_run: DryRun = False) -> None:
    """Delete a VM made by `up` (VM, disk, firewall rules, local key)."""
    host, runner = _host(dry_run)
    path = WORK_ROOT / run_id / "session.json"
    if not path.is_file():
        console.print(f"[red]no session {escape(run_id)} under runs/winhost[/]")
        raise typer.Exit(2)
    problems = host.down(load_session(path))
    _print_commands(runner, "down")
    for p in problems:
        console.print(f"[red]{escape(p)}[/]")
    raise typer.Exit(1 if problems else 0)


@winhost_app.command("cleanup")
def cleanup(
    all_runs: Annotated[bool, typer.Option("--all", help="every lma VM, expired or not")] = False,
    dry_run: DryRun = False,
) -> None:
    """Delete lma=run / lma=bake VMs past their lma-expires label, and orphaned rules."""
    host, runner = _host(dry_run)
    rep = host.cleanup(all_runs=all_runs)
    _print_commands(runner, "cleanup")
    console.print(json.dumps(rep.__dict__, indent=1))


@winhost_app.command("bake-image")
def bake_image(dry_run: DryRun = False) -> None:
    """Build the golden image (IIS + ASP.NET 4.8, OpenSSH, .NET 4.8 Developer Pack, Build
    Tools with MSBuild and vstest, NuGet, URL Rewrite, SQL Server 2019 Express). Takes long; costs a
    builder VM for that time plus image storage."""
    host, runner = _host(dry_run)
    try:
        image = host.bake_image()
    except HostError as e:
        _print_commands(runner, "bake-image (failed, builder deleted)")
        console.print(f"[red]{escape(str(e))}[/]")
        raise typer.Exit(1) from e
    _print_commands(runner, "bake-image")
    family = host.cfg.golden_family or "lma-winhost"
    console.print(f"image: {image} (family {family}); set LMA_WINHOST_GOLDEN_FAMILY={family}")


@winhost_app.command("run")
def run(
    job: Annotated[str, typer.Argument(help="build | tests | serve | f2-capture")],
    source: Annotated[Path, typer.Option(help="legacy checkout (pushed to the VM)")],
    solution: Annotated[str, typer.Option(help="repo-relative .sln")],
    project_dir: Annotated[
        str, typer.Option(help="serve / f2-capture: repo-relative web project folder")
    ] = "",
    test: Annotated[
        list[str] | None, typer.Option(help="tests: repo-relative test .csproj (repeatable)")
    ] = None,
    setting: Annotated[
        list[str] | None, typer.Option(help="serve: appSetting KEY=VALUE (repeatable)")
    ] = None,
    page: Annotated[list[str] | None, typer.Option(help="f2-capture: URL path")] = None,
    database: Annotated[
        bool,
        typer.Option(
            "--database",
            help="serve / f2-capture: point the app's SQL Server connection strings (in the "
            "Web.config copy) at SQL Server on the VM",
        ),
    ] = False,
    dry_run: DryRun = False,
) -> None:
    """One job on a fresh VM, deleted at the end whatever happens."""
    from lma.winhost import jobs

    if job not in JOBS:
        raise typer.BadParameter(f"job must be one of {JOBS}")
    if not source.is_dir():
        raise typer.BadParameter(f"{source} is not a folder")
    host, runner = _host(dry_run)
    settings = dict(x.split("=", 1) for x in setting or [] if "=" in x)
    result: dict[str, Any] = {"job": job, "host": host.label, "dry_run": dry_run}
    if dry_run:
        result["note"] = "dry run: nothing ran; job outputs are simulated (exit 0)"
    try:
        if job in ("build", "tests"):
            tests = {Path(t).stem: (str(Path(t).parent), jobs.assembly_of(source, t))
                     for t in test or []}  # fmt: skip
            if job == "tests":
                lt = jobs.run_legacy_tests(host, source, solution, tests)
                result |= lt.as_dict()
            else:
                with host_session(host, "build") as s:
                    result["build"] = jobs.build(host, s, source, solution).as_dict()
        elif job == "serve":
            with jobs.served_legacy_app(
                host, source, solution, project_dir, settings, 18080, database=database
            ) as app:
                result |= {"local": f"http://127.0.0.1:{app.local_port}", "status": app.status}
                if database:
                    result["database"] = {"databases": app.databases, "notes": app.db_notes,
                                          "after_start": app.db_snapshot()}  # fmt: skip
                if not dry_run:
                    console.print(f"legacy app on http://127.0.0.1:{app.local_port}; "
                                  "Enter to stop and delete the VM")  # fmt: skip
                    input()
        else:
            result |= _f2_capture(host, source, solution, project_dir, settings,
                                  page or ["/"], dry_run, database)  # fmt: skip
    except HostError as e:
        _print_commands(runner, f"run {job} (failed; VM deleted)")
        console.print(f"[red]{escape(str(e))}[/]")
        raise typer.Exit(1) from e
    _print_commands(runner, f"run {job}")
    if not dry_run:  # the full result (every test case, every build output) goes to runs/
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        full = Path("runs") / f"winhost-{job}-{stamp}.json"
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(json.dumps(result, indent=1, default=str), encoding="utf-8")
        console.print(f"full result: {full}")
    short = {k: v for k, v in result.items() if k != "cases"}
    if isinstance(short.get("build"), dict):
        short["build"] = {k: v for k, v in short["build"].items() if k != "outputs"}
    console.print(json.dumps(short, indent=1, default=str)[:6000])


def _f2_capture(
    host: GcpHost,
    source: Path,
    solution: str,
    project_dir: str,
    settings: dict[str, str],
    pages: list[str],
    dry: bool,
    database: bool = False,
) -> dict[str, Any]:
    """The legacy half of F2 rung 6 (what `lma ui-port --windows-host` runs): serve under
    IIS, tunnel, forwarder, Playwright captures. In a dry run the local Docker steps are
    printed through the same recorder."""
    from lma.uiport.parity import LegacyUi, page_cases
    from lma.winhost.forward import FORWARD_PY, forwarder_argv

    rec = host.runner if isinstance(host.runner, RecordingRunner) else None

    def fwd(port: int, tunnel: int) -> str:
        name = "lma-win-fwd-<id>"
        if rec is not None:
            argv = forwarder_argv(name, port, tunnel)
            argv[argv.index(FORWARD_PY)] = "<FORWARD_PY from lma/winhost/forward.py>"
            rec.run(["docker", *argv])
            return name
        from lma.winhost.forward import start_forwarder

        return start_forwarder(port, tunnel)

    def browse(app: str, work: Path, base: str, cases: list[dict[str, Any]],
               baseline: Path | None) -> list[dict[str, Any]]:  # fmt: skip
        if rec is not None:
            rec.run(["docker", "run", "--rm", "--network", f"container:{app}", "lma-ui:1",
                     "node", "/lma/driver.mjs", "/lma/payload.json",
                     f"# base_url={base} cases={len(cases)}"])  # fmt: skip
            return []
        from lma.uiport.parity import default_browse

        return default_browse(app, work, base, cases, baseline)

    def remove(name: str) -> None:
        if rec is not None:
            rec.run(["docker", "rm", "-f", name])
            return
        from lma.uiport.parity import remove_container

        remove_container(name)

    ui = LegacyUi(host, source, solution, project_dir, settings, browse=browse,
                  forwarder=fwd, remove=remove, database=database)  # fmt: skip
    cases = page_cases(pages)
    caps = ui.capture(cases, WORK_ROOT / "f2-capture")
    statuses = {c.get("id", "?"): c.get("status") for c in caps}
    out: dict[str, Any] = {"cases": cases, "captured": len(caps), "statuses": statuses}
    if database:
        out["database"] = ui.db
    return out


def register(app: typer.Typer) -> None:
    app.add_typer(winhost_app, name="winhost")
