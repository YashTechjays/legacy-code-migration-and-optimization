"""`lma ui-port`: the F2 path for one .NET web project (MVC 5 views or Web Forms).

MVC 5 (Razor views) -> ASP.NET Core MVC views on .NET 10:
1. a UI worktree from the base (Mode A's migration branch when it exists; the backend is
   then already on .NET 10). If the web project itself is still old-style, the B1
   deterministic upgrade runs first; if a dependency is, the unit is blocked.
2. views reset to the legacy cutoff, then the F2 rule pack (lma/paths/f2_razor): every
   rewrite recorded with file and legacy line.
3. build in the .NET 10 sandbox (rung 1); render check on the new side (the app in
   Docker with stand-in settings, every page requested, compared with the legacy view's
   inventory). If either fails and a worker is configured: agent attempts, each followed
   by OUR build + render, capped by attempts / budget, stopped when no progress.
4. guards (view inventory kept, no view deleted, no markup commented out, C# methods kept,
   human flags, render failures, text addressed to an AI), the ladder (rung 6 UI parity
   runs only with a Windows host, `--windows-host`: lma/uiport/parity.py; otherwise it
   is NOT run and the status is at best "compiles"), the evidence report, merge into the
   UI mirror's migration branch when finished.

Web Forms (.aspx/.ascx/.master): spec + Razor Pages draft only, on an unmerged branch,
status "gated" (always a person; CLAUDE.md "Do not").
"""

from __future__ import annotations

import json
import posixpath
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lma.adapters.dotnet.projects import (
    ProjectInfo,
    find_projects,
    parse_project,
    parse_solution,
)
from lma.adapters.dotnet.semantic import dotnet_repos
from lma.gateway.injection import scan_files, untrusted_guard
from lma.gateway.redact import redact
from lma.ingest.manifest import Manifest, RepoSpec
from lma.migrate.jobs import FINISHED, Job, JobStore
from lma.migrate.loop import MethodIndexer
from lma.migrate.sandbox import DotnetSandbox, StepResult
from lma.migrate.tools import summarize_build
from lma.migrate.units import is_test_project, slug
from lma.migrate.worker import FixResult, FixTask, FixWorker
from lma.migrate.workspace import MigrationWorkspace, git
from lma.paths.b1_dotnet10.upgrade import upgrade_project
from lma.paths.f2_razor.convert import convert_project, find_views, rules
from lma.paths.f2_razor.inventory import Inventory, view_inventory
from lma.paths.f2_razor.webforms import (
    MARKUP_EXT,
    PageSpec,
    draft_page,
    find_markup,
    parse_markup,
    spec_markdown,
)
from lma.planning.run import load_target
from lma.uiport.parity import LegacyUi, run_rung6
from lma.uiport.prompts import UI_VERSION
from lma.uiport.render import RenderCheck, RenderResult
from lma.uiport.routes import route_map
from lma.uiport.tools import UiTools
from lma.uiport.workspace import open_ui_workspace
from lma.verification.evidence import render as render_evidence
from lma.verification.evidence import write_evidence
from lma.verification.guards import compare
from lma.verification.ladder import Ladder, status_for

RUNG6_REASON = (
    "not run: UI parity needs the legacy .NET Framework UI running, which needs the Windows "
    "host (D25: cloud Windows VM, account still open). The render check covers the new "
    "side only"
)
_LAYOUT = re.compile(r"\bLayout\s*=\s*(null|\"[^\"]*\")")
_PARTIAL_NAME = re.compile(
    r"\b(?:Html\.(?:Render)?Partial(?:Async)?\s*\(\s*|<partial\s+name=)\"([^\"]+)\""
)


@dataclass
class UiConfig:
    max_attempts: int = 3
    max_turns: int = 60
    unit_budget_usd: float = 3.0
    render: bool = True
    settings: dict[str, str] = field(default_factory=dict)
    pages: list[str] = field(default_factory=list)
    key: str | None = None  # job-table project key (default "<project>/f2")


@dataclass
class UiPlan:
    manifest: Manifest
    spec: RepoSpec
    ws: MigrationWorkspace
    base: str
    project: ProjectInfo
    kind: str  # mvc | webforms
    solution_projects: list[ProjectInfo]

    @property
    def key(self) -> str:
        return f"{self.manifest.project}/f2"


