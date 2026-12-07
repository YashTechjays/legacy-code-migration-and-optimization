"""`lma ui-port --target blazor`: F2 to a .NET 10 Blazor Web App (static SSR), for clients
who want the UI to stay in C#.

MVC 5 (Razor views) -> Razor components:
1. a UI worktree in its own area (`ui-blazor`), from the same base as the Razor-views target
   (Mode A's branch when it exists; else the B1 upgrade; blocked on old dependencies).
2. the rule pack lma/paths/f2_blazor: views -> components, layout -> MainLayout, one page
   per GET action with @page routes from the route facts (cross-checked with the graph's
   Endpoint nodes when the project is ingested), forms -> EditForm with SSR posting.
3. checks: build in the .NET 10 sandbox (rung 1); the render check on the new side (each
   page must come from a component: the `blazor-enhanced-nav` header); the HTML structure of
   each page against the Razor-views build of the same URL with the same stand-in data. If
   one fails and a worker is configured: agent attempts, each followed by OUR checks.
4. guards (a component per legacy view, the view inventory kept, no markup commented out,
   routes and the bridge unchanged by the agent, no interactivity added, C# methods kept,
   human flags), the ladder (rung 6 against the legacy app is NOT run), evidence with the
   files and diff the agent changed after the deterministic commit, merge when finished.

Web Forms: a spec + a Blazor component draft for a person; always gated.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lma.adapters.dotnet.projects import parse_project
from lma.config import Settings
from lma.gateway.injection import scan_files, untrusted_guard
from lma.gateway.redact import redact
from lma.ingest.manifest import Manifest
from lma.migrate.jobs import FINISHED, Job
from lma.migrate.units import is_test_project
from lma.migrate.workspace import git
from lma.paths.f2_blazor.convert import BlazorResult, convert_blazor
from lma.paths.f2_blazor.convert import rules as blazor_rules
from lma.paths.f2_blazor.webforms import draft_component
from lma.paths.f2_razor.convert import find_views
from lma.paths.f2_razor.inventory import view_inventory
from lma.paths.f2_razor.webforms import PageSpec
from lma.uiport.prompts import BLAZOR_VERSION
from lma.uiport.render import RenderResult
from lma.uiport.routes import route_map
from lma.uiport.run import (
    Check,
    UiPorter,
    _assembly,
    _root_namespace,
    _text,
    render_ui_sections,
)
from lma.uiport.structure import StructureResult, compare
from lma.uiport.tools import UiTools
from lma.verification.ladder import Ladder, status_for

BLAZOR_HEADER = "blazor-enhanced-nav"  # static SSR responses from a component carry it
RUNG6_BLAZOR = (
    "NOT run against the legacy app: UI parity needs the legacy .NET Framework UI running, "
    "which needs the Windows host (D25: cloud Windows VM, account still open). What ran "
    "instead covers the new side only: the render check, and the HTML structure comparison "
    "with the Razor-views build of the same pages (another port, not the legacy app)"
)
_INTERACTIVE = re.compile(
    r"@rendermode|InteractiveServer|InteractiveWebAssembly|"
    r"InteractiveAuto|blazor\.web\.js|blazor\.server\.js"
)
_PAGE_LINE = re.compile(r"^@page\s+\"[^\"]*\"\s*$", re.M)


@dataclass
class BlazorCheck(Check):
    structure: StructureResult | None = None

    def _structure_failures(self) -> list[str]:
        s = self.structure
        return s.failures() if s is not None and s.ran and not s.ok else []

    @property
    def ok(self) -> bool:
        return super().ok and not self._structure_failures()

    @property
    def score(self) -> int:
        if not self.build.ok:
            return 10_000 + max(1, len(self.build.errors))
        n = len(self.render.failures()) if self.render is not None and not self.render.ok else 0
        n += len(self._structure_failures())
        return 100 + n if n else 0

    def signature(self) -> frozenset[str]:
        return super().signature() | frozenset(self._structure_failures())

    def extra_context(self) -> dict[str, Any]:
        f = self._structure_failures()
        return {"structure_failures": f[:40]} if f else {}


async def graph_routes(settings: Settings, project: str, repo: str) -> set[str] | None:
    """The graph's Endpoint names ("GET /Ctrl/Action") of one repo; None when the project is
    not in the graph or Neo4j cannot be reached (the route facts then come from the code)."""
    from lma.graph.store import GraphStore

    try:
        store = GraphStore.from_settings(settings)
        try:
            rows = await store.query(
                "MATCH (e:Endpoint {project_id: $p}) WHERE e.repo = $repo RETURN e.name AS name",
                p=project,
                repo=repo,
            )
        finally:
            await store.close()
    except Exception:
        return None
    names = {str(r["name"]) for r in rows if r.get("name")}
    return names or None


def reference_dir(porter: UiPorter) -> Path:
    """Default Razor-views build: the app copy the Razor-views target's render check ran."""
    m, spec = porter.plan.manifest, porter.plan.spec
    return (
        m.workspace_root
        / m.project
        / "ui"
        / spec.name
        / "run"
        / ("ui-" + porter.slug.removeprefix(BlazorPorter.SLUG_PREFIX))
        / "app"
    )


