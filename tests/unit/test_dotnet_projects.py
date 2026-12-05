""".NET project structure (lma/adapters/dotnet/projects.py) on the fixture solution:
tests/fixtures/dotnet/legacy-solution/EXPECTED.md lists what must come out."""

from __future__ import annotations

from pathlib import Path

import pytest

from lma.adapters.dotnet.projects import (
    load_projects,
    parse_project,
    parse_solution,
    semantic_plan,
    to_ir,
)
from lma.adapters.dotnet.semantic import cache_path
from lma.ingest.manifest import load_manifest
from lma.ingest.nuget import best_lib, is_portable, lib_assemblies, normalize_version, package_dir
from lma.ir import EdgeKind, NodeKind

ROOT = Path(__file__).parents[1] / "fixtures" / "dotnet" / "legacy-solution"
R = "shop"


@pytest.fixture(scope="module")
def projects() -> dict[str, object]:
    return {p.name: p for p in load_projects(ROOT, parse_solution(ROOT, "Shop.sln"))}


def test_solution_lists_csharp_projects_only() -> None:
    assert parse_solution(ROOT, "Shop.sln") == [
        "Shop.Core/Shop.Core.csproj",
        "Shop.Data/Shop.Data.csproj",
        "Shop.Web/Shop.Web.csproj",
        "Shop.Services/Shop.Services.csproj",
    ]


def test_solution_path_must_stay_in_repo() -> None:
    with pytest.raises(ValueError, match="inside the repo"):
        parse_solution(ROOT, "../legacy-orders/LegacyOrders.csproj")


def test_projects_types_files_and_references(projects: dict[str, object]) -> None:
    core, data, web, svc = (
        projects[n] for n in ("Shop.Core", "Shop.Data", "Shop.Web", "Shop.Services")
    )
    assert [p.project_type for p in (core, data, web, svc)] == [
        "library",
        "library",
        "webforms",
        "wcf-service",
    ]
    assert core.tfm == "v4.8" and core.defines == ["DEBUG", "TRACE"]
    assert web.files == ["Shop.Web/Checkout.aspx.cs", "Shop.Web/Text.cs"]
    assert web.content == ["Shop.Web/Checkout.aspx", "Shop.Web/Web.config"]
    assert web.project_refs == ["Shop.Core/Shop.Core.csproj", "Shop.Data/Shop.Data.csproj"]
    refs = {r.name: r for r in web.references}
    assert refs["System.Web"].kind == "framework"
    assert refs["Newtonsoft.Json"].kind == "package"
    assert refs["Newtonsoft.Json"].package == "Newtonsoft.Json/13.0.3"
    acme = refs["Acme.Legacy"]
    assert (acme.kind, acme.path, acme.exists) == ("binary", "lib/Acme.Legacy.dll", False)
    assert [(k.id, k.version, k.via) for k in web.packages] == [
        ("Newtonsoft.Json", "13.0.3", "packages.config")
    ]


def test_module_and_package_graph(projects: dict[str, object]) -> None:
    g = to_ir(R, list(projects.values()))  # type: ignore[arg-type]
    mods = {n.name: n for n in g.by_kind(NodeKind.MODULE)}
    assert set(mods) == {"Shop.Core", "Shop.Data", "Shop.Web", "Shop.Services"}
    dep = {
        (g.nodes[e.src].name, g.nodes[e.dst].name if e.dst in g.nodes else e.dst)
        for e in g.edges_of(EdgeKind.DEPENDS_ON)
    }
    assert {
        ("Shop.Data", "Shop.Core"),
        ("Shop.Web", "Shop.Core"),
        ("Shop.Web", "Shop.Data"),
        ("Shop.Services", "Shop.Data"),
        ("Shop.Web", "Newtonsoft.Json"),
        ("Shop.Web", "Acme.Legacy"),
        ("Shop.Data", "System.Data"),
    } <= dep
    pkgs = {n.key: n for n in g.by_kind(NodeKind.PACKAGE)}
    assert pkgs["nuget:newtonsoft.json"].props["package_kind"] == "nuget"
    assert pkgs["binary:lib/Acme.Legacy.dll"].props["package_kind"] == "binary"
    web_files = {e.dst for e in g.edges_of(EdgeKind.CONTAINS) if e.src == mods["Shop.Web"].uid}
    assert web_files == {f"File:{R}:Shop.Web/Checkout.aspx.cs", f"File:{R}:Shop.Web/Text.cs"}


