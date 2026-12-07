"""F2 Blazor checks end to end on the MVC views fixture: rule pack, .NET 10 build, render check
(the page must come from a component) and the HTML structure comparison, plus the negative
controls: a dropped form field and a wrong @page route must fail.

The backend port (Mode A's job, or the fix worker's) is stood in for by a small hand port
of the fixture's C#. The structure reference is the Razor-views build named by
LMA_F2_BLAZOR_REFERENCE (the app folder of an `lma ui-port` Razor-views run of this
fixture) when set, else the unmutated Blazor build itself. Needs Docker and the .NET 10 SDK
image; containers are named lma-f2-blz-test-*. Run with `pytest -m "" <this file>`.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from lma.adapters.dotnet.projects import parse_project
from lma.migrate.sandbox import DotnetSandbox
from lma.paths.b1_dotnet10.upgrade import upgrade_project
from lma.paths.f2_blazor.convert import convert_blazor
from lma.paths.f2_razor.convert import find_views
from lma.uiport.blazor import BLAZOR_HEADER
from lma.uiport.render import RenderCheck, RenderResult
from lma.uiport.routes import route_map
from lma.uiport.run import expected_inventories
from lma.uiport.structure import StructureResult, compare

pytestmark = pytest.mark.integration

MVC = Path(__file__).parents[1] / "fixtures" / "dotnet" / "mvc-views"
PROJ = "Shop.Mvc/Shop.Mvc.csproj"
PREFIX = "lma-f2-blz-test"


def _hand_port(repo: Path) -> None:
    """What Mode A does for this fixture's C# (stand-in, not under test)."""
    d = repo / "Shop.Mvc"
    (d / "Helpers/HtmlExtensions.cs").write_text(
        "using System.Web;\nusing Microsoft.AspNetCore.Html;\n"
        "using Microsoft.AspNetCore.Mvc.Rendering;\nnamespace Shop.Mvc.Helpers\n{\n"
        "    public static class HtmlExtensions\n    {\n"
        "        public static IHtmlContent Badge(this IHtmlHelper html, string text)\n        {\n"
        '            return new HtmlString("<span class=\\"badge\\">" + '
        'HttpUtility.HtmlEncode(text) + "</span>");\n'
        "        }\n    }\n}\n",
        encoding="utf-8",
    )
    hc = (d / "Controllers/HomeController.cs").read_text(encoding="utf-8")
    hc = hc.replace(
        "using System.Web.Mvc;",
        "using Microsoft.AspNetCore.Mvc;\nusing Microsoft.AspNetCore.Mvc.Rendering;",
    ).replace("[ChildActionOnly]", "[NonAction]")  # child action: called through the bridge
    (d / "Controllers/HomeController.cs").write_text(hc, encoding="utf-8")
    pj = (d / "Shop.Mvc.csproj").read_text(encoding="utf-8")
    for f in ("BundleConfig", "RouteConfig"):
        pj = pj.replace(f'<Compile Include="App_Start\\{f}.cs" />', "")
    (d / "Shop.Mvc.csproj").write_text(pj, encoding="utf-8")


@pytest.fixture(scope="module")
def app(tmp_path_factory: pytest.TempPathFactory) -> Path:
    sb = DotnetSandbox(name_prefix=PREFIX)
    why = sb.available()
    if why:
        pytest.skip(why)
    repo = tmp_path_factory.mktemp("blz") / "repo"
    shutil.copytree(MVC, repo)
    upgrade_project(repo, parse_project(repo, PROJ), is_test=False)
    cs = [f for f in parse_project(repo, PROJ).files if f.endswith(".cs")]
    convert_blazor(repo, "Shop.Mvc", PROJ, cs, legacy_repo=MVC, root_ns="Shop.Mvc")
    _hand_port(repo)  # after the rule pack, as in the real flow (the backend port comes later)
    assert sb.restore(repo, PROJ).ok
    b = sb.build(repo, PROJ)
    assert b.ok, [str(e) for e in b.errors[:10]]
    return repo


def _render(repo: Path, run_dir: Path) -> RenderResult:
    views = find_views(MVC, "Shop.Mvc")
    cs = [f for f in parse_project(repo, PROJ).files if f.endswith(".cs")]
    expected, partials = expected_inventories(MVC, views)
    rc = RenderCheck(name_prefix=PREFIX, require_header=BLAZOR_HEADER)
    return rc.run(
        project_root=repo / "Shop.Mvc",
        assembly="Shop.Mvc",
        run_dir=run_dir,
        routes=route_map(repo, "Shop.Mvc", cs, views),
        expected=expected,
        views=[v for v in views if v not in partials],
    )


def _structure(r: RenderResult, reference: dict[str, tuple[int, str]]) -> StructureResult:
    return compare(r.bodies, reference, "reference")


def _rebuild(repo: Path) -> None:
    b = DotnetSandbox(name_prefix=PREFIX).build(repo, PROJ)
    assert b.ok, [str(e) for e in b.errors[:10]]


def test_blazor_checks_and_negative_controls(app: Path, tmp_path: Path) -> None:
    base = _render(app, tmp_path / "base")
    assert base.ok, base.failures()
    assert all(p.renderer == "blazor" for p in base.pages if p.view and p.status == 200)
    ref_dir = os.environ.get("LMA_F2_BLAZOR_REFERENCE")
    if ref_dir:
        got, why = RenderCheck(name_prefix=PREFIX).snapshot(
            app_src=Path(ref_dir), assembly="Shop.Mvc", run_dir=tmp_path / "ref",
            urls=list(base.bodies),
        )  # fmt: skip
        assert not why, why
        reference = got
    else:
        reference = dict(base.bodies)
    s = _structure(base, reference)
    assert s.ok, s.failures()
    against = "the Razor-views build" if ref_dir else "itself"
    print(f"positive: {len(s.pages)} page(s) identical to {against}")

    view = app / "Shop.Mvc/Components/Views/Home/HomeContactView.razor"
    page = app / "Shop.Mvc/Components/Pages/Home/HomeContactPage.razor"
    view_t, page_t = view.read_text(encoding="utf-8"), page.read_text(encoding="utf-8")

    # negative control 1: a dropped form field
    lines = view_t.split("\n")
    kept = [ln for ln in lines if "TextBoxFor(m => m.Email" not in ln]
    assert len(kept) == len(lines) - 1
    view.write_text("\n".join(kept), encoding="utf-8")
    _rebuild(app)
    r1 = _render(app, tmp_path / "neg1")
    s1 = _structure(r1, reference)
    assert not r1.ok and any("field 'Email'" in f for f in r1.failures())
    assert not s1.ok and any("Email" in f for f in s1.failures())
    print("negative control 1 (dropped field):", r1.failures()[:2], s1.failures()[:2])
    view.write_text(view_t, encoding="utf-8")

    # negative control 2: a wrong @page route
    assert '@page "/Home/Contact"' in page_t
    page.write_text(page_t.replace('@page "/Home/Contact"', '@page "/Home/ContactUs"'), "utf-8")
    _rebuild(app)
    r2 = _render(app, tmp_path / "neg2")
    s2 = _structure(r2, reference)
    contact = next(p for p in r2.pages if p.url == "/Home/Contact")
    assert not contact.ok and not r2.ok
    assert not s2.ok and any(f.startswith("/Home/Contact:") for f in s2.failures())
    print("negative control 2 (wrong route):", r2.failures()[:2], s2.failures()[:2])
    page.write_text(page_t, encoding="utf-8")
