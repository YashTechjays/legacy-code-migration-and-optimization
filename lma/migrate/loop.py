"""Mode A (B1) migration loop for one repo: units leaves-first, one worktree each.

Per unit (CLAUDE.md layer 6 and 7):
1. skip finished units; gated units wait for a person; units with an unmigrated
   dependency are blocked.
2. fresh worktree on `lma/unit/<slug>` from the migration branch (which holds every
   migrated dependency); deterministic B1 upgrade; commit.
3. build (and, for a test project, run its tests) in the sandbox. If that fails and a
   fix worker is configured: agent attempts, each followed by OUR build/test (the agent's
   word is never taken), capped by attempts, a per-unit and a per-run budget, and stopped
   early when an attempt makes no progress.
4. guards (methods kept, compile list kept, tests not weakened, nothing switched off),
   the ladder, the status (never stronger than the checks that ran), the evidence report.
5. finished units are merged into the migration branch; failed ones are not.
6. a test project that passes, unchanged, gives rung 2 to the units it covers.

Framework-free: the fix worker is any object with `async fix(task, tools)`.
"""

from __future__ import annotations

import json
import posixpath
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lma.adapters.dotnet.projects import ProjectInfo, parse_project
from lma.adapters.dotnet.sidecar import SidecarUnavailable, run_sidecar
from lma.gateway.injection import scan_files, untrusted_guard
from lma.migrate.jobs import FINISHED, Job, JobStore
from lma.migrate.prompts import FIX_VERSION
from lma.migrate.sandbox import DotnetSandbox, StepResult, TestRun
from lma.migrate.tools import UnitTools, summarize_build
from lma.migrate.units import Unit, blocked_by
from lma.migrate.worker import FixResult, FixTask, FixWorker
from lma.migrate.workspace import MIGRATION, MigrationWorkspace, git, git_ok
from lma.paths.b1_dotnet10.upgrade import UpgradeResult, package_map, upgrade_project
from lma.verification.evidence import write_evidence
from lma.verification.guards import GuardReport, analyzer_hits, compare, method_index, policy_hits
from lma.verification.ladder import DEFAULT_NOT_RUN, Ladder, Rung, status_for
from lma.verification.review import Reviewer, ReviewOutcome, apply_review
from lma.winhost.jobs import LegacyTests, compare_baseline

# (repo root, unit folder, repo-relative files) -> {"Type::Method": arity}
MethodIndexer = Callable[[Path, str, list[str]], dict[str, int]]
# (unit, APIs the rule pack could not map, current error codes) -> lessons for the prompt
Playbook = Callable[[Unit, list[str], list[str]], list[str]]
Log = Callable[[str, dict[str, Any]], None]


def sidecar_indexer(image: str | None = None) -> MethodIndexer:
    """Method index from the Roslyn sidecar (syntax mode) over the unit's folder only."""

    def index(repo: Path, folder: str, files: list[str]) -> dict[str, int]:
        data = run_sidecar(repo / folder if folder else repo, image)
        keep = {(posixpath.relpath(f, folder) if folder else f).lower() for f in files}
        return method_index({"files": [f for f in data["files"] if f["path"].lower() in keep]})

    return index


@dataclass
class LoopConfig:
    max_attempts: int = 3
    max_turns: int = 60
    unit_budget_usd: float = 3.0
    run_budget_usd: float = 20.0
    approved: dict[str, str] = field(default_factory=dict)  # unit name or id -> approver
    only: set[str] | None = None  # unit names / ids to run (others untouched)
    force: bool = False  # re-run finished units
    retry_failed: bool = True