def test_bad_csproj_is_recorded_not_raised(tmp_path: Path) -> None:
    (tmp_path / "Bad").mkdir()
    (tmp_path / "Bad" / "Bad.csproj").write_text("<Project><PropertyGroup>")
    (tmp_path / "Out").mkdir()
    (tmp_path / "Out" / "Out.csproj").write_text(
        '<Project Sdk="Microsoft.NET.Sdk"><ItemGroup>'
        '<Compile Include="..\\..\\secret.cs" /><ProjectReference Include="..\\..\\x.csproj" />'
        "</ItemGroup></Project>"
    )
    bad = parse_project(tmp_path, "Bad/Bad.csproj")
    assert bad.errors and "unreadable csproj" in bad.errors[0]
    out = parse_project(tmp_path, "Out/Out.csproj")
    assert out.sdk_style and not out.project_refs and out.files == []
    assert any("outside the repo" in e for e in out.errors)


def test_sdk_style_globs_cs_files(tmp_path: Path) -> None:
    (tmp_path / "App" / "obj").mkdir(parents=True)
    (tmp_path / "App" / "App.csproj").write_text(
        '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net48</TargetFramework>'
        '</PropertyGroup><ItemGroup><Compile Remove="Skip.cs" /></ItemGroup></Project>'
    )
    for f in ("A.cs", "Skip.cs", "obj/Gen.cs"):
        (tmp_path / "App" / f).write_text("class X {}")
    p = parse_project(tmp_path, "App/App.csproj")
    assert p.tfm == "net48" and p.files == ["App/A.cs"]


def test_semantic_plan_lists_missing_packages(projects: dict[str, object], tmp_path: Path) -> None:
    pr = semantic_plan(list(projects.values()), src_root="/src", packages_dir=None)  # type: ignore[arg-type]
    assert pr.missing_packages == {"Shop.Web": ["Newtonsoft.Json 13.0.3 (not restored)"]}
    web = next(p for p in pr.plan["projects"] if p["name"] == "Shop.Web")
    assert web["project_refs"] == ["Shop.Core", "Shop.Data"] and web["references"] == []
    # with the package restored, its best lib folder is referenced through /pkgs
    lib = tmp_path / "newtonsoft.json.13.0.3" / "lib"
    for fw in ("net45", "netstandard2.0"):
        (lib / fw).mkdir(parents=True)
        (lib / fw / "Newtonsoft.Json.dll").write_bytes(b"MZ")
    pr2 = semantic_plan(list(projects.values()), src_root="/src", packages_dir=tmp_path)  # type: ignore[arg-type]
    web2 = next(p for p in pr2.plan["projects"] if p["name"] == "Shop.Web")
    assert web2["references"] == [
        {
            "path": "/pkgs/newtonsoft.json.13.0.3/lib/net45/Newtonsoft.Json.dll",
            "origin": "package",
            "package": "Newtonsoft.Json/13.0.3",
        }
    ]
    assert pr2.missing_packages == {}


def test_nuget_lookup(tmp_path: Path) -> None:
    assert normalize_version("1.02.0.0") == "1.2.0"
    assert normalize_version("4.5") == "4.5.0"
    assert normalize_version("2.0.0-Beta1+sha") == "2.0.0-beta1"
    (tmp_path / "foo.1.0.0" / "lib" / "net40").mkdir(parents=True)
    (tmp_path / "foo.1.0.0" / "lib" / "net40" / "Foo.dll").write_bytes(b"MZ")
    pkg = package_dir(tmp_path, "Foo", "1.0")
    assert pkg is not None and best_lib(pkg) is not None and not is_portable(pkg)
    (pkg / "lib" / "netstandard2.0").mkdir()
    assert is_portable(pkg)


def _pkg(root: Path, name: str, files: list[str]) -> Path:
    d = root / name
    for f in files:
        (d / f).parent.mkdir(parents=True, exist_ok=True)
        (d / f).write_bytes(b"MZ")
    (d / "lib").mkdir(parents=True, exist_ok=True)
    return d


@pytest.mark.parametrize(
    ("files", "folder", "dll"),
    [
        (["lib/net/A.dll"], "net", "A.dll"),  # unversioned .NET Framework folder
        (["lib/4.5/A.dll"], "net45", "A.dll"),  # bare version = .NET Framework (NuGet)
        (["lib/net40-client/A.dll"], "net40", "A.dll"),  # profile suffix
        (["lib/A.DLL"], "lib", "A.DLL"),  # root lib, upper-case extension
        (["lib/portable-net4+sl5+wp8/A.dll"], "portable-net4", "A.dll"),
        (["lib/net45/A.dll", "lib/portable-net45+win8/B.dll"], "net45", "A.dll"),
        (["lib/net20/A.dll", "lib/net45/B.dll"], "net45", "B.dll"),  # highest net4x first
    ],
)
def test_best_lib_follows_nuget_folder_rules(
    tmp_path: Path, files: list[str], folder: str, dll: str
) -> None:
    lib = best_lib(_pkg(tmp_path, "p.1.0.0", files))
    assert lib is not None and lib[0] == folder and [d.name for d in lib[1]] == [dll]


