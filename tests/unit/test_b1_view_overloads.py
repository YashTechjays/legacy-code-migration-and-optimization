"""B1 view fix: MVC 5 ActionLink(text, action, null, attrs) keeps its overload on ASP.NET Core."""

from __future__ import annotations

from pathlib import Path

from lma.adapters.dotnet.projects import ProjectInfo
from lma.paths.b1_dotnet10.upgrade import UpgradeResult, fix_view_overloads

VIEW = """@model Shop.Models.Item
@Html.ActionLink("[ Cancel ]", "Index", null, new { @class = "btn esh-button" })
@Html.ActionLink("Edit", "Edit", new { id = Model.Id }, new { @class = "esh-link" })
@Html.ActionLink("Home", "Index", null)
@Html.ActionLink("Shop", "Index", "Home", null, new { @class = "x" })
@Html.ActionLink("Named", "Index", routeValues: null, htmlAttributes: new { @class = "y" })
@* @Html.ActionLink("Old", "Index", null, new { @class = "z" }) *@
<p>@Html.ActionLink(Model.Name.Replace(",", " "), "Details", null, new { title = "a, b" })</p>
"""


def _project(tmp_path: Path, text: str) -> ProjectInfo:
    view = tmp_path / "Web/Views/Home/Index.cshtml"
    view.parent.mkdir(parents=True)
    view.write_text(text, encoding="utf-8")
    return ProjectInfo("Web", "Web/Web.csproj", project_type="mvc",
                       content=["Web/Views/Home/Index.cshtml", "Web/Web.config"])  # fmt: skip


def test_null_route_values_get_named_arguments(tmp_path: Path) -> None:
    p = _project(tmp_path, VIEW)
    res = UpgradeResult("Web")
    fix_view_overloads(tmp_path, p, res)
    out = (tmp_path / p.content[0]).read_text().splitlines()
    assert out[1] == (
        '@Html.ActionLink("[ Cancel ]", "Index", routeValues: null, '
        'htmlAttributes: new { @class = "btn esh-button" })'
    )
    assert out[7] == (
        '<p>@Html.ActionLink(Model.Name.Replace(",", " "), "Details", routeValues: null, '
        'htmlAttributes: new { title = "a, b" })</p>'
    )
    # every other shape binds the same on both frameworks and is left alone
    for i in (2, 3, 4, 5, 6):
        assert out[i] == VIEW.splitlines()[i]
    assert [c.detail.split(" (")[1][:2] for c in res.changes] == ["2x"]


def test_view_without_the_shape_is_not_rewritten(tmp_path: Path) -> None:
    text = '@Html.ActionLink("Edit", "Edit", new { id = 1 }, new { @class = "x" })\n'
    p = _project(tmp_path, text)
    res = UpgradeResult("Web")
    fix_view_overloads(tmp_path, p, res)
    assert (tmp_path / p.content[0]).read_text() == text
    assert res.changes == []