class BlazorPorter(UiPorter):
    PATH = "F2 .NET UI -> Blazor Web App, static SSR (.NET 10)"
    PROMPT_VERSION = BLAZOR_VERSION
    SLUG_PREFIX = "blazor-"
    LABEL = "F2 Blazor"

    def __init__(
        self,
        *args: Any,
        reference: Path | None = None,
        routes_from_graph: set[str] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.key = self.cfg.key or f"{self.plan.manifest.project}/f2-blazor"
        self.reference = reference or reference_dir(self)
        self.routes_from_graph = routes_from_graph

    def _rules_version(self) -> str:
        return str(blazor_rules()["version"])

    def _draft(self, legacy: Path, spec: PageSpec, root_ns: str) -> dict[str, str]:
        return draft_component(legacy, spec, self.p.dir, root_ns)

    def _ref_label(self) -> str:
        try:
            rel = self.reference.resolve().relative_to(self.plan.manifest.workspace_root.resolve())
            return f"Razor-views build (workspaces/{rel.as_posix()})"
        except ValueError:
            return f"Razor-views build ({self.reference.name})"

    # ------------------------------------------------------------------ mvc
    async def _mvc(self, job: Job) -> Job:
        tree = self.ws.worktree(self.slug, fresh=True)
        repo = self.ws.repo_dir(tree)
        legacy = self.ws.repo_dir(self.ws.legacy_checkout())
        base_sha = git(["rev-parse", "HEAD"], tree).strip()
        notes: list[str] = [f"base: {self.plan.base}"]
        if not await self._backend(job, repo, tree, notes):
            return job

        # 2. the rule pack (views read from the legacy cutoff)
        cs = [f for f in parse_project(repo, self.p.path).files if f.endswith(".cs")]
        conv = convert_blazor(
            repo,
            self.p.dir,
            self.p.path,
            cs,
            legacy_repo=legacy,
            root_ns=_root_namespace(legacy, self.p),
            graph_routes=self.routes_from_graph,
        )
        notes.append(
            "route facts: code (controllers + RouteConfig)"
            + (
                f" cross-checked with {len(self.routes_from_graph)} graph Endpoint node(s)"
                if self.routes_from_graph
                else "; the project is not in the graph (no cross-check)"
            )
        )
        self.ws.commit(
            tree,
            f"F2 Blazor deterministic conversion: {self.p.name}\n\nrule pack "
            f"f2_blazor {conv.rules_version}",
        )
        det_sha = git(["rev-parse", "HEAD"], tree).strip()
        pinned = _pinned(repo, self.p.dir)
        self.log("converted", conv.as_dict()["counts"])

        # 3. checks + agent
        cs = [f for f in parse_project(repo, self.p.path).files if f.endswith(".cs")]
        legacy_views = find_views(legacy, self.p.dir)
        expected, partials = self._expected(legacy, legacy_views)
        rmap = route_map(repo, self.p.dir, cs, legacy_views)
        run_dir = self.ws.root / "run" / self.slug
        assembly = _assembly(repo, self.p)
        ref_cache: dict[str, tuple[int, str]] = {}
        ref_why: list[str] = []

        def render_now() -> RenderResult | None:
            if self.renderer is None:
                return None
            r = self.renderer.run(
                project_root=repo / self.p.dir,
                assembly=assembly,
                run_dir=run_dir,
                routes=rmap,
                expected=expected,
                settings=self.cfg.settings,
                extra_pages=self.cfg.pages,
                views=[v for v in legacy_views if v not in partials],
            )
            self.log("render", {"ok": r.ok, "pages": len(r.pages), "failures": r.failures()[:5]})
            return r

        def structure_of(r: RenderResult) -> StructureResult:
            if self.renderer is None:
                return StructureResult(False, "the render check is off")
            if not self.reference.is_dir():
                return StructureResult(
                    False,
                    f"no {self._ref_label()}: run `lma ui-port` with "
                    "the default target first, or pass --reference",
                )
            need = [u for u in r.bodies if u not in ref_cache]
            if need and not ref_why:
                got, why = self.renderer.snapshot(
                    app_src=self.reference,
                    assembly=assembly,
                    run_dir=run_dir / "reference",
                    urls=need,
                    settings=self.cfg.settings,
                )
                if why:
                    ref_why.append(why)
                ref_cache.update(got)
            if ref_why:
                return StructureResult(False, ref_why[0])
            s = compare(r.bodies, ref_cache, self._ref_label())
            self.log("structure", {"ok": s.ok, "pages": len(s.pages), "failures": s.failures()[:5]})
            return s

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
            structure_fn=structure_of,
        )

        def check() -> Check:
            b = tools.build_now()
            r = render_now() if b.ok else None
            s = structure_of(r) if r is not None and r.ran and r.started else None
            return BlazorCheck(b, r, s)

        flags_for_agent = [f"{f.path}:{f.line} [{f.id}] {f.reason}: {f.text}" for f in conv.flags]
        chk, attempts, stop, n = await self._fix_loop(
            check, tools, tree, notes + conv.notes, flags_for_agent[:40]
        )
        if not isinstance(chk, BlazorCheck):
            raise TypeError("the Blazor checks return a BlazorCheck")

        # 4. guards, ladder, status, evidence
        cs = [f for f in parse_project(repo, self.p.path).files if f.endswith(".cs")]
        fired, guard_detail = self._blazor_guards(legacy, repo, tree, base_sha, cs, conv, pinned)
        human = [f for f in conv.flags if f.human]
        if human:
            fired.append(
                f"{len(human)} UI item(s) need a person: "
                + "; ".join(f"{f.id} {f.path.rsplit('/', 1)[-1]}:{f.line}" for f in human[:4])
            )
        r, s = chk.render, chk.structure
        if chk.build.ok and r is not None and not r.ok:
            fired.append("render check: " + "; ".join(r.failures()[:3]))
        if chk.build.ok and r is not None and (s is None or not s.ran):
            fired.append(
                "structure comparison not run: " + (s.reason if s is not None else "no render")
            )
        elif s is not None and not s.ok:
            fired.append(
                "structure differs from the Razor-views build: " + "; ".join(s.failures()[:3])
            )
        untrusted = scan_files(legacy, legacy_views + cs)
        if untrusted:
            fired.append(untrusted_guard(untrusted))
        ladder = Ladder.new()
        b = chk.build
        ladder.record(
            1,
            b.ok,
            f"{len(b.errors)} error(s), {len(b.warnings)} warning(s) "
            "(components compiled with the project)",
        )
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
        ladder.skip(6, RUNG6_BLAZOR)
        status = status_for(ladder, fired, required=(1, 2, 6))
        if not chk.ok and not stop:
            stop = "checks failed"
        job.status, job.attempts, job.cost_usd = status, n, round(self.spent, 4)
        job.detail = stop if status == "failed" else "; ".join(fired) or "rung 1 compile passed"
        changed = self.ws.changed_files(tree, base=base_sha)
        worker_files = self.ws.changed_files(tree, base=det_sha)
        worker_diff = redact(git(["diff", det_sha, "HEAD"], tree)).text if worker_files else ""
        merged = None
        if status in FINISHED:
            merged = self.ws.merge(self.slug, f"F2 Blazor UI port {self.p.name}: {status}")
        job.commit = merged or self.ws.head(job.branch or "HEAD")
        ev = self._evidence_base(job, ladder, fired, untrusted) | {
            "status": status,
            "merged": merged is not None,
            "target": "blazor",
            "guards": {"fired": fired, **guard_detail},
            "deterministic": {
                "changes": [
                    {
                        "path": f"{c.path}:{c.line}" if c.line else c.path,
                        "kind": "f2-blazor",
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
            "worker_changes": {
                "files": worker_files,
                "diff_lines": worker_diff.count("\n"),
                "diff_file": f"{self.slug}-worker.diff" if worker_files else None,
            },
            "attempts": attempts,
            "stop_reason": stop,
            "build": {
                "ok": b.ok,
                "errors": [e.__dict__ for e in b.errors],
                "warnings": [w.__dict__ for w in b.warnings][:50],
            },
            "render": r.as_dict() if r is not None else {"ran": False, "reason": "off"},
            "structure": s.as_dict() if s is not None else {"ran": False, "reason": "no render"},
            "changed_files": changed,
            "worker": {
                "backend": getattr(self.worker, "backend", None),
                "model": getattr(self.worker, "model", None),
            },
        }
        if worker_files:
            ev_dir = self.ws.evidence_dir()
            ev_dir.mkdir(parents=True, exist_ok=True)
            (ev_dir / f"{self.slug}-worker.diff").write_text(worker_diff, encoding="utf-8")
        job.evidence = str(self._write(ev, extra=render_blazor_sections(ev)))
        job.data = {
            "ladder": ladder.as_list(),
            "guards_fired": fired,
            "kind": "mvc",
            "target": "blazor",
            "stop_reason": stop,
            "render_ok": r.ok if r is not None else None,
            "structure_ok": s.ok if s is not None else None,
        }
        await self.store.put(job)
        self.log(
            "unit_end",
            {
                "unit": self.p.name,
                "status": status,
                "attempts": n,
                "cost_usd": job.cost_usd,
                "detail": job.detail,
            },
        )
        return job

    def _blazor_guards(
        self,
        legacy: Path,
        repo: Path,
        tree: Path,
        base_sha: str,
        cs: list[str],
        conv: BlazorResult,
        pinned: dict[str, str],
    ) -> tuple[list[str], dict[str, Any]]:
        fired: list[str] = []
        missing_comp: list[str] = []
        dropped: list[str] = []
        commented: list[str] = []
        for v, comp in sorted(conv.components.items()):
            new = repo / comp
            if not new.is_file():
                missing_comp.append(v)
                continue
            old_t, new_t = _text(legacy / v), _text(new)
            a, b = view_inventory(old_t), view_inventory(new_t)
            name = v.rsplit("/", 1)[-1]
            for kind in ("field", "valmsg", "submit", "link", "antiforgery"):
                for k in sorted(a.keys(kind) - b.keys(kind)):
                    dropped.append(f"{name}: {kind} '{k}'")
            if b.forms < a.forms:
                dropped.append(f"{name}: forms {a.forms} -> {b.forms}")
            if new_t.count("@*") - new_t.count("@* LMA") > old_t.count("@*"):
                commented.append(name)
        if missing_comp:
            fired.append(
                f"{len(missing_comp)} legacy view(s) without a component: "
                + ", ".join(missing_comp[:3])
            )
        if dropped:
            fired.append(f"view inventory dropped: {'; '.join(dropped[:4])}")
        if commented:
            fired.append(f"markup commented out (new Razor comments): {', '.join(commented[:4])}")
        now = _pinned(repo, self.p.dir)
        moved = sorted(k for k in set(pinned) | set(now) if pinned.get(k) != now.get(k))
        if moved:
            fired.append(
                "routes or the MVC bridge changed after the rule pack: " + ", ".join(moved[:4])
            )
        interactive = _interactive(repo, self.p.dir)
        if interactive:
            fired.append(
                "interactivity added (static SSR only; a person decides): "
                + ", ".join(interactive[:4])
            )
        detail: dict[str, Any] = {
            "components_missing": missing_comp,
            "inventory_dropped": dropped,
            "markup_commented": commented,
            "pinned_changed": moved,
            "interactive": interactive,
        }
        cs_fired, cs_detail = self._cs_guard(repo, tree, base_sha, cs)
        detail.update(cs_detail)
        return fired + cs_fired, detail


# ---------------------------------------------------------------------------- helpers
def _components(repo: Path, project_dir: str) -> list[Path]:
    root = repo / project_dir / "Components" if project_dir else repo / "Components"
    return sorted(root.rglob("*.razor")) if root.is_dir() else []


def _pinned(repo: Path, project_dir: str) -> dict[str, str]:
    """What the agent may not change: each page's @page lines and the bridge (LmaMvc.cs)."""
    out: dict[str, str] = {}
    base = repo / project_dir if project_dir else repo
    for f in _components(repo, project_dir):
        if "/Pages/" in f.as_posix():
            rel = f.relative_to(base).as_posix()
            out[rel] = "\n".join(_PAGE_LINE.findall(_text(f)))
    bridge = base / "Components" / "Lma" / "LmaMvc.cs"
    out["Components/Lma/LmaMvc.cs"] = _text(bridge)
    return out


def _interactive(repo: Path, project_dir: str) -> list[str]:
    base = repo / project_dir if project_dir else repo
    files = [*_components(repo, project_dir), base / "Program.cs"]
    return [
        f.relative_to(base).as_posix()
        for f in files
        if f.is_file() and _INTERACTIVE.search(_text(f))
    ]


def render_blazor_sections(ev: dict[str, Any]) -> str:
    """The Blazor parts of the evidence report: render, structure, rule pack, pages, worker."""
    out = [render_ui_sections({**ev, "conversion": {}}).rstrip()]
    s = ev.get("structure") or {}
    out += ["", "## Structure comparison (new side vs the Razor-views build; not UI parity)", ""]
    if not s.get("ran"):
        out.append(f"- not run: {s.get('reason', '')}")
    else:
        pages = s.get("pages", [])
        same = sum(1 for p in pages if p["ok"])
        out.append(
            f"- reference: {s.get('reference', '')}; {same}/{len(pages)} page(s) "
            f"structurally identical; result: {'passed' if s.get('ok') else 'FAILED'}"
        )
        out.append("- normalised before comparing: " + "; ".join(s.get("allowed", [])))
        out += ["", "| URL | HTTP new / Razor views | lines | Result |", "|---|---|---:|---|"]
        for p in pages:
            res = "identical" if p["ok"] else "; ".join(p["diffs"][:3])[:200]
            out.append(
                f"| `{p['url']}` | {p['new_status']} / {p['ref_status']} | "
                f"{p['new_lines']} / {p['ref_lines']} | {res} |"
            )
    c = ev.get("conversion") or {}
    if c:
        cnt = c.get("counts", {})
        out += [
            "",
            "## Rule pack f2_blazor",
            "",
            f"- {cnt.get('views', 0)} view(s) -> {cnt.get('components', 0)} component(s); "
            f"{cnt.get('pages', 0)} page(s); {cnt.get('rewrites', 0)} rewrite(s); "
            f"{cnt.get('via_ihtmlhelper', 0)} helper call(s) rendered through IHtmlHelper; "
            f"{cnt.get('not_converted', 0)} not converted; {cnt.get('flags', 0)} flag(s), "
            f"{cnt.get('human_flags', 0)} for a person",
            "",
            "| Page | Routes | Route source | POST | Notes |",
            "|---|---|---|---|---|",
        ]
        for p in c.get("pages", []):
            if p.get("child"):
                continue
            routes = ", ".join(f"`{r}`" for r in p.get("routes", []))
            post = p.get("post") or "-"
            notes = "; ".join(p.get("notes", []))[:160]
            out.append(
                f"| {p.get('component', '')} | {routes} | {p.get('route_source', '')[:240]} "
                f"| {post} | {notes} |"
            )
        out.append("")
        for sk in c.get("skipped", [])[:30]:
            out.append(f"- not converted `{sk['path']}:{sk['line']}` {sk['helper']}: {sk['why']}")
        for f in c.get("flags", [])[:40]:
            who = "person + agent" if f["human"] else "agent"
            out.append(f"- flag ({who}) `{f['path']}:{f['line']}` {f['id']}: {f['reason']}")
    w = ev.get("worker_changes") or {}
    out += ["", "## What the fix worker changed (after the deterministic commit)", ""]
    if not w.get("files"):
        out.append("- nothing")
    else:
        out.append(
            f"- {len(w['files'])} file(s), {w.get('diff_lines', 0)} diff line(s); "
            f"full diff: `{w.get('diff_file')}`"
        )
        out += [f"  - `{posixpath.normpath(f)}`" for f in w["files"][:60]]
    return "\n".join(out) + "\n"


def ui_target_for(manifest: Manifest, repo: str | None) -> str:
    """The F2 target from the manifest (per-repo override over the project default):
    "razor" unless `migration_path.ui_target: blazor` is set."""
    specs = [r for r in manifest.repos if r.language == "dotnet" and repo in (None, r.name)]
    picks = {manifest.effective_path(s).ui_target for s in specs}
    if len(picks) > 1:
        raise ValueError("the .NET repos have different ui_target values: pick one with --repo")
    return next(iter(picks)) or "razor" if picks else "razor"
