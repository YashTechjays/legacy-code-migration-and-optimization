"""`lma ui-port` (lma/uiport) on the F2 fixtures with a fake sandbox, a fake render check and a
scripted worker: no Docker, no model. The live runs are recorded in docs/frontend-f2.md."""

from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path
from typing import Any

from lma.migrate.jobs import MemoryJobStore
from lma.migrate.sandbox import Diagnostic, StepResult
from lma.migrate.worker import ScriptedFixWorker
from lma.migrate.workspace import MIGRATION, git
from lma.paths.f2_razor.inventory import Inventory
from lma.uiport.render import PageCheck, RenderResult
from lma.uiport.routes import RouteMap, route_map
from lma.uiport.run import RUNG6_REASON, UiConfig, UiPorter, plan_ui

FIX = Path(__file__).parents[1] / "fixtures" / "dotnet"
MVC = FIX / "mvc-views"
VIEWS = [
    "Shop.Mvc/Views/Home/Contact.cshtml",
    "Shop.Mvc/Views/Home/Index.cshtml",
    "Shop.Mvc/Views/Home/Menu.cshtml",
    "Shop.Mvc/Views/Home/_Promo.cshtml",
    "Shop.Mvc/Views/Shared/_Layout.cshtml",
    "Shop.Mvc/Views/_ViewStart.cshtml",
]


