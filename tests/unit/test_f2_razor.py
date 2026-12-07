"""F2 rule pack (lma/paths/f2_razor): C# readers, view conversion, bundles, inventories,
Web Forms spec + draft. Deterministic, no Docker, no model."""

from __future__ import annotations

import shutil
from pathlib import Path

from lma.paths.f2_razor.bundles import parse_bundles, resolve_include
from lma.paths.f2_razor.convert import convert_project, find_views, rules, views_dirs
from lma.paths.f2_razor.csharp import anon_obj, lambda_path, match_paren, split_args, string_lit
from lma.paths.f2_razor.inventory import html_inventory, missing, view_inventory
from lma.paths.f2_razor.razor import convert_view
from lma.paths.f2_razor.webforms import draft_page, find_markup, parse_markup, spec_markdown

FIX = Path(__file__).parents[1] / "fixtures" / "dotnet"
MVC = FIX / "mvc-views"
LEGACY = FIX / "legacy-solution"


def _conv(text: str, bundles: dict | None = None):  # type: ignore[no-untyped-def]
    r = rules()
    return convert_view(
        "Views/Home/X.cshtml",
        text,
        convert=set(r["convert"]),
        keep=set(r["keep"]),
        replace=r["replace"],
        flags=r["flag"],
        bundles=bundles or {},
    )


# ------------------------------------------------------------------ C# readers
def test_csharp_readers() -> None:
    assert string_lit('"a \\"b\\""') == 'a "b"'
    assert string_lit('@"c:\\x ""q"""') == 'c:\\x "q"'
    assert string_lit('$"{x}"') is None
    assert string_lit('"a" + b') is None
    assert lambda_path("model => model.Address.City") == "Address.City"
    assert lambda_path("m => item.Name") is None
    assert anon_obj('new { @class = "x", data_id = item.Id }') == [
        ("@class", '"x"'),
        ("data_id", "item.Id"),
    ]
    assert anon_obj("null") == []
    assert anon_obj("attrs") is None
    assert split_args('"a, b", new { x = f(1, 2) }, c') == ['"a, b"', "new { x = f(1, 2) }", "c"]
    text = 'f("(", g(1), ")")'
    assert match_paren(text, 1) == len(text) - 1


# ------------------------------------------------------------------ view conversion
def test_action_link_overloads() -> None:
    r = _conv(
        '@Html.ActionLink("Edit", "Edit", new { id = item.Id }, new { @class = "lnk" })\n'
        '@Html.ActionLink("[ Cancel ]", "Index", null, new { @class = "btn" })\n'
        '@Html.ActionLink("Home", "Index", "Home")\n'
        '@Html.ActionLink("A & B", "Index", "Home", new { area = "Admin" }, null)\n'
        '@Html.ActionLink(Model.Name, "Show")\n'
    )
    lines = r.text.splitlines()
    assert lines[0] == '<a asp-action="Edit" asp-route-id="@(item.Id)" class="lnk">Edit</a>'
    # MVC 5: (text, action, routeValues, htmlAttributes); ASP.NET Core would bind the same
    # call to (text, action, controllerName, routeValues): the tag helper keeps the class
    assert lines[1] == '<a asp-action="Index" class="btn">[ Cancel ]</a>'
    assert lines[2] == '<a asp-action="Index" asp-controller="Home">Home</a>'
    assert lines[3] == '<a asp-action="Index" asp-controller="Home" asp-area="Admin">A &amp; B</a>'
    assert lines[4] == '<a asp-action="Show">@(Model.Name)</a>'
    assert all(e.line == i + 1 for i, e in enumerate(r.edits))