def plan_ui(
    target: Path,
    *,
    project: str,
    solution: str | None,
    repo: str | None,
    workspace_root: Path | None,
    area: str = "ui",
) -> UiPlan:
    """`area`: the workspace folder of the target ("ui" Razor views, "ui-blazor" Blazor)."""
    m = load_target(target, workspace_root)
    specs = dotnet_repos(m, repo)
    if len(specs) > 1:
        raise ValueError(
            f"several .NET repos: pick one with --repo ({', '.join(s.name for s in specs)})"
        )
    spec = specs[0]
    root = m.repo_root(spec)
    paths = parse_solution(root, solution) if solution else find_projects(root)
    infos = [parse_project(root, p) for p in paths]
    pick = [
        p
        for p in infos
        if project.lower() in (p.name.lower(), p.path.lower(), posixpath.basename(p.path).lower())
    ]
    if len(pick) != 1:
        raise ValueError(
            f"project {project!r} not found (one of: {', '.join(p.name for p in infos)})"
        )
    p = pick[0]
    if any(c.lower().endswith(".cshtml") for c in p.content) or find_views(root, p.dir):
        kind = "mvc"
    elif any(c.lower().endswith(MARKUP_EXT) for c in p.content):
        kind = "webforms"
    else:
        raise ValueError(f"{p.name} has no Razor views and no Web Forms markup")
    ws, base = open_ui_workspace(m, spec, area)
    return UiPlan(m, spec, ws, base, p, kind, infos)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class Check:
    build: StepResult
    render: RenderResult | None = None

    @property
    def ok(self) -> bool:
        return self.build.ok and (self.render is None or self.render.ok)

    @property
    def score(self) -> int:
        if not self.build.ok:
            return 10_000 + max(1, len(self.build.errors))
        if self.render is None or self.render.ok:
            return 0
        return 100 + len(self.render.failures())

    def signature(self) -> frozenset[str]:
        if not self.build.ok:
            return frozenset(f"{e.file}:{e.code}:{e.message}" for e in self.build.errors)
        return frozenset(self.render.failures() if self.render else [])

    def extra_context(self) -> dict[str, Any]:
        """More for the agent's context once the project builds (the Blazor target adds the
        structure differences)."""
        return {}


