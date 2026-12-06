# ruff: noqa: E501
"""Deterministic parts of Mode A: B1 upgrade, build-log / TRX parsing, guards, ladder,
evidence, job store, workspace."""

from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path

import pytest

from lma.adapters.dotnet.projects import load_projects, parse_project, parse_solution
from lma.gateway.redact import redact
from lma.ingest.manifest import load_manifest
from lma.migrate.jobs import Job, MemoryJobStore
from lma.migrate.sandbox import parse_diagnostics, parse_trx
from lma.migrate.units import is_test_project
from lma.migrate.workspace import CUTOFF, LEGACY, MIGRATION, git, open_workspace
from lma.paths.b1_dotnet10.upgrade import upgrade_project
from lma.verification.evidence import render, write_evidence
from lma.verification.guards import compare, method_index
from lma.verification.guards import test_counts as count_tests
from lma.verification.ladder import Ladder, status_for

FIX = Path(__file__).parents[1] / "fixtures" / "dotnet"
SRC = FIX / "migrate-solution"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    dst = tmp_path / "repo"
    shutil.copytree(SRC, dst)
    return dst


def _proj(repo: Path, name: str):  # type: ignore[no-untyped-def]
    return next(p for p in load_projects(repo, parse_solution(repo, "Shop.sln")) if p.name == name)


# ---------------------------------------------------------------- B1 upgrade
def test_upgrade_library_to_sdk_style(repo: Path) -> None:
    p = _proj(repo, "Shop.Core")
    res = upgrade_project(repo, p, is_test=False)
    text = (repo / p.path).read_text()
    assert '<Project Sdk="Microsoft.NET.Sdk">' in text and "<TargetFramework>net10.0<" in text
    assert "<EnableDefaultItems>false</EnableDefaultItems>" in text
    after = parse_project(repo, p.path)
    assert sorted(after.files) == sorted(p.files)  # same compile list
    assert res.changes and not res.missing


def test_upgrade_maps_sqlclient_and_configuration(repo: Path) -> None:
    p = _proj(repo, "Shop.Data")
    res = upgrade_project(repo, p, is_test=False)
    assert res.packages.get("Microsoft.Data.SqlClient") == "6.1.8"
    assert res.packages.get("System.Configuration.ConfigurationManager") == "10.0.15"
    src = (repo / "Shop.Data/OrderStore.cs").read_text()
    assert "Microsoft.Data.SqlClient" in src and "System.Data.SqlClient" not in src
    assert any("Encrypt=true" in n for n in res.notes)


def test_upgrade_flags_what_has_no_mapping(repo: Path) -> None:
    p = _proj(repo, "Shop.Export")
    res = upgrade_project(repo, p, is_test=False)
    assert any(m.startswith("System.Web.Extensions") for m in res.missing)
    text = (repo / p.path).read_text()
    assert "<GenerateAssemblyInfo>false</GenerateAssemblyInfo>" in text  # AssemblyInfo.cs kept


def test_upgrade_test_project_gets_test_sdk_and_nunit3(repo: Path) -> None:
    p = _proj(repo, "Shop.Core.Tests")
    assert is_test_project(p)
    res = upgrade_project(repo, p, is_test=True)
    assert res.packages["NUnit"] == "3.14.0"
    assert res.packages["NUnit3TestAdapter"] == "4.6.0"
    assert res.packages["Microsoft.NET.Test.Sdk"] == "17.12.0"
    text = (repo / p.path).read_text()
    assert "HintPath" not in text and "packages.config" not in text
    assert '<ProjectReference Include="..\\Shop.Core\\Shop.Core.csproj"' in text