@dataclass
class Check:
    build: StepResult
    tests: TestRun | None = None

    @property
    def ok(self) -> bool:
        return self.build.ok and (
            self.tests is None
            or (self.tests.ran and self.tests.failed == 0 and self.tests.total > 0)
        )

    @property
    def score(self) -> int:
        """Problems left: build errors, or failing / not-run tests. Lower is better."""
        if not self.build.ok:
            return 10_000 + max(1, len(self.build.errors))
        if self.tests is None:
            return 0
        if not self.tests.ran:
            return 5_000 + max(1, len(self.tests.step.errors))
        return self.tests.failed + (1 if self.tests.total == 0 else 0)

    def signature(self) -> frozenset[str]:
        if not self.build.ok:
            return frozenset(f"{e.file}:{e.code}:{e.message}" for e in self.build.errors)
        if self.tests is not None and self.tests.ran:
            return frozenset(c.name for c in self.tests.cases if c.outcome == "Failed")
        return frozenset()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Migrator:
    def __init__(
        self,
        *,
        project: str,
        ws: MigrationWorkspace,
        units: list[Unit],
        projects: dict[str, ProjectInfo],
        store: JobStore,
        sandbox: DotnetSandbox,
        worker: FixWorker | None,
        indexer: MethodIndexer | None,
        cfg: LoopConfig,
        portable: dict[str, bool | None] | None = None,
        playbook: Playbook | None = None,
        log: Log | None = None,
        reviewer: Reviewer | None = None,
        legacy_tests: LegacyTests | None = None,
    ) -> None:
        self.project = project
        # legacy test results from the Windows host (None: no host, behaviour as before)
        self.legacy_tests = legacy_tests
        self.reviewer = reviewer
        self.ws = ws
        self.units = units
        self.by_id = {u.id: u for u in units}
        self.projects = projects
        self.store = store
        self.sandbox = sandbox
        self.worker = worker
        self.indexer = indexer
        self.cfg = cfg
        self.portable = portable or {}
        self.playbook = playbook
        self.log: Log = log or (lambda _e, _d: None)
        self.spent = 0.0
        self.evidence_dir = ws.evidence_dir()
        self._legacy: Path | None = None
        self._legacy_methods: dict[str, dict[str, int]] = {}

    # ------------------------------------------------------------------ helpers
    @property
    def repo_prefix(self) -> str:
        return self.ws.subdir or ""

    def legacy_repo(self) -> Path:
        if self._legacy is None:
            self._legacy = self.ws.repo_dir(self.ws.legacy_checkout())
        return self._legacy

    def covering_tests(self, unit: Unit) -> list[Unit]:
        return [u for u in self.units if u.is_test and unit.id in u.deps]

    def _wanted(self, u: Unit) -> bool:
        return self.cfg.only is None or u.name in self.cfg.only or u.id in self.cfg.only

    def _approver(self, u: Unit) -> str | None:
        return self.cfg.approved.get(u.name) or self.cfg.approved.get(u.id)

    async def _job(self, u: Unit) -> Job:
        j = await self.store.get(self.project, u.repo, u.id)
        return j or Job(self.project, u.repo, u.id, u.name)

    async def statuses(self) -> dict[str, str]:
        return (
            {j.unit: j.status for j in await self.store.list(self.project, self.units[0].repo)}
            if self.units
            else {}
        )

    # ------------------------------------------------------------------ run
    async def run(self) -> list[Job]:
        """Every unit in order. Returns the final job rows."""
        for u in self.units:
            if not self._wanted(u):
                continue
            await self.migrate_unit(u)
        return await self.store.list(self.project, self.units[0].repo) if self.units else []

    async def migrate_unit(self, u: Unit) -> Job:
        job = await self._job(u)
        if job.status in FINISHED and not self.cfg.force:
            if self.ws.has_commit(job.commit):
                self.log("unit_skip", {"unit": u.name, "status": job.status})
                return job
            self.log(
                "unit_reset",
                {
                    "unit": u.name,
                    "why": "its commit is not on the migration "
                    "branch (workspace recreated?): migrating again",
                },
            )
        if job.status == "failed" and not self.cfg.retry_failed and not self.cfg.force:
            return job
        approver = self._approver(u)
        if u.gate and not approver:
            job.status, job.detail = "gated", "needs a person: " + "; ".join(u.gate_reasons)
            job.data = {"gate_reasons": u.gate_reasons, "order": u.order}
            await self.store.put(job)
            self.log("unit_gated", {"unit": u.name, "reasons": u.gate_reasons})
            return job
        status = await self.statuses()
        waiting = blocked_by(u, status)
        if waiting:
            names = [self.by_id[d].name for d in waiting]
            job.status, job.detail = "blocked", "waiting for: " + ", ".join(names)
            await self.store.put(job)
            self.log("unit_blocked", {"unit": u.name, "waiting": names})
            return job

        job.status, job.approved_by = "in-progress", approver
        job.branch = f"lma/unit/{u.slug}"
        job.attempts = 0
        await self.store.put(job)
        self.log("unit_start", {"unit": u.name, "order": u.order, "test": u.is_test})
        try:
            return await self._migrate(u, job)
        except Exception as e:
            job.status, job.detail = "failed", f"crashed: {type(e).__name__}: {e}"[:500]
            await self.store.put(job)
            self.log("unit_crash", {"unit": u.name, "error": job.detail})
            return job

    async def _migrate(self, u: Unit, job: Job) -> Job:
        tree = self.ws.worktree(u.slug, fresh=True)
        repo = self.ws.repo_dir(tree)
        p = self.projects[u.id]
        up = upgrade_project(
            repo,
            p,
            is_test=u.is_test,
            portable=self.portable,
            approved=u.gate_reasons if job.approved_by else None,
        )
        self.ws.commit(tree, f"B1 deterministic upgrade: {u.name}\n\nrule pack b1_dotnet10")
        return await self._fix_and_finish(u, job, tree, up, {})

    async def port_change(self, u: Unit, patch: str, files: list[str], legacy_head: str) -> Job:
        """Catch-up for a migrated unit: apply the legacy change (3-way), carry new compile
        items into the SDK-style project, then the same fix loop and checks as a migration."""
        job = await self._job(u)
        job.status, job.branch = "in-progress", f"lma/unit/{u.slug}"
        await self.store.put(job)
        tree = self.ws.worktree(u.slug, fresh=True)
        repo = self.ws.repo_dir(tree)
        code_patch, conflict = _split_project_files(patch, u.path), ""
        p = tree / ".lma-catchup.patch"
        if code_patch.strip():
            p.write_text(code_patch)
            if not git_ok(["apply", "--3way", "--whitespace=nowarn", str(p)], tree):
                conflict = (
                    git(["apply", "--check", "--3way", str(p)], tree, check=False) or "conflict"
                )
                git(["checkout", "--", "."], tree, check=False)
            p.unlink(missing_ok=True)
        added = _carry_compile_items(self.legacy_repo(), repo, u.path)
        self.ws.commit(tree, f"catch-up: legacy change for {u.name} (to {legacy_head[:8]})")
        up = UpgradeResult(u.name)
        up.notes.append(
            f"catch-up to legacy {legacy_head[:12]}: "
            + (f"files {', '.join(files)}" if files else "re-run after a change it covers")
        )
        if added:
            up.notes.append(f"new compile items carried into the project: {', '.join(added)}")
        extra: dict[str, Any] = {"catchup_patch": patch[:8000]} if patch else {}
        if conflict:
            extra["notes"] = [
                "the legacy change did not apply cleanly: port it by hand (diff below)"
            ]
        if self.worker is not None and conflict:
            self.log("catchup_conflict", {"unit": u.name})
        return await self._fix_and_finish(u, job, tree, up, extra, force_agent=bool(conflict))

    async def _fix_and_finish(
        self,
        u: Unit,
        job: Job,
        tree: Path,
        up: UpgradeResult,
        extra: dict[str, Any],
        force_agent: bool = False,
    ) -> Job:
        repo = self.ws.repo_dir(tree)
        det_commit = git(["rev-parse", "HEAD"], tree).strip()
        scope = [u.dir or "."]
        if u.is_test:  # a failing test may point at the code under test
            scope += [self.by_id[d].dir for d in u.deps if self.by_id[d].dir not in scope]
        tools = UnitTools(
            tree=tree,
            repo_prefix=self.repo_prefix,
            legacy_tree=self.ws.legacy_checkout(),
            scope=scope,
            project=u.path,
            test_projects=[u.path] if u.is_test else [],
            sandbox=self.sandbox,
            on_call=lambda c: self.log("tool", {"unit": u.name, **c}),
        )

        check = self._check(tools, u)
        if force_agent and check.ok:
            check = Check(StepResult("catch-up", False, 1, 0.0, log="legacy change not applied"))
        attempts: list[dict[str, Any]] = []
        stop = ""
        unit_cost = 0.0
        prev: FixResult | None = None
        n = 0
        while not check.ok:
            if self.worker is None:
                stop = "no fix worker configured (deterministic upgrade only)"
                break
            if n >= self.cfg.max_attempts:
                stop = f"attempt cap reached ({self.cfg.max_attempts})"
                break
            budget = min(self.cfg.unit_budget_usd - unit_cost, self.cfg.run_budget_usd - self.spent)
            if budget <= 0.05:
                stop = f"budget exhausted (unit ${unit_cost:.2f}, run ${self.spent:.2f})"
                break
            n += 1
            task = FixTask(
                project=self.project,
                unit_name=u.name,
                unit_path=u.path,
                kind=u.kind,
                goal="tests" if u.is_test else "build",
                attempt=n,
                context=self._context(check, up, u, prev) | extra,
                max_turns=self.cfg.max_turns,
                budget_usd=round(budget, 2),
            )
            before = check
            self.log("attempt_start", {"unit": u.name, "n": n, "score": before.score})
            prev = await self.worker.fix(task, tools)
            unit_cost += prev.cost_usd
            self.spent += prev.cost_usd
            self.ws.commit(tree, f"agent fix: {u.name} (attempt {n})\n\n{prev.summary[:2000]}")
            tools.restore_needed = True  # our own check starts from a clean restore
            check = self._check(tools, u)
            attempts.append(
                {
                    "n": n,
                    "errors_before": before.score,
                    "errors_after": check.score,
                    "turns": prev.turns,
                    "tool_calls": prev.tool_calls,
                    "cost_usd": prev.cost_usd,
                    "input_tokens": prev.input_tokens,
                    "output_tokens": prev.output_tokens,
                    "seconds": prev.seconds,
                    "model": prev.model,
                    "error": prev.error,
                    "skills": prev.skills,
                    "summary": prev.summary,
                }
            )
            self.log(
                "attempt_end",
                {
                    "unit": u.name,
                    "n": n,
                    "score": check.score,
                    "cost_usd": prev.cost_usd,
                    "error": prev.error,
                },
            )
            if prev.error and prev.error.startswith(("AuthError", "authentication")):
                stop = f"worker error: {prev.error}"
                break
            if (
                not check.ok
                and check.score >= before.score
                and check.signature() == before.signature()
            ):
                stop = f"no progress in attempt {n} (same problems as before)"
                break

        api = api_changes(git(["diff", det_commit, "HEAD"], tree)) if attempts else {}
        guards = self._guards(u, repo, tree)
        b = check.build
        if b.ok:
            unit_dir = u.dir if u.dir not in ("", ".") else ""
            guards.policy += analyzer_hits(
                package_map().get("analyzer_warnings", []),
                b.warnings,
                self.ws.rel(unit_dir) if unit_dir else self.ws.subdir or "",
            )
        ladder = Ladder.new()
        ladder.record(1, b.ok, f"{len(b.errors)} error(s), {len(b.warnings)} warning(s)")
        tests_ev = None
        covering = self.covering_tests(u)
        if u.is_test:
            t = check.tests
            if t is not None and t.ran:
                base = baseline_for(self.legacy_tests, u.name, t)
                proven = base is None or base.get("ok") is not False
                detail = f"{t.passed}/{t.total} passed, {t.failed} failed, {t.skipped} skipped"
                if base is not None:
                    detail += "; " + str(base["note"])
                ladder.record(2, t.failed == 0 and t.total > 0 and proven, detail)
                tests_ev = _tests_ev(t, [u.path], base)
            else:
                ladder.skip(2, "the test project did not build")
        elif covering:
            ladder.skip(
                2,
                "runs when the covering test project is migrated: "
                + ", ".join(c.name for c in covering),
            )
        else:
            ladder.skip(2, "no test project references this unit")
        if u.kind in ("webforms", "mvc", "web", "webapi"):
            ladder.skip(6, "UI parity (Playwright) needs the legacy app running; no Windows host")
        fired = list(guards.fired)
        untrusted = scan_files(self.legacy_repo(), [*u.files, *u.content])
        if untrusted:
            fired.append(untrusted_guard(untrusted))
        review = await self._review(u, repo, ladder, fired)
        if review.cost_usd:
            unit_cost += review.cost_usd
            self.spent += review.cost_usd
        status = status_for(ladder, fired)
        if not check.ok and not stop:
            stop = "checks failed"
        job.status = status
        job.attempts = n
        job.cost_usd = round(unit_cost, 4)
        changed = self.ws.changed_files(tree)
        job.detail = stop if status == "failed" else "; ".join(fired) or _summary(ladder)
        merged = None
        if status in FINISHED:
            merged = self.ws.merge(u.slug, f"migrate {u.name}: {status}")
        job.commit = merged or self.ws.head(job.branch or MIGRATION)
        ev = {
            "kind": "unit-evidence",
            "project": self.project,
            "path": "B1",
            "unit": u.as_dict() | {"files": len(u.files), "content": len(u.content)},
            "cutoff": self.ws.cutoff(),
            "branch": job.branch,
            "commit": job.commit,
            "merged": merged is not None,
            "generated_at": _now(),
            "status": status,
            "approved_by": job.approved_by,
            "prompt_version": FIX_VERSION,
            "ladder": ladder.as_list(),
            "guards": guards.as_dict() | {"fired": fired},
            "review": review.as_dict(),
            "untrusted_text": untrusted,
            "deterministic": {
                "changes": [c.__dict__ for c in up.changes],
                "notes": up.notes,
                "missing": up.missing,
                "human": up.human,
                "packages": up.packages,
            },
            "attempts": attempts,
            "agent_api_changes": api,
            "stop_reason": stop,
            "build": {
                "ok": b.ok,
                "errors": [e.__dict__ for e in b.errors],
                "warnings": [w.__dict__ for w in b.warnings][:50],
            },
            "tests": tests_ev,
            "changed_files": changed,
            "worker": {
                "backend": getattr(self.worker, "backend", None),
                "model": getattr(self.worker, "model", None),
            },
        }
        jpath, _ = write_evidence(self.evidence_dir, u.slug, ev)
        job.evidence = str(jpath)
        job.data = {
            "ladder": ladder.as_list(),
            "guards_fired": fired,
            "order": u.order,
            "tests": tests_ev,
            "stop_reason": stop,
        }
        await self.store.put(job)
        self.log(
            "unit_end",
            {
                "unit": u.name,
                "status": status,
                "attempts": n,
                "cost_usd": job.cost_usd,
                "detail": job.detail,
            },
        )
        if u.is_test and status == "verified":
            await self._credit_covered(u, tests_ev or {})
        return job

    # ------------------------------------------------------------------ checks
    def _check(self, tools: UnitTools, u: Unit) -> Check:
        b = tools.build_now()
        if not b.ok or not u.is_test:
            return Check(b)
        return Check(b, tools.sandbox.test(tools.tree, tools._mirror_rel(u.path)))

    def _context(
        self, check: Check, up: UpgradeResult, u: Unit, prev: FixResult | None
    ) -> dict[str, Any]:
        ctx: dict[str, Any] = {"missing": up.missing, "notes": up.notes}
        if not check.build.ok:
            ctx["errors"] = summarize_build(check.build)["errors"]
        elif check.tests is not None and check.tests.ran:
            ctx["failures"] = [
                {"test": c.name, "message": c.message}
                for c in check.tests.cases
                if c.outcome == "Failed"
            ][:30]
        if self.playbook is not None:
            ctx["playbook"] = self.playbook(u, up.missing, [e.code for e in check.build.errors])
        if prev is not None:
            ctx["previous"] = prev.error or prev.summary
        return ctx

    async def _review(self, u: Unit, repo: Path, ladder: Ladder, fired: list[str]) -> ReviewOutcome:
        """Rung 5 on the files this migration changed (unchanged files are not sent)."""
        if self.reviewer is None or not self.reviewer.available:
            out = ReviewOutcome(
                False, reason=self.reviewer.reason if self.reviewer else DEFAULT_NOT_RUN[5]
            )
        elif status_for(ladder, fired) == "failed":
            out = ReviewOutcome(False, reason="not reviewed: the unit failed its checks")
        else:
            legacy_root = self.legacy_repo()
            try:
                files = sorted(set(u.files) | set(parse_project(repo, u.path).files) | {u.path})
            except Exception:
                files = sorted(set(u.files) | {u.path})
            old: dict[str, str] = {}
            new: dict[str, str] = {}
            for f in files:
                a, b = _read_text(legacy_root / f), _read_text(repo / f)
                if a == b:
                    continue
                if a is not None:
                    old[f] = a
                if b is not None:
                    new[f] = b
            facts = {
                "ladder": [
                    {"check": r.what, "ran": r.ran, "passed": r.passed, "detail": r.detail}
                    for r in ladder.rungs
                    if r.ran
                ],
                "guards_fired": fired,
                "unchanged_files_not_sent": len(files) - len(set(old) | set(new)),
            }
            out = await self.reviewer.review(
                u.name, "B1 .NET Framework -> .NET 10", old, new, facts
            )
        apply_review(ladder, fired, out)
        self.log("review", {"unit": u.name, "ran": out.ran, "verdict": out.verdict})
        return out

    def _guards(self, u: Unit, repo: Path, tree: Path) -> GuardReport:
        """Guards for the unit, plus any other unit whose files this branch changed."""
        changed = set(self.ws.changed_files(tree))
        units = [u] + [
            o for o in self.units if o is not u and any(self.ws.rel(f) in changed for f in o.files)
        ]
        total = GuardReport()
        for x in units:
            rep = self._guard_one(x, repo)
            pre = "" if x is u else f"{x.name}: "
            total.methods_legacy += rep.methods_legacy
            total.methods_migrated += rep.methods_migrated
            for k in (
                "missing_methods",
                "arity_changed",
                "compile_dropped",
                "tests_weakened",
                "test_files_changed",
                "code_switched_off",
                "allowed_missing",
                "policy",
            ):
                getattr(total, k).extend(pre + v for v in getattr(rep, k))
        return total

    def _guard_one(self, u: Unit, repo: Path) -> GuardReport:
        legacy = self.legacy_repo()
        try:
            migrated_files = parse_project(repo, u.path).files
        except Exception as e:
            rep = GuardReport()
            rep.compile_dropped = [f"(could not read the migrated project: {e})"]
            return rep
        lm: dict[str, int] = {}
        mm: dict[str, int] = {}
        note: str | None = None
        if self.indexer is not None:
            try:
                if u.id not in self._legacy_methods:
                    self._legacy_methods[u.id] = self.indexer(legacy, u.dir, u.files)
                lm = self._legacy_methods[u.id]
                mm = self.indexer(repo, u.dir, migrated_files)
            except SidecarUnavailable as e:
                note = f"method check did not run: {e}"
        else:
            note = "method check did not run: no indexer"
        rep = compare(legacy, repo, u.files, migrated_files, lm, mm)
        rep.policy = policy_hits(
            package_map().get("policy", []),
            legacy,
            repo,
            [f for f in migrated_files if f.endswith(".cs")],
            u.path,
        )
        if note:
            rep.missing_methods.append(note)
        return rep

    async def _credit_covered(self, test_unit: Unit, tests_ev: dict[str, Any]) -> None:
        """Rung 2 for each unit the (verified, unchanged) test project covers."""
        for dep in test_unit.deps:
            job = await self.store.get(self.project, test_unit.repo, dep)
            if job is None or job.status not in FINISHED or not job.data.get("ladder"):
                continue
            ladder = Ladder([Rung(**r) for r in job.data["ladder"]])
            ladder.record(
                2,
                True,
                f"covered by {test_unit.name}: {tests_ev.get('passed', 0)}/"
                f"{tests_ev.get('total', 0)} passed (run on the migration branch)",
            )
            job.status = status_for(ladder, job.data.get("guards_fired", []))
            job.data["ladder"] = ladder.as_list()
            job.data["covered_by"] = test_unit.name
            job.detail = "; ".join(job.data.get("guards_fired", [])) or _summary(ladder)
            if job.evidence:
                _update_evidence(
                    Path(job.evidence),
                    {
                        "ladder": ladder.as_list(),
                        "status": job.status,
                        "tests": tests_ev | {"via": test_unit.name},
                    },
                )
            await self.store.put(job)
            self.log("unit_credit", {"unit": job.name, "status": job.status, "by": test_unit.name})


