# ruff: noqa: E501
"""Catch-up on legacy commits (Mode A) with the fake sandbox and a scripted worker."""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

from lma.adapters.dotnet.projects import load_projects, parse_solution
from lma.ingest.manifest import load_manifest
from lma.migrate.catchup import (
    CAUGHT_UP,
    PORTED,
    accept_schema,
    plan_catchup,
    render_catchup,
    run_catchup,
    sync_legacy,
)
from lma.migrate.jobs import MemoryJobStore
from lma.migrate.loop import LoopConfig, Migrator
from lma.migrate.units import plan_units
from lma.migrate.worker import ScriptedFixWorker
from lma.migrate.workspace import LEGACY, MIGRATION, git, open_workspace
from tests.unit.test_migrate_loop import EXPORT_FIX, FakeSandbox, regex_indexer

FIX = Path(__file__).parents[1] / "fixtures" / "dotnet"


def _setup(tmp: Path) -> tuple[Migrator, Path]:
    src = tmp / "src" / "migrate-solution"
    shutil.copytree(FIX / "migrate-solution", src)
    man = tmp / "src" / "manifest.yaml"
    man.write_text(
        "project: catchup\nrepos:\n  - name: shop\n    source: {type: local, path: migrate-solution}\n"
        "    language: dotnet\n"
    )
    m = load_manifest(man, tmp / "ws")
    spec = m.repos[0]
    projects = load_projects(src, parse_solution(src, "Shop.sln"))
    units = plan_units("shop", projects, None, {"Shop.Web/Shop.Web.csproj": ["webforms"]})
    mig = Migrator(
        project=m.project,
        ws=open_workspace(m, spec),
        units=units,
        projects={p.path: p for p in projects},
        store=MemoryJobStore(),
        sandbox=FakeSandbox(),
        worker=ScriptedFixWorker({"Shop.Export": EXPORT_FIX}),  # type: ignore[arg-type]
        indexer=regex_indexer,
        cfg=LoopConfig(),
    )
    asyncio.run(mig.run())
    return mig, src


def test_catchup_carries_ports_and_flags_schema(tmp_path: Path) -> None:
    mig, src = _setup(tmp_path)
    m = load_manifest(tmp_path / "src" / "manifest.yaml", tmp_path / "ws")
    # legacy moves on after the cutoff
    dp = src / "Shop.Core" / "DiscountPolicy.cs"
    dp.write_text(dp.read_text().replace("amount > 100m", "amount > 150m"))
    (src / "Shop.Core" / "Tax.cs").write_text(
        "namespace Shop.Core\n{\n    public class Tax\n    {\n"
        "        public decimal Vat(decimal x) { return x * 0.2m; }\n    }\n}\n"
    )
    csproj = src / "Shop.Core" / "Shop.Core.csproj"
    csproj.write_text(
        csproj.read_text().replace(
            '<Compile Include="Order.cs" />',
            '<Compile Include="Order.cs" />\n    <Compile Include="Tax.cs" />',
        )
    )
    web = src / "Shop.Web" / "Checkout.aspx.cs"
    web.write_text(web.read_text() + "\n// legacy fix\n")
    (src / "db").mkdir()
    (src / "db" / "002_add_tax.sql").write_text("ALTER TABLE orders ADD tax DECIMAL(10,2);\n")

    head = sync_legacy(m, m.repos[0], mig.ws)
    assert git(["rev-parse", LEGACY], mig.ws.mirror).strip() == head
    plan = asyncio.run(plan_catchup(mig.ws, mig.units, mig.store, mig.project))
    actions = {(i.name, i.action) for i in plan.items}
    assert ("Shop.Core", "port") in actions
    assert ("Shop.Web", "carry") in actions  # gated, never migrated: carried as is
    assert any(a == "schema" for _, a in actions)
    core = next(i for i in plan.items if i.name == "Shop.Core")
    assert set(core.files) == {
        "Shop.Core/DiscountPolicy.cs",
        "Shop.Core/Shop.Core.csproj",
        "Shop.Core/Tax.cs",
    }

    asyncio.run(run_catchup(mig, plan))
    mirror = mig.ws.mirror
    assert "amount > 150m" in git(["show", f"{MIGRATION}:Shop.Core/DiscountPolicy.cs"], mirror)
    assert "class Tax" in git(["show", f"{MIGRATION}:Shop.Core/Tax.cs"], mirror)
    migrated_csproj = git(["show", f"{MIGRATION}:Shop.Core/Shop.Core.csproj"], mirror)
    assert "net10.0" in migrated_csproj and 'Include="Tax.cs"' in migrated_csproj
    assert "legacy fix" in git(["show", f"{MIGRATION}:Shop.Web/Checkout.aspx.cs"], mirror)
    # the fake sandbox passes the covering tests, which credit the port: final status shown
    assert next(i for i in plan.items if i.name == "Shop.Core").outcome == "verified"
    # code is ported; the schema change waits for a person, so caught-up does not move
    assert git(["rev-parse", PORTED], mirror).strip() == head
    assert git(["rev-parse", CAUGHT_UP], mirror).strip() != head
    assert "a person" in next(i for i in plan.items if i.action == "schema").outcome
    retest = next(i for i in plan.items if i.action == "retest")
    assert (retest.name, retest.outcome) == ("Shop.Core.Tests", "verified")
    md = render_catchup(plan.as_dict())
    assert "| Shop.Core | port |" in md and "| schema |" in md

    # a second catch-up does not port the code again: only the schema is still pending
    again = asyncio.run(plan_catchup(mig.ws, mig.units, mig.store, mig.project))
    assert [(i.action, i.files) for i in again.items] == [("schema", ["db/002_add_tax.sql"])]
    sha = accept_schema(mig.ws, again.items[0].files, "reviewer")
    assert sha and git(["rev-parse", CAUGHT_UP], mirror).strip() == head
    assert "ADD tax" in git(["show", f"{MIGRATION}:db/002_add_tax.sql"], mirror)
    assert asyncio.run(plan_catchup(mig.ws, mig.units, mig.store, mig.project)).items == []


def test_nothing_to_catch_up(tmp_path: Path) -> None:
    mig, _ = _setup(tmp_path)
    m = load_manifest(tmp_path / "src" / "manifest.yaml", tmp_path / "ws")
    sync_legacy(m, m.repos[0], mig.ws)
    plan = asyncio.run(plan_catchup(mig.ws, mig.units, mig.store, mig.project))
    assert plan.items == [] and plan.base == plan.head