def test_upgrade_web_config_to_appsettings(repo: Path) -> None:
    p = _proj(repo, "Shop.Web")
    upgrade_project(repo, p, is_test=False)
    data = json.loads((repo / "Shop.Web/appsettings.json").read_text())
    assert data["ConnectionStrings"]["Shop"].startswith("Server=.;Database=Shop")
    assert data["AppSettings"]["PartnerFeedUrl"] == "https://partner.example/feed"
    assert "Microsoft.NET.Sdk.Web" in (repo / p.path).read_text()
    assert (repo / "Shop.Web/Web.config").is_file()  # never deleted


# ---------------------------------------------------------------- sandbox parsing
LOG = """
  Determining projects to restore...
/w/Shop.Export/OrderExporter.cs(2,18): error CS0234: The type or namespace name 'Script' does not exist in the namespace 'System.Web' [/w/Shop.Export/Shop.Export.csproj]
/w/Shop.Export/OrderExporter.cs(2,18): error CS0234: The type or namespace name 'Script' does not exist in the namespace 'System.Web' [/w/Shop.Export/Shop.Export.csproj]
/w/Shop.Data/OrderStore.cs(9,13): warning CS0618: 'X' is obsolete [/w/Shop.Data/Shop.Data.csproj]
/usr/share/dotnet/sdk/10.0.100/NuGet.targets(1,1): error NU1101: Unable to find package Foo. [/w/a.csproj]
CSC : error CS5001: Program does not contain a static 'Main' method [/w/a.csproj]
"""


def test_parse_diagnostics_dedups_and_relativises(tmp_path: Path) -> None:
    errors, warnings = parse_diagnostics(LOG, tmp_path)
    assert [e.code for e in errors] == ["CS0234", "NU1101", "CS5001"]
    assert errors[0].file == "Shop.Export/OrderExporter.cs" and errors[0].line == 2
    assert errors[2].file == "CSC" and errors[2].line == 0
    assert [w.code for w in warnings] == ["CS0618"]


TRX = """<?xml version="1.0" encoding="utf-8"?>
<TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010">
  <Results>
    <UnitTestResult testName="B" outcome="Failed"><Output><ErrorInfo><Message>Expected: 1
  But was: 2</Message></ErrorInfo></Output></UnitTestResult>
    <UnitTestResult testName="A" outcome="Passed" />
    <UnitTestResult testName="C" outcome="NotExecuted" />
  </Results>
</TestRun>"""


def test_parse_trx(tmp_path: Path) -> None:
    f = tmp_path / "r.trx"
    f.write_text(TRX)
    cases = parse_trx(f)
    assert [(c.name, c.outcome) for c in cases] == [
        ("A", "Passed"),
        ("B", "Failed"),
        ("C", "NotExecuted"),
    ]
    assert "But was: 2" in cases[1].message


# ---------------------------------------------------------------- guards
def _w(root: Path, rel: str, text: str) -> None:
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(text)


TEST_SRC = """[TestFixture] public class T {
  [Test] public void A() { Assert.AreEqual(1, 1); Assert.IsTrue(true); }
  [TestCase(1)] [TestCase(2)] public void B(int x) { Assert.That(x > 0); }
}"""


def test_guards_clean_when_nothing_lost(tmp_path: Path) -> None:
    old, new = tmp_path / "old", tmp_path / "new"
    for r in (old, new):
        _w(r, "P/T.cs", TEST_SRC)
        _w(r, "P/C.cs", "class C { }")
    rep = compare(old, new, ["P/T.cs", "P/C.cs"], ["P/T.cs", "P/C.cs"], {"C::M": 1}, {"C::M": 1})
    assert rep.fired == []