_USING = re.compile(r"^([+-])\s*using\s+(?:static\s+)?([\w.]+)\s*;", re.M)
_PKG = re.compile(r'^([+-])\s*<PackageReference\s+Include="([^"]+)"(?:\s+Version="([^"]+)")?', re.M)


def api_changes(diff: str) -> dict[str, list[str]]:
    """What the agent changed at API level (namespaces, packages): deterministic, from the
    diff, and free of client code. This is what the cross-project playbook may learn."""
    out: dict[str, set[str]] = {
        "usings_added": set(),
        "usings_removed": set(),
        "packages_added": set(),
        "packages_removed": set(),
    }
    for sign, ns in _USING.findall(diff):
        out["usings_added" if sign == "+" else "usings_removed"].add(ns)
    for sign, pkg, ver in _PKG.findall(diff):
        out["packages_added" if sign == "+" else "packages_removed"].add(f"{pkg} {ver}".strip())
    both = out["usings_added"] & out["usings_removed"]
    pboth = out["packages_added"] & out["packages_removed"]
    return {
        "usings_added": sorted(out["usings_added"] - both),
        "usings_removed": sorted(out["usings_removed"] - both),
        "packages_added": sorted(out["packages_added"] - pboth),
        "packages_removed": sorted(out["packages_removed"] - pboth),
    }