def test_form_helpers_and_kept_calls() -> None:
    src = (
        '@Html.LabelFor(m => m.Email, new { @class = "control-label" })\n'
        '@Html.LabelFor(m => m.Topic, "Subject")\n'
        '@Html.TextBoxFor(m => m.Email, new { @class = "form-control", placeholder = "a@b" })\n'
        "@Html.HiddenFor(m => m.Id)\n"
        '@Html.ValidationMessageFor(m => m.Email, "", new { @class = "text-danger" })\n'
        '@Html.ValidationMessageFor(m => m.Message, "Please write a message")\n'
        '@Html.ValidationSummary(true, "", new { @class = "text-danger" })\n'
        '@Html.EditorFor(m => m.Name, new { htmlAttributes = new { @class = "x" } })\n'
        "@Html.AntiForgeryToken()\n"
    )
    r = _conv(src)
    out = r.text.splitlines()
    assert out[0] == '<label asp-for="Email" class="control-label"></label>'
    assert out[1] == '<label asp-for="Topic">Subject</label>'
    assert out[2] == (
        '<input asp-for="Email" type="text" class="form-control" placeholder="a@b" />'
    )
    assert out[3] == '<input asp-for="Id" type="hidden" />'
    assert out[4] == '<span asp-validation-for="Email" class="text-danger"></span>'
    # a custom message changes behaviour: kept as a helper (it exists on IHtmlHelper)
    assert out[5].startswith("@Html.ValidationMessageFor(")
    assert any(s["why"] == "custom validation message" for s in r.skipped)
    assert out[6] == '<div asp-validation-summary="ModelOnly" class="text-danger"></div>'
    assert out[7].startswith("@Html.EditorFor(") and out[8] == "@Html.AntiForgeryToken()"
    assert r.kept == {"ValidationMessageFor": 1, "EditorFor": 1, "AntiForgeryToken": 1}


def test_partials_usings_replacements_comments_and_flags() -> None:
    src = (
        "@using System.Web.Mvc.Html\n"
        '@Html.Partial("CatalogTable", Model.Data)\n'
        '@{ Html.RenderPartial("_Login"); }\n'
        "@Html.Partial(viewName)\n"
        "@if (Request.IsAuthenticated) { <b>hi</b> }\n"
        '@* @Html.ActionLink("Old", "Old") *@\n'
        '@Html.Action("Menu", "Nav")\n'
        '<div class="@Html.ActionLink("x", "y")"></div>\n'
    )
    r = _conv(src)
    out = r.text.splitlines()
    assert out[0] == '<partial name="CatalogTable" model="Model.Data" />'
    assert out[1] == '<partial name="_Login" />'
    assert out[2] == "@await Html.PartialAsync(viewName)"  # name not a literal
    assert "User.Identity.IsAuthenticated" in out[3]
    assert out[4] == '@* @Html.ActionLink("Old", "Old") *@'  # comments are not touched
    assert out[5] == '@Html.Action("Menu", "Nav")'
    assert [f["id"] for f in r.flags] == ["child-action"] and r.flags[0]["line"] == 7
    assert r.flags[0]["human"] is True
    assert out[6].startswith('<div class="@Html.ActionLink(')  # inside a tag: kept
    assert {e.rule for e in r.edits} >= {"drop @using System.Web.Mvc.Html"}


def test_bundles_from_bundleconfig(tmp_path: Path) -> None:
    proj = tmp_path / "P"
    shutil.copytree(MVC / "Shop.Mvc", proj)
    b = parse_bundles(tmp_path, "P", rules()["bundles"]["ignore"])
    assert b["~/bundles/jquery"].files == ["~/Scripts/jquery-1.0.0.js"]  # not the .min
    assert b["~/bundles/app"].files == ["~/Scripts/app.js"]
    assert b["~/content/css"].files == ["~/Content/site.css"]
    assert b["~/bundles/jquery"].source.endswith("BundleConfig.cs:9")
    assert resolve_include(proj, "~/Scripts/nothing-*.js", []) == []
    r = _conv('    @Scripts.Render("~/bundles/jquery", "~/bundles/app")\n@Styles.Render("~/x")', b)
    assert r.text.splitlines()[:2] == [
        '    <script src="~/Scripts/jquery-1.0.0.js"></script>',
        '    <script src="~/Scripts/app.js"></script>',
    ]
    assert r.missing_bundles == ["~/x"] and r.flags[0]["id"] == "bundle-unresolved"