class UiPorter:
    PATH = "F2 .NET UI -> ASP.NET Core Razor (.NET 10)"
    LABEL = "F2"
    PROMPT_VERSION = UI_VERSION
    SLUG_PREFIX = "ui-"

    def __init__(
        self,
        plan: UiPlan,
        *,
        store: JobStore,
        sandbox: DotnetSandbox,
        renderer: RenderCheck | None,
        worker: FixWorker | None,
        indexer: MethodIndexer | None,
        cfg: UiConfig,
        log: Any = None,
        legacy_ui: LegacyUi | None = None,
    ) -> None:
        self.plan = plan
        # the legacy UI on the Windows host (rung 6); None = no host, rung 6 "not run"
        self.legacy_ui = legacy_ui
        self.ws = plan.ws
        self.p = plan.project
        self.store = store
        self.sandbox = sandbox
        self.renderer = renderer if cfg.render else None
        self.worker = worker
        self.indexer = indexer
        self.cfg = cfg
        self.log = log or (lambda _e, _d: None)
        self.key = cfg.key or plan.key
        self.slug = self.SLUG_PREFIX + slug(self.p.name)
        self.spent = 0.0

    # ------------------------------------------------------------------ entry
    async def run(self) -> Job:
        job = await self.store.get(self.key, self.plan.spec.name, self.p.path) or Job(
            self.key, self.plan.spec.name, self.p.path, self.p.name
        )
        job.branch = f"lma/unit/{self.slug}"
        job.status, job.attempts = "in-progress", 0
        await self.store.put(job)
        self.log("unit_start", {"unit": self.p.name, "kind": self.plan.kind})
        try:
            if self.plan.kind == "webforms":
                return await self._webforms(job)
            return await self._mvc(job)
        except Exception as e:
            job.status, job.detail = "failed", f"crashed: {type(e).__name__}: {e}"[:500]
            await self.store.put(job)
            self.log("unit_crash", {"unit": self.p.name, "error": job.detail})
            return job

    # ------------------------------------------------------------------ web forms
    async def _webforms(self, job: Job) -> Job:
        tree = self.ws.worktree(self.slug, fresh=True)
        repo = self.ws.repo_dir(tree)
        legacy = self.ws.repo_dir(self.ws.legacy_checkout())
        files = find_markup(legacy, self.p.dir)
        specs = [parse_markup(legacy, f) for f in files]
        root_ns = _root_namespace(legacy, self.p)
        drafts: dict[str, str] = {}
        for s in specs:
            drafts.update(self._draft(legacy, s, root_ns))
        for path, text in drafts.items():
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).write_text(text, encoding="utf-8")
        self.ws.commit(tree, f"F2 Web Forms draft for a person: {self.p.name} (not built)")
        ladder = Ladder.new()
        ladder.skip(1, "Web Forms: spec and draft only, not built (CLAUDE.md: never migrated "
                       "without a person)")  # fmt: skip
        ladder.skip(2, "Web Forms: waits for a person")
        ladder.skip(6, RUNG6_REASON)
        untrusted = scan_files(legacy, files + [s.code_behind for s in specs if s.code_behind])
        fired = ["Web Forms: a person ports the page from the spec and the draft"]
        if untrusted:
            fired.append(untrusted_guard(untrusted))
        controls = sum(len(s.controls) for s in specs)
        markers = {
            k: sum(len(s.markers.get(k, [])) for s in specs)
            for k in rules()["webforms"]["code_markers"]
        }
        job.status = "gated"
        job.detail = (
            f"Web Forms: {len(specs)} markup file(s), {controls} server control(s), "
            f"{sum(len(s.handlers) for s in specs)} handler(s); spec + draft for a person"
        )
        job.commit = self.ws.head(job.branch or "HEAD")
        ev_dir = self.ws.evidence_dir()
        ev_dir.mkdir(parents=True, exist_ok=True)
        (ev_dir / f"{self.slug}-spec.md").write_text(spec_markdown(specs), encoding="utf-8")
        ev = self._evidence_base(job, ladder, fired, untrusted) | {
            "status": "gated",
            "webforms": {
                "files": files,
                "specs": [s.as_dict() for s in specs],
                "drafts": sorted(drafts),
                "markers": markers,
            },
            "deterministic": {
                "changes": [
                    {"path": d, "kind": "draft", "detail": "draft for a person (not built)"}
                    for d in sorted(drafts)
                ],
                "notes": [f"spec: {self.slug}-spec.md"],
                "missing": [],
            },
            "build": {"ok": False, "errors": [], "warnings": []},
            "stop_reason": "Web Forms always go to a person",
        }
        job.evidence = str(self._write(ev, extra=spec_markdown(specs)))
        job.data = {"ladder": ladder.as_list(), "guards_fired": fired, "kind": "webforms"}
        await self.store.put(job)
        self.log("unit_end", {"unit": self.p.name, "status": job.status, "detail": job.detail})
        return job

    # ------------------------------------------------------------------ mvc
    async def _mvc(self, job: Job) -> Job:
        tree = self.ws.worktree(self.slug, fresh=True)
        repo = self.ws.repo_dir(tree)
        legacy = self.ws.repo_dir(self.ws.legacy_checkout())
        base_sha = git(["rev-parse", "HEAD"], tree).strip()
        notes: list[str] = [f"base: {self.plan.base}"]

        # 1. backend on .NET 10? (Mode A's job; the B1 upgrade if only this project is old)
        if not await self._backend(job, repo, tree, notes):
            return job

        # 2. views from the legacy cutoff, then the rule pack
        reset = self._reset_views(legacy, repo)
        if reset:
            notes.append("views reset to the legacy cutoff: " + ", ".join(reset[:10]))
        self.ws.commit(tree, f"F2: {self.p.name} views from the legacy cutoff")
        cs = [f for f in parse_project(repo, self.p.path).files if f.endswith(".cs")]
        conv = convert_project(repo, self.p.dir, cs, legacy_repo=legacy)
        added = _ensure_content(repo, self.p.path, conv.created)
        if added:
            notes.append("csproj: added Content items " + ", ".join(added))
        self.ws.commit(tree, f"F2 deterministic conversion: {self.p.name}\n\nrule pack "
                             f"f2_razor {conv.rules_version}")  # fmt: skip
        det_sha = git(["rev-parse", "HEAD"], tree).strip()
        self.log("converted", conv.as_dict()["counts"])

        # 3. checks + agent
        legacy_views = find_views(legacy, self.p.dir)
        expected, partials = self._expected(legacy, legacy_views)
        rmap = route_map(repo, self.p.dir, cs, legacy_views)
        run_dir = self.ws.root / "run" / self.slug

        def render_now(
            while_running: Callable[[str, int], None] | None = None,
        ) -> RenderResult | None:
            if self.renderer is None:
                return None
            r = self.renderer.run(
                project_root=repo / self.p.dir,
                assembly=_assembly(repo, self.p),
                run_dir=run_dir,
                routes=rmap,
                expected=expected,
                settings=self.cfg.settings,
                extra_pages=self.cfg.pages,
                views=[v for v in legacy_views if v not in partials],
                while_running=while_running,
            )
            self.log("render", {"ok": r.ok, "pages": len(r.pages), "failures": r.failures()[:5]})
            return r

        tools = UiTools(
            tree=tree,
            repo_prefix=self.ws.subdir or "",
            legacy_tree=self.ws.legacy_checkout(),
            scope=[self.p.dir or "."],
            project=self.p.path,
            test_projects=[],
            sandbox=self.sandbox,
            on_call=lambda c: self.log("tool", {"unit": self.p.name, **c}),
            render_fn=(lambda: render_now() or RenderResult(False, "off")),
        )

        def check() -> Check:
            b = tools.build_now()
            return Check(b, render_now() if b.ok else None)

        flags_for_agent = [f"{f.path}:{f.line} [{f.id}] {f.reason}: {f.text}" for f in conv.flags][
            :40
        ]
        chk, attempts, stop, n = await self._fix_loop(
            check, tools, tree, notes + conv.notes, flags_for_agent
        )

        # 4. guards, ladder, status, evidence
        guards, guard_detail = self._guards(legacy, repo, tree, base_sha, cs)
        fired = list(guards)
        human = [f for f in conv.flags if f.human]
        if human:
            fired.append(
                f"{len(human)} UI item(s) need a person: "
                + "; ".join(f"{f.id} {f.path.rsplit('/', 1)[-1]}:{f.line}" for f in human[:4])
            )
        r = chk.render
        if chk.build.ok and r is not None and not r.ok:
            fired.append("render check: " + "; ".join(r.failures()[:3]))
        untrusted = scan_files(legacy, legacy_views + cs)
        if untrusted:
            fired.append(untrusted_guard(untrusted))
        ladder = Ladder.new()
        b = chk.build
        ladder.record(1, b.ok, f"{len(b.errors)} error(s), {len(b.warnings)} warning(s) "
                               "(views compiled with the project)")  # fmt: skip
        covering = [
            t.name
            for t in self.plan.solution_projects
            if self.p.path in t.project_refs and is_test_project(t)
        ]
        ladder.skip(
            2,
            "covering test project(s) run in Mode A (`lma migrate`): " + ", ".join(covering)
            if covering
            else "no test project references this project",
        )
        parity = self._rung6(chk, render_now, run_dir)
        if parity.get("ran"):
            ladder.record(6, bool(parity["ok"]), str(parity["detail"]))
            if not parity["ok"]:
                fired.append("UI parity (rung 6): " + str(parity["detail"]))
        else:
            ladder.skip(6, str(parity["reason"]))
        status = status_for(ladder, fired, required=(1, 2, 6))
        if not chk.ok and not stop:
            stop = "checks failed"
        job.status, job.attempts, job.cost_usd = status, n, round(self.spent, 4)
        job.detail = stop if status == "failed" else "; ".join(fired) or "rung 1 compile passed"
        # against the UI base, before the merge moves the migration branch
        changed = self.ws.changed_files(tree, base=base_sha)
        merged = None
        if status in FINISHED:
            merged = self.ws.merge(self.slug, f"F2 UI port {self.p.name}: {status}")
        job.commit = merged or self.ws.head(job.branch or "HEAD")
        ev = self._evidence_base(job, ladder, fired, untrusted) | {
            "status": status,
            "merged": merged is not None,
            "guards": {"fired": fired, **guard_detail},
            "deterministic": {
                "changes": [
                    {
                        "path": f"{c.path}:{c.line}" if c.line else c.path,
                        "kind": "f2",
                        "detail": f"{c.rule}: `{c.before[:80]}` -> `{c.after[:120]}`"
                        if c.before
                        else c.rule,
                    }
                    for c in conv.changes
                ],
                "notes": notes + conv.notes,
                "missing": [f"{f.path}:{f.line} {f.id}: {f.reason}" for f in conv.flags],
            },
            "conversion": conv.as_dict(),
            "deterministic_commit": det_sha,
            "attempts": attempts,
            "stop_reason": stop,
            "build": {
                "ok": b.ok,
                "errors": [e.__dict__ for e in b.errors],
                "warnings": [w.__dict__ for w in b.warnings][:50],
            },
            "render": r.as_dict() if r is not None else {"ran": False, "reason": "off"},
            "ui_parity": parity,
            "changed_files": changed,
            "worker": {
                "backend": getattr(self.worker, "backend", None),
                "model": getattr(self.worker, "model", None),
            },
        }
        job.evidence = str(self._write(ev, extra=render_ui_sections(ev)))
        job.data = {
            "ladder": ladder.as_list(),
            "guards_fired": fired,
            "kind": "mvc",
            "stop_reason": stop,
            "render_ok": r.ok if r is not None else None,
        }
        await self.store.put(job)
        self.log("unit_end", {"unit": self.p.name, "status": status, "attempts": n,
                              "cost_usd": job.cost_usd, "detail": job.detail})  # fmt: skip
        return job

    # ------------------------------------------------------------------ parts
    def _rung6(
        self,
        chk: Check,
        render_now: Callable[[Callable[[str, int], None] | None], RenderResult | None],
        run_dir: Path,
    ) -> dict[str, Any]:
        """Rung 6 on the Windows host when one was given, else "not run" as before."""
        if self.legacy_ui is None:
            return {"ran": False, "reason": RUNG6_REASON}
        r = chk.render
        if not chk.ok or r is None:
            return {"ran": False, "reason": "not run: the new side did not build and render"}
        pages = [p.url for p in r.pages if p.status == 200]

        def render_new(cb: Callable[[str, int], None]) -> RenderResult:
            return render_now(cb) or RenderResult(False, "off")

        self.log("rung6_start", {"pages": len(pages), "host": self.legacy_ui.host.label})
        out = run_rung6(self.legacy_ui, render_new, pages, run_dir / "parity")
        self.log("rung6", {k: out.get(k) for k in ("ran", "ok", "detail", "reason")})
        return out

    async def _fix_loop(
        self,
        check: Callable[[], Check],
        tools: UiTools,
        tree: Path,
        notes: list[str],
        flags: list[str],
    ) -> tuple[Check, list[dict[str, Any]], str, int]:
        """Agent attempts until the checks pass, each followed by OUR checks; capped by
        attempts / budget, stopped when an attempt makes no progress."""
        chk = check()
        attempts: list[dict[str, Any]] = []
        stop = ""
        prev: FixResult | None = None
        n = 0
        while not chk.ok:
            if self.worker is None:
                stop = "no fix worker configured (deterministic conversion only)"
                break
            if n >= self.cfg.max_attempts:
                stop = f"attempt cap reached ({self.cfg.max_attempts})"
                break
            budget = self.cfg.unit_budget_usd - self.spent
            if budget <= 0.05:
                stop = f"budget exhausted (${self.spent:.2f})"
                break
            n += 1
            ctx: dict[str, Any] = {"notes": notes, "flags": flags}
            if not chk.build.ok:
                ctx["errors"] = summarize_build(chk.build)["errors"]
            elif chk.render is not None:
                ctx["render_failures"] = chk.render.failures()[:30]
                ctx["render_log"] = redact(chk.render.log_tail[-3000:]).text
                ctx.update(chk.extra_context())
            if prev is not None:
                ctx["previous"] = prev.error or prev.summary
            task = FixTask(
                project=self.key,
                unit_name=self.p.name,
                unit_path=self.p.path,
                kind="build" if not chk.build.ok else "render",
                goal="build" if not chk.build.ok else "render",
                attempt=n,
                context=ctx,
                max_turns=self.cfg.max_turns,
                budget_usd=round(budget, 2),
            )
            before = chk
            self.log("attempt_start", {"unit": self.p.name, "n": n, "score": before.score})
            prev = await self.worker.fix(task, tools)
            self.spent += prev.cost_usd
            self.ws.commit(tree, f"agent fix ({self.LABEL}): {self.p.name} (attempt {n})\n\n"
                                 f"{prev.summary[:2000]}")  # fmt: skip
            tools.restore_needed = True
            chk = check()
            attempts.append(
                {
                    "n": n,
                    "errors_before": before.score,
                    "errors_after": chk.score,
                    "turns": prev.turns,
                    "tool_calls": prev.tool_calls,
                    "cost_usd": prev.cost_usd,
                    "input_tokens": prev.input_tokens,
                    "output_tokens": prev.output_tokens,
                    "seconds": prev.seconds,
                    "model": prev.model,
                    "error": prev.error,
                    "summary": prev.summary,
                }
            )
            self.log("attempt_end", {"unit": self.p.name, "n": n, "score": chk.score,
                                     "cost_usd": prev.cost_usd, "error": prev.error})  # fmt: skip
            if prev.error and prev.error.startswith(("AuthError", "authentication")):
                stop = f"worker error: {prev.error}"
                break
            if not chk.ok and chk.score >= before.score and chk.signature() == before.signature():
                stop = f"no progress in attempt {n} (same problems as before)"
                break
        return chk, attempts, stop, n

    def _draft(self, legacy: Path, spec: PageSpec, root_ns: str) -> dict[str, str]:
        """{path: text} of the draft for one Web Forms markup file (Razor Pages here)."""
        return draft_page(legacy, spec, self.p.dir, root_ns)

    def _rules_version(self) -> str:
        return str(rules()["version"])

    async def _backend(self, job: Job, repo: Path, tree: Path, notes: list[str]) -> bool:
        """The project on .NET 10: Mode A's port, or the B1 deterministic upgrade when only
        this project is still old-style. False (job stored as blocked) when a dependency is."""
        cur = parse_project(repo, self.p.path)
        if cur.sdk_style:
            return True
        old = [
            r
            for r in cur.project_refs
            if (repo / r).is_file() and not parse_project(repo, r).sdk_style
        ]
        if old:
            job.status = "blocked"
            job.detail = "dependencies not on .NET 10 yet (run `lma migrate`): " + ", ".join(
                posixpath.basename(r) for r in old
            )
            await self.store.put(job)
            self.log("unit_blocked", {"unit": self.p.name, "waiting": old})
            return False
        up = upgrade_project(repo, cur, is_test=False)
        self.ws.commit(tree, f"B1 deterministic upgrade: {self.p.name}")
        notes.append(f"B1 deterministic upgrade of the project ({len(up.changes)} change(s))")
        notes += up.notes
        return True

    def _reset_views(self, legacy: Path, repo: Path) -> list[str]:
        """Views as they were at the legacy cutoff (the UI is converted from the original,
        not from Mode A's compile fixes); .cshtml files the legacy project did not have are
        removed (the rule pack regenerates _ViewImports)."""
        lv = set(find_views(legacy, self.p.dir))
        changed = []
        for v in sorted(lv):
            a, b = legacy / v, repo / v
            if not b.is_file() or a.read_bytes() != b.read_bytes():
                b.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(a, b)
                changed.append(v)
        for v in find_views(repo, self.p.dir):
            if v not in lv:
                (repo / v).unlink()
                changed.append(f"{v} (removed; not in the legacy project)")
        return changed

    def _expected(self, legacy: Path, views: list[str]) -> tuple[dict[str, Inventory], set[str]]:
        return expected_inventories(legacy, views)

    def _guards(
        self, legacy: Path, repo: Path, tree: Path, base_sha: str, cs: list[str]
    ) -> tuple[list[str], dict[str, Any]]:
        fired: list[str] = []
        detail: dict[str, Any] = {"methods_legacy": 0, "methods_migrated": 0}
        dropped: list[str] = []
        deleted: list[str] = []
        commented: list[str] = []
        for v in find_views(legacy, self.p.dir):
            new = repo / v
            if not new.is_file():
                deleted.append(v)
                continue
            old_t, new_t = _text(legacy / v), _text(new)
            a, b = view_inventory(old_t), view_inventory(new_t)
            for kind in ("field", "valmsg", "submit", "link", "antiforgery"):
                for k in sorted(a.keys(kind) - b.keys(kind)):
                    dropped.append(f"{v.rsplit('/', 1)[-1]}: {kind} '{k}'")
            if b.forms < a.forms:
                dropped.append(f"{v.rsplit('/', 1)[-1]}: forms {a.forms} -> {b.forms}")
            if new_t.count("@*") > old_t.count("@*"):
                commented.append(v.rsplit("/", 1)[-1])
        if deleted:
            fired.append(f"{len(deleted)} legacy view(s) deleted: {', '.join(deleted[:3])}")
        if dropped:
            fired.append(f"view inventory dropped: {'; '.join(dropped[:4])}")
        if commented:
            fired.append(f"markup commented out (new Razor comments): {', '.join(commented[:4])}")
        detail.update({"views_deleted": deleted, "inventory_dropped": dropped,
                       "markup_commented": commented})  # fmt: skip
        cs_fired, cs_detail = self._cs_guard(repo, tree, base_sha, cs)
        detail.update(cs_detail)
        return fired + cs_fired, detail

    def _cs_guard(
        self, repo: Path, tree: Path, base_sha: str, cs: list[str]
    ) -> tuple[list[str], dict[str, Any]]:
        """C# changed in the project since the UI base: methods kept (Mode A's guard)."""
        fired: list[str] = []
        detail: dict[str, Any] = {"methods_legacy": 0, "methods_migrated": 0}
        changed_cs = [
            f
            for f in git(["diff", "--name-only", base_sha, "HEAD"], tree).splitlines()
            if f.endswith(".cs")
        ]
        detail["cs_changed"] = changed_cs
        if changed_cs and self.indexer is not None:
            base_tree = self.ws.worktrees / f"_base-{self.slug}"
            git(["worktree", "remove", "--force", str(base_tree)], self.ws.mirror, check=False)
            shutil.rmtree(base_tree, ignore_errors=True)
            git(["worktree", "prune"], self.ws.mirror)
            git(["worktree", "add", "-f", "--detach", str(base_tree), base_sha], self.ws.mirror)
            base_repo = self.ws.repo_dir(base_tree)
            try:
                base_files = [
                    f for f in parse_project(base_repo, self.p.path).files if f.endswith(".cs")
                ]
                lm = self.indexer(base_repo, self.p.dir, base_files)
                mm = self.indexer(repo, self.p.dir, cs)
                rep = compare(base_repo, repo, base_files, cs, lm, mm)
                fired += [f"C#: {x}" for x in rep.fired]
                detail["methods_legacy"], detail["methods_migrated"] = len(lm), len(mm)
                detail["missing_methods"] = rep.missing_methods
                detail["compile_dropped"] = rep.compile_dropped
                detail["code_switched_off"] = rep.code_switched_off
            except Exception as e:
                detail["missing_methods"] = [f"method check did not run: {e}"[:300]]
            finally:
                git(["worktree", "remove", "--force", str(base_tree)], self.ws.mirror, check=False)
        return fired, detail

    def _evidence_base(
        self, job: Job, ladder: Ladder, fired: list[str], untrusted: list[str]
    ) -> dict[str, Any]:
        return {
            "kind": "ui-evidence",
            "project": self.plan.manifest.project,
            "job_key": self.key,
            "path": self.PATH,
            "unit": {
                "name": self.p.name,
                "repo": self.plan.spec.name,
                "path": self.p.path,
                "kind": f"{self.plan.kind} (UI)",
            },
            "base": self.plan.base,
            "cutoff": self.ws.cutoff(),
            "branch": job.branch,
            "commit": job.commit,
            "generated_at": _now(),
            "prompt_version": self.PROMPT_VERSION,
            "rules_version": self._rules_version(),
            "ladder": ladder.as_list(),
            "guards": {"fired": fired},
            "review": {"ran": False},
            "untrusted_text": untrusted,
            "attempts": [],
            "changed_files": [],
        }

    def _write(self, ev: dict[str, Any], extra: str = "") -> Path:
        jpath, mpath = write_evidence(self.ws.evidence_dir(), self.slug, ev)
        mpath.write_text(render_evidence(ev) + ("\n" + extra if extra else ""), encoding="utf-8")
        return jpath


