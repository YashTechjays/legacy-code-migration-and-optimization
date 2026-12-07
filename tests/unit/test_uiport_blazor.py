"""`lma ui-port --target blazor` (lma/uiport/blazor.py) on the F2 fixtures with a fake sandbox,
a fake render check (pages + the Razor-views reference) and a scripted worker: no Docker, no
model. The live runs are in docs/evidence/f2-blazor/."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from lma.migrate.jobs import MemoryJobStore
from lma.migrate.sandbox import StepResult
from lma.migrate.worker import ScriptedFixWorker
from lma.migrate.workspace import MIGRATION, git
from lma.uiport.blazor import RUNG6_BLAZOR, BlazorPorter
from lma.uiport.render import PageCheck, RenderResult
from lma.uiport.run import UiConfig, plan_ui

FIX = Path(__file__).parents[1] / "fixtures" / "dotnet"
PAGE = '<html><body><form method="post"><input name="Email" /></form></body></html>'


class OkSandbox:
    def restore(self, tree: Path, project: str) -> StepResult:
        return StepResult("restore", True, 0, 0.0)

    def build(self, tree: Path, project: str) -> StepResult:
        return StepResult("build", True, 0, 0.0)


class FakeRender:
    """New side: one page with `new`; reference (Razor-views build): `ref`."""

    def __init__(self, new: str = PAGE, ref: str = PAGE) -> None:
        self.new, self.ref = new, ref
        self.snapshots = 0

    def run(self, **_: Any) -> RenderResult:
        res = RenderResult(True, started=True)
        res.pages.append(PageCheck("/Home/Contact", 200, "v", ok=True, renderer="blazor"))
        res.bodies["/Home/Contact"] = (200, self.new)
        return res

    def snapshot(self, *, urls: list[str], **_: Any) -> tuple[dict[str, tuple[int, str]], str]:
        self.snapshots += 1
        return {u: (200, self.ref) for u in urls}, ""


def make(
    tmp: Path,
    renderer: Any,
    worker: Any = None,
    reference: Path | None = None,
    manifest: str = "mvc-views",
    project: str = "Shop.Mvc",
) -> BlazorPorter:
    plan = plan_ui(
        FIX / f"{manifest}.manifest.yaml",
        project=project,
        solution=None,
        repo=None,
        workspace_root=tmp / "ws",
        area="ui-blazor",
    )
    if reference is None:
        reference = tmp / "ref-app"
        reference.mkdir()
    return BlazorPorter(
        plan,
        store=MemoryJobStore(),
        sandbox=OkSandbox(),  # type: ignore[arg-type]
        renderer=renderer,
        worker=worker,
        indexer=None,
        cfg=UiConfig(max_attempts=1),
        reference=reference,
    )


def test_blazor_port_structure_identical(tmp_path: Path) -> None:
    render = FakeRender()
    porter = make(tmp_path, render)
    assert porter.key == "mvc-views/f2-blazor" and porter.slug == "blazor-shop-mvc"
    assert porter.plan.ws.root.parent.name == "ui-blazor"
    job = asyncio.run(porter.run())
    # child action / extension helper / scripts go to a person: at best needs-review
    assert job.status == "needs-review", job.detail
    assert job.data["structure_ok"] is True and job.data["render_ok"] is True
    ladder = {r["n"]: r for r in job.data["ladder"]}
    assert ladder[1]["passed"] and not ladder[6]["ran"] and ladder[6]["reason"] == RUNG6_BLAZOR
    assert "NOT run against the legacy app" in RUNG6_BLAZOR
    assert render.snapshots == 1  # reference pages cached across checks
    md = (porter.ws.evidence_dir() / "blazor-shop-mvc.md").read_text()
    assert "## Structure comparison" in md and "1/1 page(s) structurally identical" in md
    assert "## What the fix worker changed" in md
    tree = git(["ls-tree", "-r", "--name-only", MIGRATION], porter.ws.mirror)
    assert "Shop.Mvc/Components/Layout/MainLayout.razor" in tree
    assert "Shop.Mvc/Views/Home/Contact.cshtml" not in tree


def test_blazor_port_structure_difference_goes_to_worker_and_guard(tmp_path: Path) -> None:
    dropped = PAGE.replace('<input name="Email" />', "")
    worker = ScriptedFixWorker({"Shop.Mvc": []})
    porter = make(tmp_path, FakeRender(new=dropped), worker=worker)
    job = asyncio.run(porter.run())
    assert job.status in ("needs-review", "failed")
    assert job.data["structure_ok"] is False
    assert any("structure differs" in g for g in job.data["guards_fired"])
    assert worker.calls and worker.calls[0].goal == "render"
    assert any("Email" in f for f in worker.calls[0].context["structure_failures"])


def test_blazor_port_without_reference_is_flagged(tmp_path: Path) -> None:
    porter = make(tmp_path, FakeRender(), reference=tmp_path / "missing")
    job = asyncio.run(porter.run())
    assert job.status == "needs-review"
    assert any("structure comparison not run" in g for g in job.data["guards_fired"])


def test_blazor_webforms_draft_is_gated(tmp_path: Path) -> None:
    porter = make(tmp_path, None, manifest="legacy-solution", project="Shop.Web")
    job = asyncio.run(porter.run())
    assert job.status == "gated"
    files = git(["ls-tree", "-r", "--name-only", f"lma/unit/{porter.slug}"], porter.ws.mirror)
    drafts = [f for f in files.splitlines() if "/Components/Drafts/" in f]
    assert drafts and all(f.endswith(".razor") for f in drafts)
    assert "Components/Drafts" not in git(
        ["ls-tree", "-r", "--name-only", MIGRATION], porter.ws.mirror
    )
