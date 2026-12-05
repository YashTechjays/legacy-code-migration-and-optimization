"""Mode A loop on the migrate fixture, with a fake sandbox (no Docker) and a scripted worker
(no model). The real sandbox and the Claude worker are exercised in tests/integration."""

from __future__ import annotations

import asyncio
import hashlib
import re
from pathlib import Path
from typing import Any

import pytest

from lma.adapters.dotnet.projects import load_projects, parse_solution
from lma.ingest.manifest import load_manifest
from lma.migrate.jobs import Job, MemoryJobStore
from lma.migrate.loop import LoopConfig, Migrator
from lma.migrate.sandbox import Diagnostic, StepResult, TestCaseResult, TestRun
from lma.migrate.tools import UnitTools
from lma.migrate.units import plan_units, slug
from lma.migrate.worker import FixResult, FixTask, ScriptedFixWorker
from lma.migrate.workspace import CUTOFF, MIGRATION, git, open_workspace

FIX = Path(__file__).parents[1] / "fixtures" / "dotnet"
MANIFEST = FIX / "migrate-solution.manifest.yaml"
SRC = FIX / "migrate-solution"
_METHOD = re.compile(r"public\s+(?:static\s+)?[\w<>\[\],]+\s+(\w+)\s*\(([^)]*)\)")
_CLASS = re.compile(r"class\s+(\w+)")