# ---------------------------------------------------------------------------- helpers
def expected_inventories(legacy: Path, views: list[str]) -> tuple[dict[str, Inventory], set[str]]:
    """(per controller view: its legacy inventory + its partials + its layout and the
    layout's partials, the views used as partials or layouts)."""
    inv = {v: view_inventory(_text(legacy / v)) for v in views}
    by_name = {posixpath.basename(v)[: -len(".cshtml")].lower(): v for v in views}
    refs: dict[str, list[str]] = {}
    for v in views:
        refs[v] = [
            pv
            for pn in _PARTIAL_NAME.findall(_text(legacy / v))
            if (pv := _find_view(views, v, pn, by_name)) and pv != v
        ]
    used = {pv for r in refs.values() for pv in r}

    def closure(v: str, depth: int = 0) -> Inventory:
        total = inv[v]
        if depth < 3:
            for pv in refs[v]:
                total = total.merge(closure(pv, depth + 1))
        return total

    layout_default = None
    for v in views:
        if posixpath.basename(v).lower() == "_viewstart.cshtml":
            m = _LAYOUT.search(_text(legacy / v))
            if m and m.group(1) != "null":
                layout_default = m.group(1).strip('"')
    out: dict[str, Inventory] = {}
    for v in views:
        name = posixpath.basename(v)
        if name.startswith("_") or "/shared/" in v.lower() or v in used:
            continue
        total = closure(v)
        m = _LAYOUT.search(_text(legacy / v))
        lay = layout_default if not m else (None if m.group(1) == "null" else m.group(1).strip('"'))
        lp = _find_view(views, v, lay, by_name) if lay else None
        if lp:
            used.add(lp)
            total = total.merge(closure(lp))
        out[v] = total
    return out, used