def _update_evidence(path: Path, changes: dict[str, Any]) -> None:
    if not path.is_file():
        return
    ev = json.loads(path.read_text(encoding="utf-8"))
    ev.update(changes)
    write_evidence(path.parent, path.stem, ev)


def _summary(ladder: Ladder) -> str:
    ran = [r for r in ladder.rungs if r.ran]
    return ", ".join(f"rung {r.n} {r.name} {'passed' if r.passed else 'FAILED'}" for r in ran)


NO_BASELINE = (
    "legacy tests not run: .NET Framework needs a Windows build host "
    "(open decision); the test code itself is the baseline (guards)"
)


def baseline_for(legacy: LegacyTests | None, name: str, t: TestRun) -> dict[str, Any] | None:
    """The legacy (.NET Framework) run of this test project on the Windows host, compared
    with the migrated run: every test that passed there must pass here, by name. None when
    there is no host run (the text baseline above applies)."""
    if legacy is None:
        return None
    s = legacy.summary(name)
    if not s["ran"]:
        return {"ok": None, "legacy": s,
                "note": f"legacy baseline not available: {s['reason']}"}  # fmt: skip
    cmp = compare_baseline(legacy.runs[name], t.cases)
    note = (f"legacy baseline on the Windows host: {cmp['still_pass']}/{cmp['proven']} "
            "tests that passed on .NET Framework still pass")  # fmt: skip
    if cmp["missing"] or cmp["now_failing"]:
        note += (f" (missing {len(cmp['missing'])}, now failing "
                 f"{len(cmp['now_failing'])})")  # fmt: skip
    loose = cmp["matched_without_numeric_suffix"] + cmp["matched_by_method_and_case_count"]
    if loose:
        note += (f"; {loose} parameterised case(s) matched although the argument text "
                 "differs between the test framework versions")  # fmt: skip
    if not cmp["proven"]:
        note += " (no test passed on legacy: nothing proven)"
    return {"ok": cmp["ok"], "legacy": s, "compare": cmp, "note": note}