def test_packages_without_usable_lib(tmp_path: Path) -> None:
    tools = _pkg(tmp_path, "tools.1.0.0", ["lib/_._"])  # build/tools-only package
    assert best_lib(tools) is None and lib_assemblies(tools) == 0
    sl = _pkg(tmp_path, "sl.1.0.0", ["lib/sl5/A.dll", "lib/portable-win8+wp8/B.dll"])
    assert best_lib(sl) is None and lib_assemblies(sl) == 2  # assemblies, none for net48


def test_semantic_plan_skips_tools_packages_and_says_why(tmp_path: Path) -> None:
    proj = parse_project(ROOT, "Shop.Web/Shop.Web.csproj")
    pkgs = tmp_path / "packages"
    _pkg(pkgs, "newtonsoft.json.13.0.3", ["lib/_._"])
    assert semantic_plan([proj], src_root="/src", packages_dir=pkgs).missing_packages == {}
    (pkgs / "newtonsoft.json.13.0.3" / "lib" / "_._").unlink()
    _pkg(pkgs, "newtonsoft.json.13.0.3", ["lib/sl5/N.dll"])
    pr = semantic_plan([proj], src_root="/src", packages_dir=pkgs)
    assert pr.missing_packages == {"Shop.Web": ["Newtonsoft.Json 13.0.3 (no .NET Framework lib)"]}
    pr = semantic_plan([proj], src_root="/src", packages_dir=tmp_path / "none")
    assert pr.missing_packages == {"Shop.Web": ["Newtonsoft.Json 13.0.3 (not restored)"]}


def test_semantic_cache_is_keyed_on_commit_plan_and_image() -> None:
    m = load_manifest(ROOT.parent / "legacy-solution.manifest.yaml")
    plan = {"projects": [{"name": "A"}]}
    a = cache_path(m, R, "a" * 40, plan, "sha256:1")
    assert a is not None and a == cache_path(m, R, "a" * 40, plan, "sha256:1")
    assert a != cache_path(m, R, "a" * 40, plan, "sha256:2")  # rebuilt sidecar
    assert a != cache_path(m, R, "b" * 40, plan, "sha256:1")
    assert a != cache_path(m, R, "a" * 40, {"projects": []}, "sha256:1")
    assert cache_path(m, R, "a" * 40, plan, None) is None  # image unknown: no cache
    assert cache_path(m, R, None, plan, "sha256:1") is None


def _write(root: Path, rel: str, text: str) -> None:
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(text)


CSPROJ = """<Project ToolsVersion="15.0" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
  <ItemGroup>
    <Compile Include="Sub\\Thing.CS" />
    <Reference Include="Legacy"><HintPath>..\\LIB\\legacy.dll</HintPath></Reference>
  </ItemGroup>
  <ItemGroup>
    <ProjectReference Include="..\\Lib.WarmUp\\Lib.Warmup.csproj" />
    <ProjectReference Include="..\\Gone\\Gone.csproj" />
  </ItemGroup>
</Project>"""


def test_paths_resolve_case_insensitively_like_msbuild_on_windows(tmp_path: Path) -> None:
    _write(tmp_path, "App/App.csproj", CSPROJ)
    _write(tmp_path, "App/sub/thing.cs", "class T {}")
    _write(tmp_path, "lib/Legacy.dll", "MZ")
    _write(tmp_path, "Lib.Warmup/Lib.Warmup.csproj", "<Project />")
    _write(tmp_path, "All.sln", 'Project("{X}") = "App", "APP\\app.csproj", "{1}"\nEndProject\n')
    assert parse_solution(tmp_path, "All.sln") == ["App/App.csproj"]
    p = parse_project(tmp_path, "App/App.csproj")
    assert p.files == ["App/sub/thing.cs"]  # the path as it is on disk
    assert p.project_refs == ["Lib.Warmup/Lib.Warmup.csproj", "Gone/Gone.csproj"]
    assert p.errors == ["project reference not found: ..\\Gone\\Gone.csproj"]
    ref = next(r for r in p.references if r.name == "Legacy")
    assert (ref.kind, ref.path, ref.exists) == ("binary", "lib/Legacy.dll", True)
    # a reference to a project outside the plan stays in it, by name, so the sidecar
    # reports it as missing instead of compiling without it in silence
    plan = semantic_plan([p], src_root="/src", packages_dir=None).plan
    assert plan["projects"][0]["project_refs"] == ["Lib.Warmup", "Gone"]


def test_enable_default_items_false_turns_off_default_compile_items(tmp_path: Path) -> None:
    (tmp_path / "A").mkdir()
    (tmp_path / "A" / "A.csproj").write_text(
        '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><EnableDefaultItems>false'
        '</EnableDefaultItems></PropertyGroup><ItemGroup><Compile Include="X.cs" />'
        "</ItemGroup></Project>"
    )
    for n in ("X.cs", "Y.cs"):
        (tmp_path / "A" / n).write_text("class C {}")
    assert parse_project(tmp_path, "A/A.csproj").files == ["A/X.cs"]