def tree_hash(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(root).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()


class FakeSandbox:
    """Builds fail while a project still uses JavaScriptSerializer; tests pass when the
    exporter's JSON code is not the legacy one. Records every call."""

    def __init__(self, failing_tests: bool = False) -> None:
        self.calls: list[tuple[str, str]] = []
        self.failing_tests = failing_tests

    def restore(self, tree: Path, project: str) -> StepResult:
        self.calls.append(("restore", project))
        return StepResult("restore", True, 0, 0.0)

    def build(self, tree: Path, project: str) -> StepResult:
        self.calls.append(("build", project))
        errors = []
        pdir = (tree / project).parent
        dirs = [pdir] + ([tree / "Shop.Export"] if "Tests" in project else [])
        for d in dirs:
            for f in sorted(d.rglob("*.cs")):
                if "System.Web.Script" in f.read_text():
                    rel = f.relative_to(tree).as_posix()
                    errors.append(
                        Diagnostic(
                            rel,
                            2,
                            7,
                            "error",
                            "CS0234",
                            "The type or namespace name 'Script' does not exist",
                        )
                    )
        return StepResult("build", not errors, 1 if errors else 0, 0.0, errors)

    def test(self, tree: Path, project: str, results_dir: str = ".lma/test") -> TestRun:
        self.calls.append(("test", project))
        names = ["JsonIsExactlyWhatThePartnerParses", "RoundTrip", "SmallOrderIsNotDiscounted"]
        outcome = "Failed" if self.failing_tests else "Passed"
        cases = [
            TestCaseResult(n, outcome, "Expected 1 but was 2" if self.failing_tests else "")
            for n in names
        ]
        run = TestRun(StepResult("test", True, 0, 0.0), True, cases=cases, total=len(cases))
        run.passed = sum(c.outcome == "Passed" for c in cases)
        run.failed = len(cases) - run.passed
        return run


def regex_indexer(repo: Path, folder: str, files: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for f in files:
        p = repo / f
        if not p.is_file() or not f.endswith(".cs"):
            continue
        text = p.read_text()
        cls = _CLASS.search(text)
        for m in _METHOD.finditer(text):
            args = [a for a in m.group(2).split(",") if a.strip()]
            out[f"{cls.group(1) if cls else '?'}::{m.group(1)}"] = len(args)
    return out


EXPORT_FIX = [
    (
        "replace_in_file",
        {
            "path": "Shop.Export/OrderExporter.cs",
            "old": "using System.Web.Script.Serialization;",
            "new": "using System.Text.Json;",
        },
    ),
    (
        "replace_in_file",
        {
            "path": "Shop.Export/OrderExporter.cs",
            "old": "new JavaScriptSerializer().Serialize(payload)",
            "new": "JsonSerializer.Serialize(payload)",
        },
    ),
    (
        "replace_in_file",
        {
            "path": "Shop.Export/OrderExporter.cs",
            "old": "new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(json)",
            "new": "JsonSerializer.Deserialize<Dictionary<string, object>>(json)",
        },
    ),
]


def make(
    tmp: Path, worker: Any, sandbox: Any = None, **cfg: Any
) -> tuple[Migrator, MemoryJobStore]:
    m = load_manifest(MANIFEST, tmp / "ws")
    spec = m.repos[0]
    root = m.repo_root(spec)
    projects = load_projects(root, parse_solution(root, "Shop.sln"))
    units = plan_units(spec.name, projects, None, {"Shop.Web/Shop.Web.csproj": ["webforms"]})
    ws = open_workspace(m, spec)
    store = MemoryJobStore()
    mig = Migrator(
        project=m.project,
        ws=ws,
        units=units,
        projects={p.path: p for p in projects},
        store=store,
        sandbox=sandbox or FakeSandbox(),
        worker=worker,
        indexer=regex_indexer,
        cfg=LoopConfig(**cfg),
    )
    return mig, store


def by_name(jobs: list[Job]) -> dict[str, Job]:
    return {j.name: j for j in jobs}


def test_plan_units_orders_leaves_first_and_gates() -> None:
    projects = load_projects(SRC, parse_solution(SRC, "Shop.sln"))
    units = plan_units("shop", projects, None, {"Shop.Web/Shop.Web.csproj": ["webforms"]})
    names = [u.name for u in units]
    assert names.index("Shop.Core") < names.index("Shop.Export") < names.index("Shop.Core.Tests")
    t = next(u for u in units if u.name == "Shop.Core.Tests")
    assert t.is_test and set(t.deps) == {
        "Shop.Core/Shop.Core.csproj",
        "Shop.Export/Shop.Export.csproj",
    }
    web = next(u for u in units if u.name == "Shop.Web")
    assert web.gate == "human" and web.gate_reasons == ["webforms"]
    assert slug("Shop.Core.Tests") == "shop-core-tests"


def test_full_loop_with_scripted_worker(tmp_path: Path) -> None:
    before = tree_hash(SRC)
    worker = ScriptedFixWorker({"Shop.Export": EXPORT_FIX})
    mig, _ = make(tmp_path, worker)
    jobs = by_name(asyncio.run(mig.run()))
    assert jobs["Shop.Core"].status == "verified"  # rung 2 credited by the test project
    assert jobs["Shop.Data"].status == "compiles"  # no test covers it: never "verified"
    assert jobs["Shop.Export"].status == "verified"
    assert jobs["Shop.Export"].attempts == 1
    assert jobs["Shop.Core.Tests"].status == "verified"
    assert jobs["Shop.Web"].status == "gated"
    assert [t.unit_name for t in worker.calls] == ["Shop.Export"]
    assert worker.calls[0].goal == "build"
    assert any("System.Web" in m for m in worker.calls[0].context["missing"])
    assert worker.calls[0].context["errors"]
    # the client's tree was only read
    assert tree_hash(SRC) == before
    # migrated code is on the migration branch, the cutoff is untouched
    mirror = mig.ws.mirror
    assert "JsonSerializer" in git(["show", f"{MIGRATION}:Shop.Export/OrderExporter.cs"], mirror)
    assert "JavaScriptSerializer" in git(["show", f"{CUTOFF}:Shop.Export/OrderExporter.cs"], mirror)
    assert "net10.0" in git(["show", f"{MIGRATION}:Shop.Core/Shop.Core.csproj"], mirror)
    assert git(["show", f"{MIGRATION}:Shop.Web/Shop.Web.csproj"], mirror).count("v4.") >= 1
    # evidence for every unit that ran
    ev = mig.evidence_dir
    for s in ("shop-core", "shop-data", "shop-export", "shop-core-tests"):
        assert (ev / f"{s}.json").is_file() and (ev / f"{s}.md").is_file()
    md = (ev / "shop-core.md").read_text()
    assert "covered by Shop.Core.Tests" in md
    assert "not run" in (ev / "shop-data.md").read_text()


def test_without_worker_failed_unit_blocks_dependents(tmp_path: Path) -> None:
    mig, _ = make(tmp_path, None)
    jobs = by_name(asyncio.run(mig.run()))
    assert jobs["Shop.Export"].status == "failed"
    assert "no fix worker" in jobs["Shop.Export"].detail
    assert jobs["Shop.Core.Tests"].status == "blocked"
    assert jobs["Shop.Core"].status == "compiles"  # its test project never ran
    branches = git(["branch", "--list", "lma/*"], mig.ws.mirror)
    assert "lma/unit/shop-export" in branches
    # a failed unit is not merged
    assert "JavaScriptSerializer" in git(
        ["show", f"{MIGRATION}:Shop.Export/OrderExporter.cs"], mig.ws.mirror
    )


class IdleWorker:
    backend, model = "idle", "none"

    def __init__(self, cost: float = 0.0) -> None:
        self.n = 0
        self.cost = cost

    async def fix(self, task: FixTask, tools: UnitTools) -> FixResult:
        self.n += 1
        return FixResult(summary="did nothing", cost_usd=self.cost, model=self.model)


def test_no_progress_stops_early(tmp_path: Path) -> None:
    w = IdleWorker()
    mig, _ = make(tmp_path, w, only={"Shop.Core", "Shop.Export"}, max_attempts=5)
    jobs = by_name(asyncio.run(mig.run()))
    assert jobs["Shop.Export"].status == "failed"
    assert w.n == 1 and "no progress" in jobs["Shop.Export"].detail


def test_budget_caps_attempts(tmp_path: Path) -> None:
    class Flaky(IdleWorker):
        async def fix(self, task: FixTask, tools: UnitTools) -> FixResult:
            # changes something each time (so it is progress-free only by score)
            tools.call(
                "replace_in_file",
                {"path": "Shop.Export/OrderExporter.cs", "old": "namespace", "new": "namespace"},
            )
            return await super().fix(task, tools)

    w = IdleWorker(cost=2.5)
    mig, _ = make(
        tmp_path,
        w,
        only={"Shop.Core", "Shop.Export"},
        unit_budget_usd=3.0,
        run_budget_usd=3.0,
        max_attempts=5,
    )
    jobs = by_name(asyncio.run(mig.run()))
    assert jobs["Shop.Export"].status == "failed"
    assert jobs["Shop.Export"].cost_usd == 2.5


def test_failing_tests_go_back_to_the_agent_with_failures(tmp_path: Path) -> None:
    worker = ScriptedFixWorker({"Shop.Export": EXPORT_FIX})
    mig, _ = make(tmp_path, worker, sandbox=FakeSandbox(failing_tests=True), max_attempts=2)
    jobs = by_name(asyncio.run(mig.run()))
    assert jobs["Shop.Core.Tests"].status == "failed"
    t = [c for c in worker.calls if c.unit_name == "Shop.Core.Tests"]
    assert t and t[0].goal == "tests" and t[0].context["failures"]
    # the test unit may edit the code under test, not other units
    assert jobs["Shop.Core"].status == "compiles"  # no credit from failing tests


def test_guard_fires_when_agent_deletes_a_method(tmp_path: Path) -> None:
    cut = [
        *EXPORT_FIX,
        (
            "replace_in_file",
            {
                "path": "Shop.Export/OrderExporter.cs",
                "old": "public Order FromJson(string json)",
                "new": "private Order FromJsonOld(string json)",
            },
        ),
    ]
    worker = ScriptedFixWorker({"Shop.Export": cut})
    mig, _ = make(tmp_path, worker, only={"Shop.Core", "Shop.Export"})
    jobs = by_name(asyncio.run(mig.run()))
    assert jobs["Shop.Export"].status == "needs-review"
    assert "legacy method(s) missing" in jobs["Shop.Export"].detail


def test_test_edits_are_flagged(tmp_path: Path) -> None:
    worker = ScriptedFixWorker(
        {
            "Shop.Export": EXPORT_FIX,
            "Shop.Core.Tests": [
                (
                    "replace_in_file",
                    {
                        "path": "Shop.Core.Tests/OrderExporterTests.cs",
                        "old": "Assert.AreEqual(3, order.Id);",
                        "new": "",
                    },
                )
            ],
        }
    )
    mig, _ = make(tmp_path, worker, sandbox=_FailOnce())
    jobs = by_name(asyncio.run(mig.run()))
    assert jobs["Shop.Core.Tests"].status == "needs-review"
    assert "tests weakened" in jobs["Shop.Core.Tests"].detail
    assert jobs["Shop.Core"].status == "compiles"  # a weakened test run gives no credit


class _FailOnce(FakeSandbox):
    """The test project's first test run fails, later runs pass."""

    def test(self, tree: Path, project: str, results_dir: str = ".lma/test") -> TestRun:
        self.failing_tests = not any(c == ("test", project) for c in self.calls)
        return super().test(tree, project, results_dir)


def test_rerun_skips_finished_units_and_resumes(tmp_path: Path) -> None:
    worker = ScriptedFixWorker({"Shop.Export": EXPORT_FIX})
    mig, store = make(tmp_path, worker)
    asyncio.run(mig.run())
    sb = FakeSandbox()
    mig.sandbox = sb  # type: ignore[assignment]
    # a crash left one unit in progress: it is run again, finished ones are skipped
    j = asyncio.run(store.get(mig.project, "shop", "Shop.Data/Shop.Data.csproj"))
    assert j is not None
    j.status = "in-progress"
    asyncio.run(store.put(j))
    jobs = by_name(asyncio.run(mig.run()))
    assert jobs["Shop.Data"].status == "compiles"
    assert {p for _, p in sb.calls} == {"Shop.Data/Shop.Data.csproj"}


def test_approval_lets_a_gated_unit_run(tmp_path: Path) -> None:
    mig, _ = make(tmp_path, None, approved={"Shop.Web": "yash"}, only={"Shop.Core", "Shop.Web"})
    jobs = by_name(asyncio.run(mig.run()))
    assert jobs["Shop.Web"].approved_by == "yash"
    assert jobs["Shop.Web"].status in {"compiles", "failed"}


@pytest.mark.parametrize("path", ["../x.cs", "/etc/passwd", "Shop.Core/bin/x.cs", ".git/config"])
def test_tools_refuse_paths_outside(tmp_path: Path, path: str) -> None:
    mig, _ = make(tmp_path, None)
    tree = mig.ws.worktree("t")
    tools = UnitTools(
        tree,
        "",
        mig.ws.legacy_checkout(),
        ["Shop.Export"],
        "Shop.Export/Shop.Export.csproj",
        [],
        FakeSandbox(),
    )  # type: ignore[arg-type]
    res = tools.call("write_file", {"path": path, "content": "x"})
    assert res.get("error")


def test_tools_scope_redaction_and_restore_flag(tmp_path: Path) -> None:
    mig, _ = make(tmp_path, None)
    tree = mig.ws.worktree("t")
    tools = UnitTools(
        tree,
        "",
        mig.ws.legacy_checkout(),
        ["Shop.Export"],
        "Shop.Export/Shop.Export.csproj",
        [],
        FakeSandbox(),
    )  # type: ignore[arg-type]
    assert (
        "outside this unit"
        in tools.call("write_file", {"path": "Shop.Core/X.cs", "content": "x"})["error"]
    )
    assert (
        "only source"
        in tools.call("write_file", {"path": "Shop.Export/run.sh", "content": "x"})["error"]
    )
    web = tools.call("read_file", {"path": "Shop.Web/Web.config"})
    assert "[REDACTED" in web["text"] and web["redactions"] >= 1
    assert (
        "REDACTED"
        in tools.call("write_file", {"path": "Shop.Export/a.cs", "content": "[REDACTED:secret]"})[
            "error"
        ]
    )
    tools.restore_needed = False
    tools.call(
        "replace_in_file",
        {
            "path": "Shop.Export/Shop.Export.csproj",
            "old": "<Project ",
            "new": "<Project ",
            "count": 0,
        },
    )
    assert tools.restore_needed
    legacy = tools.call("read_file", {"path": "Shop.Export/OrderExporter.cs", "legacy": True})
    assert "JavaScriptSerializer" in legacy["text"]
    hits = tools.call("search", {"pattern": "JavaScriptSerializer"})["hits"]
    assert any(h.startswith("Shop.Export/OrderExporter.cs:") for h in hits)
    assert tools.call("nope", {})["error"].startswith("unknown tool")
    assert tools.call("read_file", {"pathx": 1})["error"].startswith("bad arguments")
    assert len(tools.log.calls) >= 8


def test_job_rows_from_a_deleted_workspace_are_not_trusted(tmp_path: Path) -> None:
    worker = ScriptedFixWorker({"Shop.Export": EXPORT_FIX})
    mig, store = make(tmp_path, worker, only={"Shop.Core"})
    asyncio.run(mig.run())
    j = asyncio.run(store.get(mig.project, "shop", "Shop.Core/Shop.Core.csproj"))
    assert j is not None and j.status == "compiles" and mig.ws.has_commit(j.commit)
    j.commit = "0" * 40  # as if the workspace had been recreated
    asyncio.run(store.put(j))
    sb = FakeSandbox()
    mig.sandbox = sb  # type: ignore[assignment]
    asyncio.run(mig.run())
    assert ("build", "Shop.Core/Shop.Core.csproj") in sb.calls