def _text(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def _find_view(views: list[str], from_view: str, ref: str, by_name: dict[str, str]) -> str | None:
    if ref.startswith("~/"):
        tail = ref[2:].lower()
        return next((v for v in views if v.lower().endswith(tail)), None)
    name = posixpath.basename(ref)
    name = name[: -len(".cshtml")] if name.lower().endswith(".cshtml") else name
    same = posixpath.join(posixpath.dirname(from_view), name + ".cshtml")
    if same in views:
        return same
    shared = next((v for v in views if v.lower().endswith(f"/shared/{name.lower()}.cshtml")), None)
    return shared or by_name.get(name.lower())


def _assembly(repo: Path, p: ProjectInfo) -> str:
    text = _text(repo / p.path)
    m = re.search(r"<AssemblyName>([^<$]+)</AssemblyName>", text)
    return m.group(1).strip() if m else posixpath.splitext(posixpath.basename(p.path))[0]


def _root_namespace(repo: Path, p: ProjectInfo) -> str:
    m = re.search(r"<RootNamespace>([^<$]+)</RootNamespace>", _text(repo / p.path))
    return m.group(1).strip() if m else p.name


def _ensure_content(repo: Path, csproj: str, files: list[str]) -> list[str]:
    """New .cshtml files must be Content items when default items are off (B1 projects)."""
    path = repo / csproj
    text = _text(path)
    if "<EnableDefaultItems>false</EnableDefaultItems>" not in text:
        return []
    pdir = posixpath.dirname(csproj)
    added = []
    items = ""
    for f in files:
        rel = posixpath.relpath(f, pdir) if pdir else f
        win = rel.replace("/", "\\")
        if f'Include="{win}"' in text or f'Include="{rel}"' in text:
            continue
        items += f'    <Content Include="{win}" />\n'
        added.append(rel)
    if items:
        text = text.replace("</Project>", f"  <ItemGroup>\n{items}  </ItemGroup>\n</Project>", 1)
        path.write_text(text, encoding="utf-8")
    return added


def render_ui_sections(ev: dict[str, Any]) -> str:
    """The F2 parts of the evidence report (after the common ladder / guards / build)."""
    out: list[str] = []
    r = ev.get("render") or {}
    out += ["## Render check (new side only; this is not UI parity)", ""]
    if not r.get("ran"):
        out.append(f"- not run: {r.get('reason', '')}")
    else:
        out.append(
            f"- app started: {'yes' if r.get('started') else 'NO'}; {len(r.get('pages', []))} "
            f"page(s) requested, {len(r.get('assets', []))} asset(s); {r.get('seconds', 0)} s; "
            f"result: {'passed' if r.get('ok') else 'FAILED'}"
        )
        for s in r.get("settings", []):
            out.append(f"- stand-in setting (run copy only): {s}")
        out += ["", "| URL | HTTP | View | Result |", "|---|---:|---|---|"]
        for p in r.get("pages", []):
            res = "ok" if p["ok"] else (
                "missing: " + ", ".join(f"{m['kind']} '{m['key']}'" for m in p["missing"][:6])
                if p["missing"] else (p.get("error") or "FAILED")[:120]
            )  # fmt: skip
            view = (p.get("view") or "-").rsplit("/", 2)[-2:]
            out.append(f"| `{p['url']}` | {p['status']} | {'/'.join(view)} | {res} |")
        bad = [a for a in r.get("assets", []) if a["status"] != 200]
        out.append("")
        out.append(
            f"- assets served: {len(r.get('assets', [])) - len(bad)}/{len(r.get('assets', []))}"
        )
        for a in bad[:20]:
            out.append(f"  - `{a['url']}`: HTTP {a['status']}")
        if r.get("views_not_reached"):
            out.append("- views not reached by the crawl (need a POST, data or a link): "
                       + ", ".join(f"`{v.rsplit('/', 2)[-2]}/{v.rsplit('/', 1)[-1]}`"
                                   for v in r["views_not_reached"]))  # fmt: skip
    c = ev.get("conversion") or {}
    if c:
        cnt = c.get("counts", {})
        out += [
            "",
            "## Rule pack f2_razor",
            "",
            f"- {cnt.get('views', 0)} view(s); {cnt.get('rewrites', 0)} rewrite(s); "
            f"{cnt.get('kept', 0)} helper call(s) kept (same output on IHtmlHelper); "
            f"{cnt.get('not_converted', 0)} not converted; {cnt.get('flags', 0)} flag(s), "
            f"{cnt.get('human_flags', 0)} for a person",
        ]
        if c.get("kept"):
            out.append("- kept: " + ", ".join(f"{k} x{v}" for k, v in sorted(c["kept"].items())))
        for s in c.get("skipped", [])[:30]:
            out.append(f"- not converted `{s['path']}:{s['line']}` {s['helper']}: {s['why']}")
        for path, files in sorted((c.get("bundles") or {}).items()):
            out.append(f"- bundle `{path}` -> " + ", ".join(f"`{f}`" for f in files))
        for f in c.get("flags", [])[:40]:
            who = "person + agent" if f["human"] else "agent"
            out.append(f"- flag ({who}) `{f['path']}:{f['line']}` {f['id']}: {f['reason']}")
    return "\n".join(out) + "\n"


def write_run(
    runs_dir: Path,
    plan: UiPlan,
    job: Job,
    spent: float,
    command: str,
    t0: datetime,
    *,
    path: str = UiPorter.PATH,
    key: str | None = None,
) -> tuple[Path, Path]:
    runs_dir.mkdir(parents=True, exist_ok=True)
    stem = (
        f"ui-port-{plan.manifest.project}-{slug(plan.project.name)}-{t0.strftime('%Y%m%dT%H%M%SZ')}"
    )
    ev: dict[str, Any] = {}
    if job.evidence and Path(job.evidence).is_file():
        ev = json.loads(Path(job.evidence).read_text(encoding="utf-8"))
    result = {
        "kind": "ui-port-run",
        "project": plan.manifest.project,
        "job_key": key or plan.key,
        "repo": plan.spec.name,
        "unit": plan.project.name,
        "ui_kind": plan.kind,
        "path": path,
        "base": plan.base,
        "workspace": str(plan.ws.root),
        "started_at": t0.isoformat(timespec="seconds"),
        "finished_at": _now(),
        "command": command,
        "status": job.status,
        "attempts": job.attempts,
        "cost_usd": round(spent, 4),
        "detail": job.detail,
        "evidence": job.evidence,
        "commit": job.commit,
        "counts": (ev.get("conversion") or {}).get("counts"),
        "render_ok": (ev.get("render") or {}).get("ok"),
        "structure_ok": (ev.get("structure") or {}).get("ok"),
    }
    jpath, mpath = runs_dir / f"{stem}.json", runs_dir / f"{stem}.md"
    jpath.write_text(json.dumps(result, indent=1, default=str), encoding="utf-8")
    md = [
        f"# UI port (F2): {plan.manifest.project} / {plan.project.name}",
        "",
        f"{result['path']}. Base: {plan.base}. Status **{job.status}**, {job.attempts} agent "
        f"attempt(s), agent cost ${spent:.2f}. {result['started_at']} -> {result['finished_at']}. "
        f"Command: `{command}`.",
        "",
        f"- detail: {job.detail}",
        f"- evidence: `{job.evidence}`",
    ]
    counts: dict[str, Any] = result["counts"] or {}  # type: ignore[assignment]
    if counts:
        md.append("- rule pack: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    if result["render_ok"] is not None:
        md.append(
            f"- render check (new side only): {'passed' if result['render_ok'] else 'FAILED'}"
        )
    if result["structure_ok"] is not None:
        md.append(
            "- structure vs the Razor-views build: "
            + ("identical" if result["structure_ok"] else "DIFFERENT")
        )
    mpath.write_text("\n".join(md) + "\n", encoding="utf-8")
    return jpath, mpath