def test_convert_project_on_fixture(tmp_path: Path) -> None:
    shutil.copytree(MVC, tmp_path / "repo")
    repo = tmp_path / "repo"
    cs = [p.relative_to(repo).as_posix() for p in (repo / "Shop.Mvc").rglob("*.cs")]
    res = convert_project(repo, "Shop.Mvc", cs)
    assert views_dirs(res.views) == ["Shop.Mvc/Views"]
    imports = (repo / "Shop.Mvc/Views/_ViewImports.cshtml").read_text()
    assert "@using Shop.Mvc.Helpers" in imports and "System.Web" not in imports
    assert "@using Microsoft.AspNetCore.Html" in imports  # HtmlString in the layout
    assert "@addTagHelper *, Microsoft.AspNetCore.Mvc.TagHelpers" in imports
    assert res.created == ["Shop.Mvc/Views/_ViewImports.cshtml"]
    ids = {(f.id, f.human) for f in res.flags}
    assert ("htmlhelper-extension", True) in ids  # Helpers/HtmlExtensions.cs
    assert ("htmlhelper-extension-call", True) in ids  # @Html.Badge in Index
    assert ("child-action-only", True) in ids and ("child-action", True) in ids
    layout = (repo / "Shop.Mvc/Views/Shared/_Layout.cshtml").read_text()
    assert '<link href="~/Content/site.css" rel="stylesheet" />' in layout
    assert "@Scripts" not in layout and "@Styles" not in layout
    # every rewrite has a file and a legacy line
    assert all(
        c.path and (c.line > 0 or c.path.endswith("_ViewImports.cshtml")) for c in res.changes
    )
    # the converted views still offer what the legacy views offered (static guard)
    for v in find_views(MVC, "Shop.Mvc"):
        a = view_inventory((MVC / v).read_text())
        b = view_inventory((repo / v).read_text())
        for kind in ("field", "valmsg", "link", "submit", "antiforgery"):
            assert a.keys(kind) <= b.keys(kind), (v, kind)
        assert b.forms == a.forms


# ------------------------------------------------------------------ inventories
def test_inventories_legacy_core_and_html() -> None:
    legacy = view_inventory((MVC / "Shop.Mvc/Views/Home/Contact.cshtml").read_text())
    assert legacy.keys("field") == {"Id", "Email", "Topic", "Message"}
    assert legacy.keys("valmsg") == {"Email", "Message"}
    assert legacy.keys("submit") == {"Send"} and legacy.forms == 1
    assert legacy.keys("antiforgery") == {"__RequestVerificationToken"}
    idx = view_inventory((MVC / "Shop.Mvc/Views/Home/Index.cshtml").read_text())
    assert "Old link" not in idx.keys("link")  # inside a Razor comment
    assert {"Product 7", "Write to us"} <= idx.keys("link")
    html = (
        '<form method="post"><input name="Email" data-val="true"/><input name="Id" type="hidden">'
        '<span data-valmsg-for="Email"></span><select name="Topic"></select>'
        '<input type="submit" value="Send"><input name="__RequestVerificationToken" '
        'type="hidden"></form><a href="/x">Contact&nbsp;us</a>'
        '<script src="/Scripts/app.js"></script>'
    )
    page = html_inventory(html)
    gone = {(m["kind"], m["key"]) for m in missing(legacy, page.inv)}
    assert gone == {("field", "Message"), ("valmsg", "Message")}
    assert page.scripts == ["/Scripts/app.js"] and page.hrefs == ["/x"]


