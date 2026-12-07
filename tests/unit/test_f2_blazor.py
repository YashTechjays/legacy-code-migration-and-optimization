"""F2 Blazor rule pack (lma/paths/f2_blazor) and its checks: view rules, pages / routes /
parameters, conversion of the fixture, Web Forms draft, the HTML structure comparison and
its negative controls, the render header check, the manifest option. No Docker, no model."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from pydantic import ValidationError

from lma.ingest.manifest import MigrationPathSelection
from lma.paths.f2_blazor.convert import convert_blazor, rules, split_layout
from lma.paths.f2_blazor.pages import PagePlan, page_markup, parse_params, routes_for
from lma.paths.f2_blazor.view import ViewCtx, action_link, convert_view
from lma.paths.f2_blazor.webforms import draft_component, to_blazor_markup
from lma.paths.f2_razor.webforms import find_markup, parse_markup
from lma.uiport.blazor import BlazorCheck, ui_target_for
from lma.uiport.render import PageCheck, RenderResult
from lma.uiport.routes import Action, RouteMap
from lma.uiport.structure import compare, compare_page, lines

FIX = Path(__file__).parents[1] / "fixtures" / "dotnet"
MVC = FIX / "mvc-views"
LEGACY = FIX / "legacy-solution"


def _ctx(path: str = "Shop/Views/Home/Contact.cshtml") -> ViewCtx:
    r = rules()
    return ViewCtx(
        path=path,
        kind="view",
        view_name=path.rsplit("/", 1)[-1][: -len(".cshtml")],
        controller="Home",
        partial=lambda n: {"_Promo": "SharedPromoView"}.get(n),
        child=lambda a, _c: "HomePromoChild" if a == "Promo" else None,
        sections={"scripts": "scripts"},
        shim=set(r["shim"]),
        string_helpers=set(r.get("string_helpers", [])),
        extension_helpers={"Badge"},
        replace=r["replace"],
        flags=r["flag"],
    )


# ------------------------------------------------------------------ view rules
def test_action_link_to_plain_anchor() -> None:
    assert (
        action_link('"Home", "Index", "Home"')
        == '<a href="@(Url.Action("Index", "Home"))">Home</a>'
    )
    assert action_link('"Edit", "Edit", new { id = item.Id }, new { @class = "lnk" }') == (
        '<a href="@(Url.Action("Edit", new { id = item.Id }))" class="lnk">Edit</a>'
    )
    assert action_link('Model.Name, "Show"') == '<a href="@(Url.Action("Show"))">@(Model.Name)</a>'


def test_view_form_partial_child_section_and_helpers() -> None:
    text = (
        "@model Shop.Models.ContactForm\n"
        "@using (Html.BeginForm())\n{\n"
        "    @Html.AntiForgeryToken()\n"
        '    @Html.TextBoxFor(m => m.Email, new { @class = "form-control" })\n'
        "    @Html.ValidationMessageFor(m => m.Email)\n"
        '    <input type="submit" value="Send" />\n}\n'
        '@Html.Partial("_Promo")\n@Html.Action("Promo")\n@Html.Badge("new")\n'
        '@section scripts {\n    <script src="~/Scripts/x.js"></script>\n}\n'
    )
    o = convert_view(text, _ctx())
    assert o.model == "Shop.Models.ContactForm"
    assert "@model" not in o.text
    # form -> EditForm (SSR posting, token added by the EditForm itself)
    assert '<EditForm Model="FormModel" FormName="home-contact" method="post">' in o.text
    assert "</EditForm>" in o.text and "AntiForgeryToken" not in o.text
    assert [(f.name, f.method) for f in o.forms] == [("home-contact", "post")]
    # Html helpers render through IHtmlHelper (same HTML as ASP.NET Core MVC)
    assert '@H(Html.TextBoxFor(m => m.Email, new { @class = "form-control" }))' in o.text
    assert o.shimmed["ValidationMessageFor"] == 1
    # partial -> component, child action -> child component, section -> SectionContent
    assert '<SharedPromoView ModelArg="@(Model)" />' in o.text
    assert "<HomePromoChild />" in o.text
    assert '<SectionContent SectionName="scripts">' in o.text
    assert 'src="/Scripts/x.js"' in o.text
    ids = {f["id"] for f in o.flags}
    # client-side behaviour and child actions go to a person; extension helpers to the agent
    assert {"child-action", "htmlhelper-extension-call", "client-script"} <= ids


def test_cross_page_post_is_not_converted() -> None:
    o = convert_view('@using (Html.BeginForm("Save", "Other")) {\n<input name="a" />\n}\n', _ctx())
    assert "<EditForm" not in o.text
    assert o.skipped and "another action" in o.skipped[0]["why"]


def test_get_form_stays_a_plain_form() -> None:
    o = convert_view(
        '@using (Html.BeginForm("Contact", "Home", FormMethod.Get)) {\n<input name="q" />\n}\n',
        _ctx(),
    )
    assert '<form method="get"' in o.text and "<EditForm" not in o.text


def test_layout_split() -> None:
    text = (
        "<!DOCTYPE html>\n<html>\n<head>\n<title>@ViewBag.Title - Shop</title>\n"
        '<link href="/Content/site.css" rel="stylesheet" />\n</head>\n'
        '<body class="b">\n<main>@RenderBody()</main>\n</body>\n</html>\n'
    )
    app, layout, title, _notes = split_layout(text)
    assert "<HeadOutlet />" in app and "<Routes />" in app and "site.css" in app
    assert "<main>@RenderBody()</main>" in layout
    assert title is not None and "Shop" in title


# ------------------------------------------------------------------ pages / routes
def test_params_and_arguments() -> None:
    ps = parse_params('int id, string q = "x", int? page = null, [Bind(Include = "A,B")] M m')
    assert ps is not None
    assert [(p.name, p.type, p.nullable, p.default) for p in ps] == [
        ("id", "int", False, None),
        ("q", "string", False, '"x"'),
        ("page", "int", True, "null"),
        ("m", "M", False, None),
    ]
    assert ps[0].prop_type == "int?" and ps[0].arg("id") == "id ?? default(int)"
    assert ps[1].arg("q") == 'q ?? "x"'
    assert ps[2].arg("page") == "page"
    assert ps[3].bind == "A,B" and not ps[3].scalar
    assert parse_params("out int x") is None


def test_routes_from_the_conventional_route() -> None:
    rm = RouteMap()
    f = "Shop.Mvc/Controllers/HomeController.cs"
    idx = Action("Home", "Index", f, 9, "GET")
    prod = Action("Home", "Product", f, 34, "ANY")
    assert routes_for(rm, idx, [], MVC)[0] == ["/", "/Home", "/Home/Index"]
    ps = parse_params("int id")
    assert ps is not None
    routes, src = routes_for(rm, prod, ps, MVC)
    assert routes == ["/Home/Product", "/Home/Product/{id:int?}"]
    assert "conventional route" in src and "HomeController.cs:34" in src


def test_page_markup_runs_the_action_and_wires_the_post() -> None:
    f = "Shop.Mvc/Controllers/HomeController.cs"
    get = Action("Home", "Contact", f, 16, "GET")
    post = Action("Home", "Contact", f, 23, "POST")
    pp = PagePlan("Home", get, "HomeContactPage", "x.razor", routes=["/Home/Contact"])
    pp.views = {"contact": "HomeContactView"}
    pp.post, pp.form_name = post, "home-contact"
    pparams = parse_params("ContactForm form")
    assert pparams is not None
    pp.post_params = pparams
    text = page_markup(pp, "Shop.Mvc.Controllers.HomeController", "Shop.Mvc")
    assert '@page "/Home/Contact"' in text
    assert '@attribute [LmaAction("Home", "Contact")]' in text
    assert "<HomeContactView />" in text
    assert '[SupplyParameterFromForm(Name = "", FormName = "home-contact")]' in text
    assert "c => c.Contact(Posted), Posted);" in text  # validated like MVC model binding
    assert "c => c.Contact());" in text
    assert '<EditForm Model="this" FormName="home-contact" />' in text  # SSR redirect target


# ------------------------------------------------------------------ the fixture
def test_convert_fixture(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    shutil.copytree(MVC, repo)
    cs = [p.relative_to(repo).as_posix() for p in (repo / "Shop.Mvc").rglob("*.cs")]
    res = convert_blazor(
        repo,
        "Shop.Mvc",
        "Shop.Mvc/Shop.Mvc.csproj",
        cs,
        legacy_repo=MVC,
        root_ns="Shop.Mvc",
        graph_routes={"GET /Home/Contact", "ANY /Home/Index"},
    )
    comp = repo / "Shop.Mvc" / "Components"
    assert (comp / "App.razor").is_file() and (comp / "Routes.razor").is_file()
    assert (comp / "Layout" / "MainLayout.razor").is_file()
    assert (comp / "Lma" / "LmaMvc.cs").is_file()
    assert "Shop.Mvc.Components.Lma" in (comp / "Lma" / "LmaMvc.cs").read_text()
    # every legacy view has a component; legacy .cshtml views are gone
    assert len(res.components) == len(res.views) >= 4
    assert all((repo / p).is_file() for p in res.components.values())
    assert not list((repo / "Shop.Mvc" / "Views").rglob("*.cshtml"))
    pages = {p["component"]: p for p in res.pages if not p["child"]}
    assert pages["HomeIndexPage"]["routes"] == ["/", "/Home", "/Home/Index"]
    assert "graph Endpoint 'ANY /Home/Index'" in pages["HomeIndexPage"]["route_source"]
    assert pages["HomeContactPage"]["post"] == "Home.Contact"
    # Product is not in the graph set given here: flagged, never invented
    assert "NOT in the graph" in pages["HomeProductPage"]["route_source"]
    assert any(f.id == "route-not-in-graph" for f in res.flags)
    contact = (repo / pages["HomeContactPage"]["path"]).read_text()
    assert '@page "/Home/Contact"' in contact
    # nothing interactive: static SSR only
    for p in comp.rglob("*.razor"):
        assert "@rendermode" not in p.read_text()
    program = (repo / "Shop.Mvc" / "Program.cs").read_text()
    assert "MapRazorComponents<Shop.Mvc.Components.App>()" in program
    assert "UseAntiforgery" in program
    assert res.as_dict()["counts"]["human_flags"] >= 1


def test_convert_fixture_dry_run_writes_nothing(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    shutil.copytree(MVC, repo)
    before = sorted(p.relative_to(repo).as_posix() for p in repo.rglob("*"))
    cs = [p.relative_to(repo).as_posix() for p in (repo / "Shop.Mvc").rglob("*.cs")]
    convert_blazor(repo, "Shop.Mvc", "Shop.Mvc/Shop.Mvc.csproj", cs, legacy_repo=MVC,
                   root_ns="Shop.Mvc", write=False)  # fmt: skip
    assert sorted(p.relative_to(repo).as_posix() for p in repo.rglob("*")) == before


# ------------------------------------------------------------------ web forms
def test_webforms_blazor_draft() -> None:
    files = find_markup(LEGACY, "")
    page = next(f for f in files if f.lower().endswith(".aspx"))
    spec = parse_markup(LEGACY, page)
    out = draft_component(LEGACY, spec, posixpath_dir(page), "Legacy.Web")
    assert len(out) == 1
    path, text = next(iter(out.items()))
    assert "/Components/Drafts/" in "/" + path and path.endswith(".razor")
    assert text.startswith("@* DRAFT from ")
    assert "@page " in text and "asp:" not in text.split("@code")[0].replace(
        "TODO(person): asp:", ""
    )
    assert "public class FormModel" in text
    md = to_blazor_markup(
        '<form method="post"><input asp-for="Name" type="text" class="c" />'
        '<span asp-validation-for="Name"></span></form>',
        "P",
    )
    assert '<EditForm Model="Form" FormName="P"' in md
    assert '<InputText @bind-Value="Form.Name" type="text" class="c" />' in md
    assert '<ValidationMessage For="() => Form.Name" />' in md


def posixpath_dir(p: str) -> str:
    return p.rsplit("/", 1)[0] if "/" in p else ""


# ------------------------------------------------------------------ structure comparison
REF = (
    "<!DOCTYPE html><html><head><title>Contact - Shop</title></head><body>"
    '<form action="/Home/Contact" method="post">'
    '<input class="form-control b" id="Email" name="Email" type="text" value="" />'
    '<input type="submit" value="Send" />'
    '<input name="__RequestVerificationToken" type="hidden" value="AAA" /></form>'
    '<a href="/Home/Product/7">Product</a><p>Rendered 2026-12-07 10:11:12</p></body></html>'
)
NEW = (
    "<!DOCTYPE html><html><head><title>Contact - Shop</title></head><body>"
    '<form method="post">'
    '<input name="_handler" type="hidden" value="home-contact" />'
    '<input name="__RequestVerificationToken" type="hidden" value="BBB" />'
    '<input type="text" value="" name="Email" id="Email" class="b  form-control" />'
    '<input type="submit" value="Send" /></form>'
    '<a href="/Home/Product/7">Product</a><p>Rendered 2026-12-08 01:02:03</p></body></html>'
)


def test_structure_normalises_what_may_differ() -> None:
    pd = compare_page("/Home/Contact", (200, REF), (200, NEW))
    assert pd.ok, pd.diffs
    assert lines(REF, "/Home/Contact") == lines(NEW, "/Home/Contact")


def test_structure_negative_control_dropped_field() -> None:
    dropped = NEW.replace(
        '<input type="text" value="" name="Email" id="Email" class="b  form-control" />', ""
    )
    pd = compare_page("/Home/Contact", (200, REF), (200, dropped))
    assert not pd.ok
    assert any("missing" in d and "Email" in d for d in pd.diffs)


def test_structure_negative_control_wrong_route() -> None:
    # the page answers on another URL: the reference URL gives 404 on the new side
    res = compare({"/Home/Contact": (404, "")}, {"/Home/Contact": (200, REF)}, "ref")
    assert not res.ok
    assert any("HTTP 404" in f for f in res.failures())
    # a link that points elsewhere is a changed attribute
    moved = NEW.replace('href="/Home/Product/7"', 'href="/Product/7"')
    assert not compare_page("/Home/Contact", (200, REF), (200, moved)).ok


def test_structure_not_requested_on_reference() -> None:
    res = compare({"/x": (200, "<p>a</p>")}, {}, "ref")
    assert not res.ok and "not requested on the reference" in res.failures()[0]


# ------------------------------------------------------------------ checks
def test_blazor_check_counts_structure_failures() -> None:
    from lma.migrate.sandbox import StepResult

    build = StepResult("build", True, 0, 1.0)
    page = PageCheck("/", 200, "v", ok=True, renderer="blazor")
    r = RenderResult(True, started=True, pages=[page])
    same = compare({"/": (200, REF)}, {"/": (200, REF)}, "ref")
    diff = compare({"/": (200, REF)}, {"/": (200, NEW.replace("Send", "Go"))}, "ref")
    assert BlazorCheck(build, r, same).ok
    bad = BlazorCheck(build, r, diff)
    assert not bad.ok and bad.score > 100
    assert "structure_failures" in bad.extra_context()
    # a structure check that could not run is reported by a guard, not looped on
    from lma.uiport.structure import StructureResult

    assert BlazorCheck(build, r, StructureResult(False, "no reference")).ok


def test_render_failure_when_no_component_answered() -> None:
    pc = PageCheck("/Home/Contact", 200, "v", ok=False, missing=[
        {"kind": "renderer", "key": "not rendered by a component"}])  # fmt: skip
    r = RenderResult(True, started=True, pages=[pc])
    assert not r.ok and "renderer" in r.failures()[0]


# ------------------------------------------------------------------ manifest
def test_manifest_ui_target() -> None:
    sel = MigrationPathSelection.model_validate({"frontend": "F2", "ui_target": "blazor"})
    assert sel.ui_target == "blazor"
    assert MigrationPathSelection().overlay(sel).ui_target == "blazor"
    assert sel.overlay(MigrationPathSelection(ui_target="razor")).ui_target == "razor"
    with pytest.raises(ValidationError):
        MigrationPathSelection.model_validate({"frontend": "F1", "ui_target": "blazor"})
    with pytest.raises(ValidationError):
        MigrationPathSelection.model_validate({"ui_target": "angular"})


def test_ui_target_for(tmp_path: Path) -> None:
    from lma.ingest.manifest import load_manifest

    m = tmp_path / "manifest.yaml"
    m.write_text(
        "project: blz-t\nmigration_path: {frontend: F2, ui_target: blazor}\nrepos:\n"
        "  - {name: a, source: {type: local, path: a}, language: dotnet}\n"
        "  - name: b\n    source: {type: local, path: b}\n    language: dotnet\n"
        "    migration_path: {ui_target: razor}\n",
        encoding="utf-8",
    )
    man = load_manifest(m)
    assert ui_target_for(man, "a") == "blazor"
    assert ui_target_for(man, "b") == "razor"
    with pytest.raises(ValueError):
        ui_target_for(man, None)


# ------------------------------------------------------------------ guards
def test_guards_pinned_routes_and_interactivity(tmp_path: Path) -> None:
    from lma.uiport.blazor import _interactive, _pinned

    pages = tmp_path / "Web" / "Components" / "Pages"
    pages.mkdir(parents=True)
    (tmp_path / "Web" / "Components" / "Lma").mkdir()
    (tmp_path / "Web" / "Components" / "Lma" / "LmaMvc.cs").write_text("// bridge")
    page = pages / "HomeIndexPage.razor"
    page.write_text('@page "/"\n@page "/Home"\n<p>x</p>\n')
    before = _pinned(tmp_path, "Web")
    assert before["Components/Pages/HomeIndexPage.razor"] == '@page "/"\n@page "/Home"'
    page.write_text('@page "/"\n@page "/Start"\n<p>x</p>\n')
    assert _pinned(tmp_path, "Web") != before
    assert _interactive(tmp_path, "Web") == []
    page.write_text('@page "/"\n@rendermode InteractiveServer\n')
    assert _interactive(tmp_path, "Web") == ["Components/Pages/HomeIndexPage.razor"]
