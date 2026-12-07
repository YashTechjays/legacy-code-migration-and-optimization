# Evidence: Shop.Mvc (needs-review)

Project `mvc-views`, repo `shop`, unit `Shop.Mvc/Shop.Mvc.csproj` (mvc (UI)). Path F2 .NET UI -> ASP.NET Core Razor (.NET 10). Legacy cutoff `0d44eea5e8eb`, branch `lma/unit/ui-shop-mvc`, commit `98d56e027a28`. Generated 2026-12-07T07:37:01+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | 0 error(s), 0 warning(s) (views compiled with the project) |
| 2 | existing tests covering the unit pass, unchanged | not run | no test project references this project |
| 3 | characterization tests from recorded traffic | not run | no recorded traffic for this project (traffic recording is not approved) |
| 4 | database diff | not run | no database snapshot (DB snapshots are not approved; the database is kept as is) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | not run: UI parity needs the legacy .NET Framework UI running, which needs the Windows host (D25: cloud Windows VM, account still open). The render check covers the new side only |
| 7 | performance baseline | not run | no performance baseline (optimization comes after parity) |

## Guards

- **C#: 1 legacy method(s) missing**
- **4 UI item(s) need a person: htmlhelper-extension HtmlExtensions.cs:8; child-action-only HomeController.cs:39; htmlhelper-extension-call Index.cshtml:7; child-action _Layout.cshtml:11**
- methods: 8 legacy, 7 migrated
- missing: `Shop.Mvc.Controllers.HomeController::Menu`

## Deterministic changes (rule pack)