def test_guards_catch_cheating(tmp_path: Path) -> None:
    old, new = tmp_path / "old", tmp_path / "new"
    _w(old, "P/T.cs", TEST_SRC)
    _w(
        new,
        "P/T.cs",
        TEST_SRC.replace("Assert.IsTrue(true); ", "")
        .replace("[TestCase(2)] ", "")
        .replace("[Test]", '[Test, Ignore("x")]'),
    )
    _w(old, "P/C.cs", "class C { void M() {} }")
    _w(new, "P/C.cs", "#if false\nclass C { void M() {} }\n#endif\n#pragma warning disable\n")
    rep = compare(
        old,
        new,
        ["P/T.cs", "P/C.cs", "P/Gone.cs"],
        ["P/T.cs", "P/C.cs"],
        {"C::M": 0, "C::N": 2},
        {"C::M": 1},
    )
    assert rep.missing_methods == ["C::N"]
    assert rep.arity_changed == ["C::M: 0 -> 1 parameter(s)"]
    assert rep.compile_dropped == ["P/Gone.cs"]
    assert rep.test_files_changed == ["P/T.cs"]
    joined = " ".join(rep.tests_weakened)
    assert "asserts 3 -> 2" in joined and "cases 2 -> 1" in joined and "skipped" in joined
    assert len(rep.code_switched_off) == 2
    assert len(rep.fired) == 5


def test_pragma_with_codes_is_not_blanket(tmp_path: Path) -> None:
    old, new = tmp_path / "old", tmp_path / "new"
    _w(old, "C.cs", "class C {}")
    _w(new, "C.cs", "#pragma warning disable CS0618\nclass C {}")
    assert compare(old, new, ["C.cs"], ["C.cs"], {}, {}).fired == []


def test_method_index_and_counts() -> None:
    side = {
        "files": [
            {
                "path": "P/A.cs",
                "types": [
                    {
                        "namespace": "N",
                        "name": "A",
                        "methods": [
                            {"name": "M", "parameters": [1]},
                            {"name": "M", "parameters": [1, 2]},
                        ],
                    }
                ],
            },
            {
                "path": "Q/B.cs",
                "types": [{"name": "B", "methods": [{"name": "X", "parameters": []}]}],
            },
        ]
    }
    assert method_index(side, "P") == {"N.A::M": 1, "N.A::M#2": 2}
    assert count_tests(TEST_SRC) == {"tests": 1, "cases": 2, "asserts": 3, "skips": 0}


# ---------------------------------------------------------------- ladder + evidence
def test_status_is_never_stronger_than_the_checks() -> None:
    lad = Ladder.new()
    assert status_for(lad, []) == "failed"  # nothing ran
    lad.record(1, True, "ok")
    assert status_for(lad, []) == "compiles"
    assert status_for(lad, ["x"]) == "needs-review"
    lad.record(2, False, "1 failed")
    assert status_for(lad, []) == "failed"
    lad.record(2, True, "3/3")
    assert status_for(lad, []) == "verified"
    assert sum(r.ran for r in lad.rungs) == 2
    assert all(r.reason for r in lad.rungs if not r.ran)


def test_evidence_renders_only_what_ran(tmp_path: Path) -> None:
    lad = Ladder.new()
    lad.record(1, True, "0 error(s)")
    ev = {
        "unit": {"name": "U", "repo": "r", "path": "U/U.csproj", "kind": "library"},
        "project": "p",
        "status": "compiles",
        "ladder": lad.as_list(),
        "guards": {"fired": [], "methods_legacy": 2, "methods_migrated": 2},
        "deterministic": {
            "changes": [{"path": "U/U.csproj", "kind": "csproj", "detail": "SDK"}],
            "notes": [],
            "missing": ["X: none"],
        },
        "attempts": [{"n": 1, "errors_before": 3, "errors_after": 0, "summary": "ported X"}],
        "build": {"ok": True, "errors": [], "warnings": []},
        "changed_files": ["U/a.cs"],
    }
    j, m = write_evidence(tmp_path, "u", ev)
    md = m.read_text()
    assert json.loads(j.read_text())["status"] == "compiles"
    assert "| 1 | builds on .NET 10 in the sandbox | passed |" in md
    assert md.count("| not run |") == 6
    assert "left for the agent: X: none" in md and "attempt 1: errors before 3, after 0" in md
    assert render(ev) == md