def _tests_ev(
    t: TestRun, projects: list[str], baseline: dict[str, Any] | None = None
) -> dict[str, Any]:
    return {
        "passed": t.passed,
        "failed": t.failed,
        "skipped": t.skipped,
        "total": t.total,
        "projects": projects,
        "cases": [c.__dict__ for c in t.cases][:200],
        "baseline": NO_BASELINE if baseline is None else baseline,
    }


def _split_project_files(patch: str, project: str) -> str:
    """The patch without the hunks for the project file (an old-style .csproj diff does not
    apply to the SDK-style one; new compile items are carried separately)."""
    out, keep = [], True
    for chunk in re.split(r"(?m)^(?=diff --git )", patch):
        if not chunk.strip():
            continue
        head = chunk.splitlines()[0]
        keep = not head.lower().endswith(project.lower())
        if keep:
            out.append(chunk)
    return "".join(out)


def _carry_compile_items(legacy_repo: Path, repo: Path, project: str) -> list[str]:
    """Compile items the NEW legacy project has and the migrated project lacks: added as
    explicit <Compile Include> items (default items are off in migrated projects)."""
    try:
        new_legacy = set(parse_project(legacy_repo, project).files)
        migrated = set(parse_project(repo, project).files)
    except Exception:
        return []
    missing = sorted(f for f in new_legacy - migrated if f.endswith(".cs"))
    if not missing:
        return []
    pdir = posixpath.dirname(project)
    path = repo / project
    text = path.read_text(encoding="utf-8")
    items = "".join(
        f'    <Compile Include="{posixpath.relpath(f, pdir).replace("/", chr(92))}" />\n'
        for f in missing
    )
    text = text.replace("</Project>", f"  <ItemGroup>\n{items}  </ItemGroup>\n</Project>", 1)
    path.write_text(text, encoding="utf-8")
    return missing


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