# ------------------------------------------------------------------ web forms
def test_webforms_spec_and_draft() -> None:
    files = find_markup(LEGACY, "Shop.Web")
    assert files == ["Shop.Web/Checkout.aspx"]
    spec = parse_markup(LEGACY, files[0])
    assert spec.kind == "page" and spec.code_behind == "Shop.Web/Checkout.aspx.cs"
    tags = {(c.tag, c.id, c.line) for c in spec.controls}
    assert ("asp:Label", "Status", 9) in tags and ("asp:Button", "Pay", 10) in tags
    assert [h.name for h in spec.handlers] == ["Page_Load"]
    assert spec.handlers[0].line_start == 13 and spec.handlers[0].wired_by == ["page lifecycle"]
    assert "Shop.Web/Checkout.aspx.cs:15" not in str(spec.markers.get("viewstate"))
    assert any(x.endswith("Checkout.aspx.cs:20") for x in spec.markers["response-write"])
    draft = draft_page(LEGACY, spec, "Shop.Web", "Shop.Web")
    page, model = (
        draft["Shop.Web/Pages/Checkout.cshtml"],
        draft["Shop.Web/Pages/Checkout.cshtml.cs"],
    )
    assert page.startswith("@page\n@model Shop.Web.Pages.CheckoutModel")
    assert "<span>@Model.Status</span>" in page and 'type="submit"' in page
    assert "runat" not in page and '<form method="post"' in page
    assert "public class CheckoutModel : PageModel" in model
    assert "Page_Load (Shop.Web/Checkout.aspx.cs:13-21)" in model
    assert "Pay Shop.Web/Checkout.aspx:10 -> no server event wired" in model
    assert "Checkout.aspx" in spec_markdown([spec])


def test_webforms_inputs_validators_and_data_controls(tmp_path: Path) -> None:
    (tmp_path / "W").mkdir()
    (tmp_path / "W/Edit.aspx").write_text(
        '<%@ Page Language="C#" CodeBehind="Edit.aspx.cs" Inherits="W.Edit" %>\n'
        '<asp:TextBox ID="Price" runat="server" CssClass="f">0.00</asp:TextBox>\n'
        '<asp:RangeValidator runat="server" ControlToValidate="Price" Type="Currency" '
        'MinimumValue="0" MaximumValue="10" ErrorMessage="bad" />\n'
        '<asp:GridView ID="g" runat="server"><Columns><asp:BoundField DataField="X" />'
        "</Columns></asp:GridView>\n"
        '<asp:Button ID="Save" runat="server" Text="Save" OnClick="Save_Click" />\n'
        '<%# Eval("X") %>\n'
    )
    (tmp_path / "W/Edit.aspx.cs").write_text(
        "public partial class Edit : Page {\n"
        "  protected void Save_Click(object sender, EventArgs e) {\n"
        '    ViewState["x"] = 1;\n    if (IsPostBack) { }\n  }\n}\n'
    )
    spec = parse_markup(tmp_path, "W/Edit.aspx")
    cats = {c.id: c.category for c in spec.controls if c.id}
    assert cats == {"Price": "input", "g": "data", "Save": "button"}
    assert spec.handlers[0].name == "Save_Click" and spec.handlers[0].wired_by == ["Save.OnClick"]
    assert spec.markers["viewstate"] == ["W/Edit.aspx.cs:3"]
    assert spec.markers["postback"] == ["W/Edit.aspx.cs:4"]
    d = draft_page(tmp_path, spec, "W", "W")
    page, model = d["W/Pages/Edit.cshtml"], d["W/Pages/Edit.cshtml.cs"]
    assert '<input asp-for="Price" type="text" class="f" />' in page
    assert '<button type="submit" asp-page-handler="Save_Click">Save</button>' in page
    assert "TODO(person): asp:GridView" in page and "<asp:BoundField" in page  # kept, commented
    assert '[Range(typeof(decimal), "0", "10", ErrorMessage = "bad")]' in model
    assert 'public string Price { get; set; } = "0.00";' in model
    assert "public IActionResult OnPostSave_Click()" in model