# ---------------------------------------------------------------- jobs + workspace
def test_memory_job_store_roundtrip() -> None:
    s = MemoryJobStore()
    asyncio.run(s.put(Job("p", "r", "u1", "U1", status="compiles")))
    asyncio.run(s.put(Job("p", "r", "u0", "U0")))
    j = asyncio.run(s.get("p", "r", "u1"))
    assert j is not None and j.status == "compiles"
    j.status = "verified"  # a copy: the store is not changed behind its back
    assert asyncio.run(s.get("p", "r", "u1")).status == "compiles"  # type: ignore[union-attr]
    assert [x.unit for x in asyncio.run(s.list("p"))] == ["u0", "u1"]
    with pytest.raises(ValueError):
        asyncio.run(s.put(Job("p", "r", "u2", "U2", status="done")))
    asyncio.run(s.delete_project("p"))
    assert asyncio.run(s.list("p")) == []


def test_workspace_branches_worktrees_and_merge(tmp_path: Path) -> None:
    m = load_manifest(FIX / "migrate-solution.manifest.yaml", tmp_path / "ws")
    ws = open_workspace(m, m.repos[0])
    assert ws.cutoff() == ws.head(MIGRATION) == ws.head(LEGACY)
    again = open_workspace(m, m.repos[0])  # idempotent
    assert again.cutoff() == ws.cutoff()
    t = ws.worktree("u")
    (t / "Shop.Core" / "New.cs").write_text("class N {}")
    (t / "Shop.Core" / "bin").mkdir()
    (t / "Shop.Core" / "bin" / "x.dll").write_text("x")
    c = ws.commit(t, "add N")
    assert c and ws.changed_files(t) == ["Shop.Core/New.cs"]  # bin/ ignored
    assert ws.commit(t, "nothing") is None
    head = ws.merge("u", "merge u")
    assert head == ws.head() != ws.cutoff()
    legacy = ws.legacy_checkout()
    assert not (legacy / "Shop.Core" / "New.cs").exists()
    assert git(["rev-parse", "HEAD"], legacy).strip() == ws.head(CUTOFF)
    fresh = ws.worktree("u", fresh=True)  # recreated from the migration branch
    assert (fresh / "Shop.Core" / "New.cs").exists()
    assert git(["config", "user.email"], ws.mirror).strip() == "lma@localhost"


def test_connection_string_passwords_are_redacted() -> None:
    r = redact('connectionString="Server=x;User Id=a;Password=hunter2;" pwd = s3cr3t ;')
    assert "hunter2" not in r.text and "s3cr3t" not in r.text and r.count == 2


def test_policy_guard_flags_binaryformatter_and_new_not_implemented(tmp_path: Path) -> None:
    from lma.paths.b1_dotnet10.upgrade import package_map
    from lma.verification.guards import policy_hits

    old, new = tmp_path / "old", tmp_path / "new"
    _w(old, "P/S.cs", "class S { void A() { throw new NotImplementedException(); } }")
    _w(
        new,
        "P/S.cs",
        "class S { void A() { throw new NotImplementedException(); } void B() { new BinaryFormatter(); } }",
    )
    _w(
        new,
        "P/P.csproj",
        '<PackageReference Include="System.Runtime.Serialization.Formatters" Version="10.0.0" />',
    )
    hits = policy_hits(package_map()["policy"], old, new, ["P/S.cs"], "P/P.csproj")
    assert [h.split(" ")[0] for h in hits] == ["binaryformatter", "formatters-compat-package"]
    _w(
        new,
        "P/S.cs",
        "class S { void A() { throw new NotImplementedException(); } void B() { throw new NotImplementedException(); } }",
    )
    _w(new, "P/P.csproj", "<Project />")
    assert [
        h.split(" ")[0]
        for h in policy_hits(package_map()["policy"], old, new, ["P/S.cs"], "P/P.csproj")
    ] == ["not-implemented"]