- `Shop.Mvc/Views/Home/Contact.cshtml:11` (f2): Html.ValidationSummary -> tag helper: `@Html.ValidationSummary(true, "", new { @class = "text-danger" })` -> `<div asp-validation-summary="ModelOnly" class="text-danger"></div>`
- `Shop.Mvc/Views/Home/Contact.cshtml:12` (f2): Html.HiddenFor -> tag helper: `@Html.HiddenFor(m => m.Id)` -> `<input asp-for="Id" type="hidden" />`
- `Shop.Mvc/Views/Home/Contact.cshtml:14` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(m => m.Email, new { @class = "control-label" })` -> `<label asp-for="Email" class="control-label"></label>`
- `Shop.Mvc/Views/Home/Contact.cshtml:15` (f2): Html.TextBoxFor -> tag helper: `@Html.TextBoxFor(m => m.Email, new { @class = "form-control", placeholder = "you` -> `<input asp-for="Email" type="text" class="form-control" placeholder="you@example.com" />`
- `Shop.Mvc/Views/Home/Contact.cshtml:16` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(m => m.Email, "", new { @class = "text-danger" })` -> `<span asp-validation-for="Email" class="text-danger"></span>`
- `Shop.Mvc/Views/Home/Contact.cshtml:19` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(m => m.Topic, "Subject")` -> `<label asp-for="Topic">Subject</label>`
- `Shop.Mvc/Views/Home/Contact.cshtml:30` (f2): Scripts.Render -> static tags: `@Scripts.Render("~/Scripts/app.js")` -> `<script src="~/Scripts/app.js"></script>`
- `Shop.Mvc/Views/Home/Index.cshtml:1` (f2): drop @using System.Web.Mvc.Html: `@using System.Web.Mvc.Html` -> ``
- `Shop.Mvc/Views/Home/Index.cshtml:8` (f2): Html.Partial -> tag helper: `@Html.Partial("_Promo")` -> `<partial name="_Promo" />`
- `Shop.Mvc/Views/Home/Index.cshtml:9` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("Product 7", "Product", new { id = 7 }, new { @class = "product` -> `<a asp-action="Product" asp-route-id="@(7)" class="product" data-kind="promo">Product 7</a>`
- `Shop.Mvc/Views/Home/Index.cshtml:10` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink(ViewBag.Title, "Index")` -> `<a asp-action="Index">@(ViewBag.Title)</a>`
- `Shop.Mvc/Views/Home/Menu.cshtml:1` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("Offers", "Index", "Home")` -> `<a asp-action="Index" asp-controller="Home">Offers</a>`
- `Shop.Mvc/Views/Shared/_Layout.cshtml:5` (f2): Styles.Render -> static tags: `@Styles.Render("~/Content/css")` -> `<link href="~/Content/site.css" rel="stylesheet" />`
- `Shop.Mvc/Views/Shared/_Layout.cshtml:9` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("Home", "Index", "Home")` -> `<a asp-action="Index" asp-controller="Home">Home</a>`
- `Shop.Mvc/Views/Shared/_Layout.cshtml:10` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("Contact us", "Contact", "Home", null, new { @class = "nav-link` -> `<a asp-action="Contact" asp-controller="Home" class="nav-link">Contact us</a>`
- `Shop.Mvc/Views/Shared/_Layout.cshtml:14` (f2): request-isauthenticated: Request.IsAuthenticated -> User.Identity.IsAuthenticated: `Request.IsAuthenticated` -> `User.Identity.IsAuthenticated`
- `Shop.Mvc/Views/Shared/_Layout.cshtml:16` (f2): Scripts.Render -> static tags: `@Scripts.Render("~/bundles/jquery", "~/bundles/app")` -> `<script src="~/Scripts/jquery-1.0.0.js"></script>
    <script src="~/Scripts/app.js"></script>`
- `Shop.Mvc/Views/_ViewImports.cshtml` (f2): created from Shop.Mvc/Views/web.config namespaces (dropped: System.Web.Mvc, System.Web.Mvc.Html, System.Web.Optimization, System.Web.Routing) + MVC tag helpers
- note: base: legacy cutoff (no Mode A migration for this repo yet)
- note: B1 deterministic upgrade of the project (4 change(s))
- note: web project: Microsoft.NET.Sdk.Web (ASP.NET Core shared framework)
- note: csproj: added Content items Views/_ViewImports.cshtml
- left for the agent: Shop.Mvc/Helpers/HtmlExtensions.cs:8 htmlhelper-extension: HtmlHelper extension method: port to IHtmlHelper with identical output
- left for the agent: Shop.Mvc/Controllers/HomeController.cs:39 child-action-only: [ChildActionOnly] action: becomes a view component
- left for the agent: Shop.Mvc/Helpers/HtmlExtensions.cs:8 html-string: MvcHtmlString -> IHtmlContent / HtmlString
- left for the agent: Shop.Mvc/Helpers/HtmlExtensions.cs:10 html-string: MvcHtmlString -> IHtmlContent / HtmlString
- left for the agent: Shop.Mvc/Views/Home/Index.cshtml:7 htmlhelper-extension-call: call to the project's HtmlHelper extension Badge: port it to IHtmlHelper with identical output
- left for the agent: Shop.Mvc/Views/Shared/_Layout.cshtml:11 child-action: child action: ASP.NET Core has no child actions; port to a view component (same output)

## Agent

- attempt 1: errors before 10023, after 0; 28 turns, 27 tool calls, $0.309, 88.8 s. Shop.Mvc now builds on .NET 10, and the render check passes: all 5 pages (`/`, `/Home`, `/Home/Contact`, `/Home/Product/1`, `/Home/Product/7`) return 200 with nothing missing compared with the legacy views. I didn't rename or delete any view, and no markup was commented out.

**What I changed**
- **

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (11)

- `Shop.Mvc/App_Start/RouteConfig.cs`
- `Shop.Mvc/Controllers/HomeController.cs`
- `Shop.Mvc/Helpers/HtmlExtensions.cs`
- `Shop.Mvc/Program.cs`
- `Shop.Mvc/Shop.Mvc.csproj`
- `Shop.Mvc/ViewComponents/MenuViewComponent.cs`
- `Shop.Mvc/Views/Home/Contact.cshtml`
- `Shop.Mvc/Views/Home/Index.cshtml`
- `Shop.Mvc/Views/Home/Menu.cshtml`
- `Shop.Mvc/Views/Shared/_Layout.cshtml`
- `Shop.Mvc/Views/_ViewImports.cshtml`

## Render check (new side only; this is not UI parity)

- app started: yes; 5 page(s) requested, 3 asset(s); 2.6 s; result: passed

| URL | HTTP | View | Result |
|---|---:|---|---|
| `/` | 200 | Home/Index.cshtml | ok |
| `/Home` | 200 | Home/Index.cshtml | ok |
| `/Home/Contact` | 200 | Home/Contact.cshtml | ok |
| `/Home/Product/1` | 200 | Home/Index.cshtml | ok |
| `/Home/Product/7` | 200 | Home/Index.cshtml | ok |

- assets served: 3/3
- views not reached by the crawl (need a POST, data or a link): `Home/Menu.cshtml`

## Rule pack f2_razor

- 6 view(s); 18 rewrite(s); 4 helper call(s) kept (same output on IHtmlHelper); 1 not converted; 6 flag(s), 4 for a person
- kept: AntiForgeryToken x1, DropDownListFor x1, TextAreaFor x1, ValidationMessageFor x1
- not converted `Shop.Mvc/Views/Home/Contact.cshtml:24` ValidationMessageFor: custom validation message
- bundle `~/Content/css` -> `~/Content/site.css`
- bundle `~/bundles/app` -> `~/Scripts/app.js`
- bundle `~/bundles/jquery` -> `~/Scripts/jquery-1.0.0.js`
- flag (person + agent) `Shop.Mvc/Helpers/HtmlExtensions.cs:8` htmlhelper-extension: HtmlHelper extension method: port to IHtmlHelper with identical output
- flag (person + agent) `Shop.Mvc/Controllers/HomeController.cs:39` child-action-only: [ChildActionOnly] action: becomes a view component
- flag (agent) `Shop.Mvc/Helpers/HtmlExtensions.cs:8` html-string: MvcHtmlString -> IHtmlContent / HtmlString
- flag (agent) `Shop.Mvc/Helpers/HtmlExtensions.cs:10` html-string: MvcHtmlString -> IHtmlContent / HtmlString
- flag (person + agent) `Shop.Mvc/Views/Home/Index.cshtml:7` htmlhelper-extension-call: call to the project's HtmlHelper extension Badge: port it to IHtmlHelper with identical output
- flag (person + agent) `Shop.Mvc/Views/Shared/_Layout.cshtml:11` child-action: child action: ASP.NET Core has no child actions; port to a view component (same output)
