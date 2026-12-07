# B1 view fix: `Html.ActionLink(text, action, null, attrs)` (8 Dec)

Found during F2 (D27): Mode A carries MVC 5 views over unchanged, and on ASP.NET Core one
ActionLink shape binds to a different overload, so the link's HTML attributes become
query-string values.

Why: MVC 5 has `ActionLink(text, action, object routeValues, object htmlAttributes)`.
ASP.NET Core also has `ActionLink(text, action, string controllerName, object routeValues)`,
and a literal `null` prefers `string`.

Fix (deterministic, `lma/paths/b1_dotnet10/upgrade.py` `fix_view_overloads`, web projects
only): name the two arguments, `routeValues: null, htmlAttributes: ...`. Every other
ActionLink shape binds the same on both frameworks and is left alone.

## Measured in this repo
ASP.NET Core 10 (mcr.microsoft.com/dotnet/sdk:10.0, `--network none`), one view with both forms:

| View source | Rendered |
|---|---|
| `@Html.ActionLink("[ Cancel ]", "Index", null, new { @class = "btn esh-button" })` | `<a href="/?class=btn%20esh-button">[ Cancel ]</a>` (wrong) |
| `@Html.ActionLink("[ Cancel ]", "Index", routeValues: null, htmlAttributes: new { @class = "btn esh-button" })` | `<a class="btn esh-button" href="/">[ Cancel ]</a>` |

eShop legacy MVC (scratch copy, not the client checkout): the fix rewrites 5 links, one each
in Views/Catalog/Create, Delete, Details, Edit and Index.cshtml. These are the five links the
F2 render check flagged.

Tests: `tests/unit/test_b1_view_overloads.py` (rewritten shapes; untouched shapes, including
Razor comments, named arguments, the 3- and 5-argument forms; a view without the shape is
not written).

Not re-run: a full Mode A run on eShop with the model worker. The deterministic step runs
before the worker, so the next Mode A run picks it up.