def tree_hash(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(root).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()


NO_ACTION = "'IHtmlHelper<dynamic>' does not contain a definition for 'Action'"


class FakeSandbox:
    """The build fails while a view still calls a child action (no Html.Action on ASP.NET
    Core)."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def restore(self, tree: Path, project: str) -> StepResult:
        self.calls.append("restore")
        return StepResult("restore", True, 0, 0.0)

    def build(self, tree: Path, project: str) -> StepResult:
        self.calls.append("build")
        errors = [
            Diagnostic(f.relative_to(tree).as_posix(), 1, 1, "error", "CS1061", NO_ACTION)
            for f in sorted((tree / Path(project).parent).rglob("*.cshtml"))
            if "Html.Action(" in f.read_text()
        ]
        return StepResult("build", not errors, 1 if errors else 0, 0.0, errors)


class FakeRender:
    """Every crawled page renders with the inventory the legacy view promised, minus
    `drop` (kind, key) pairs."""

    def __init__(self, drop: tuple[str, str] | None = None) -> None:
        self.drop = drop
        self.runs = 0

    def run(self, *, expected: dict[str, Inventory], routes: RouteMap, **_: Any) -> RenderResult:
        self.runs += 1
        res = RenderResult(True, started=True)
        for view, inv in expected.items():
            pc = PageCheck("/" + view, 200, view, ok=True)
            if self.drop and self.drop[1] in inv.keys(self.drop[0]):
                pc.ok = False
                pc.missing = [{"kind": self.drop[0], "key": self.drop[1]}]
            res.pages.append(pc)
        return res


CHILD_ACTION_FIX = [
    (
        "replace_in_file",
        {
            "path": "Shop.Mvc/Views/Shared/_Layout.cshtml",
            "old": '@Html.Action("Menu", "Home")',
            "new": '@await Component.InvokeAsync("Menu")',
        },
    )
]


def make(
    tmp: Path, worker: Any, renderer: Any, manifest: str = "mvc-views", project: str = "Shop.Mvc"
) -> UiPorter:
    target = FIX / f"{manifest}.manifest.yaml"
    plan = plan_ui(target, project=project, solution=None, repo=None, workspace_root=tmp / "ws")
    return UiPorter(
        plan,
        store=MemoryJobStore(),
        sandbox=FakeSandbox(),  # type: ignore[arg-type]
        renderer=renderer,
        worker=worker,
        indexer=None,
        cfg=UiConfig(max_attempts=2),
    )


def test_routes_from_controllers() -> None:
    cs = [p.relative_to(MVC).as_posix() for p in (MVC / "Shop.Mvc").rglob("*.cs")]
    rm = route_map(MVC, "Shop.Mvc", cs, VIEWS)
    assert (rm.default_controller, rm.default_action) == ("Home", "Index")
    assert rm.seeds() == ["/", "/Home", "/Home/Contact"]  # Product needs an id; Menu: child action
    assert rm.resolve("/")[2] == "Shop.Mvc/Views/Home/Index.cshtml"
    assert rm.resolve("/Home/Product/7")[2] == "Shop.Mvc/Views/Home/Index.cshtml"  # View("Index")
    assert rm.resolve("/home/contact?x=1")[2] == "Shop.Mvc/Views/Home/Contact.cshtml"


def test_mvc_port_scripted_worker_needs_review(tmp_path: Path) -> None:
    before = tree_hash(MVC)
    worker = ScriptedFixWorker({"Shop.Mvc": CHILD_ACTION_FIX})
    render = FakeRender()
    porter = make(tmp_path, worker, render)
    job = asyncio.run(porter.run())
    # child action + HtmlHelper extension are human flags: never better than needs-review
    assert job.status == "needs-review", job.detail
    assert "need a person" in job.detail
    assert [t.goal for t in worker.calls] == ["build"] and job.attempts == 1
    assert worker.calls[0].context["errors"] and worker.calls[0].context["flags"]
    assert render.runs >= 1
    ladder = {r["n"]: r for r in job.data["ladder"]}
    assert ladder[1]["ran"] and ladder[1]["passed"]
    assert not ladder[6]["ran"] and ladder[6]["reason"] == RUNG6_REASON
    assert tree_hash(MVC) == before  # the fixture (client tree) was only read
    mirror = porter.ws.mirror
    layout = git(["show", f"{MIGRATION}:Shop.Mvc/Views/Shared/_Layout.cshtml"], mirror)
    assert "Component.InvokeAsync" in layout and "Scripts.Render" not in layout
    csproj = git(["show", f"{MIGRATION}:Shop.Mvc/Shop.Mvc.csproj"], mirror)
    assert "net10.0" in csproj and "_ViewImports.cshtml" in csproj
    ev = porter.ws.evidence_dir() / "ui-shop-mvc.md"
    md = ev.read_text()
    assert "Render check (new side only; this is not UI parity)" in md
    assert "Shop.Mvc/Views/Shared/_Layout.cshtml" in md.split("## Files changed")[1]


def test_mvc_port_render_guard_and_no_worker(tmp_path: Path) -> None:
    porter = make(tmp_path, None, FakeRender(drop=("field", "Email")))
    job = asyncio.run(porter.run())
    # no worker: the build fails on the child action, the unit is not merged
    assert job.status == "failed"
    assert "no fix worker" in job.detail or "checks failed" in job.detail


def test_mvc_port_render_failure_blocks_finish(tmp_path: Path) -> None:
    worker = ScriptedFixWorker({"Shop.Mvc": CHILD_ACTION_FIX})
    porter = make(tmp_path, worker, FakeRender(drop=("field", "Email")))
    job = asyncio.run(porter.run())
    assert job.status != "verified"
    assert any("render check" in g for g in job.data["guards_fired"])
    assert job.status in ("needs-review", "failed")


def test_webforms_goes_to_a_person(tmp_path: Path) -> None:
    porter = make(tmp_path, None, None, manifest="legacy-solution", project="Shop.Web")
    assert porter.plan.kind == "webforms"
    job = asyncio.run(porter.run())
    assert job.status == "gated"
    ladder = {r["n"]: r for r in job.data["ladder"]}
    assert not any(ladder[n]["ran"] for n in (1, 2, 6))
    branch = git(
        ["show", f"lma/unit/{porter.slug}:Shop.Web/Pages/Checkout.cshtml"], porter.ws.mirror
    )
    assert branch.startswith("@page")
    # drafts are not merged
    assert "Pages/Checkout.cshtml" not in git(
        ["ls-tree", "-r", "--name-only", MIGRATION], porter.ws.mirror
    )
    spec = (porter.ws.evidence_dir() / f"{porter.slug}-spec.md").read_text()
    assert "Checkout.aspx" in spec and "Page_Load" in spec
