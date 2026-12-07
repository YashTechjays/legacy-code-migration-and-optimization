# Evidence: Shop.Mvc (needs-review)

Project `blz-mvc-views`, repo `shop`, unit `Shop.Mvc/Shop.Mvc.csproj` (mvc (UI)). Path F2 .NET UI -> Blazor Web App, static SSR (.NET 10). Legacy cutoff `f0a0ed1af5dc`, branch `lma/unit/blazor-shop-mvc`, commit `956b67150ef0`. Generated 2026-12-07T20:19:42+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | 0 error(s), 0 warning(s) (components compiled with the project) |
| 2 | existing tests covering the unit pass, unchanged | not run | no test project references this project |
| 3 | characterization tests from recorded traffic | not run | no recorded traffic for this project (traffic recording is not approved) |
| 4 | database diff | not run | no database snapshot (DB snapshots are not approved; the database is kept as is) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | NOT run against the legacy app: UI parity needs the legacy .NET Framework UI running, which needs the Windows host (D25: cloud Windows VM, account still open). What ran instead covers the new side only: the render check, and the HTML structure comparison with the Razor-views build of the same pages (another port, not the legacy app) |
| 7 | performance baseline | not run | no performance baseline (optimization comes after parity) |

## Guards

- **5 UI item(s) need a person: htmlhelper-extension HtmlExtensions.cs:8; child-action-only HomeController.cs:39; client-script Contact.cshtml:1; htmlhelper-extension-call Index.cshtml:7**
- methods: 8 legacy, 32 migrated

## Deterministic changes (rule pack)

- `Shop.Mvc/Views/Home/Contact.cshtml:1` (f2-blazor): @model Shop.Mvc.Models.ContactForm -> @inherits LmaView<Shop.Mvc.Models.ContactForm>: `@model Shop.Mvc.Models.ContactForm` -> ``
- `Shop.Mvc/Views/Home/Contact.cshtml:8` (f2-blazor): Html.BeginForm -> <EditForm> (SSR form post, antiforgery included): `@using (Html.BeginForm())
{` -> `<EditForm Model="FormModel" FormName="home-contact" method="post">`
- `Shop.Mvc/Views/Home/Contact.cshtml:10` (f2-blazor): Html.AntiForgeryToken -> EditForm's token: `@Html.AntiForgeryToken()` -> ``
- `Shop.Mvc/Views/Home/Contact.cshtml:11` (f2-blazor): Html.ValidationSummary -> @H(Html.ValidationSummary) (ASP.NET Core IHtmlHelper): `@Html.ValidationSummary(true, "", new { @class = "text-danger" })` -> `@H(Html.ValidationSummary(true, "", new { @class = "text-danger" }))`
- `Shop.Mvc/Views/Home/Contact.cshtml:12` (f2-blazor): Html.HiddenFor -> @H(Html.HiddenFor) (ASP.NET Core IHtmlHelper): `@Html.HiddenFor(m => m.Id)` -> `@H(Html.HiddenFor(m => m.Id))`
- `Shop.Mvc/Views/Home/Contact.cshtml:14` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(m => m.Email, new { @class = "control-label" })` -> `@H(Html.LabelFor(m => m.Email, new { @class = "control-label" }))`
- `Shop.Mvc/Views/Home/Contact.cshtml:15` (f2-blazor): Html.TextBoxFor -> @H(Html.TextBoxFor) (ASP.NET Core IHtmlHelper): `@Html.TextBoxFor(m => m.Email, new { @class = "form-control", placeholder = "you` -> `@H(Html.TextBoxFor(m => m.Email, new { @class = "form-control", placeholder = "you@example.com" }))`
- `Shop.Mvc/Views/Home/Contact.cshtml:16` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(m => m.Email, "", new { @class = "text-danger" })` -> `@H(Html.ValidationMessageFor(m => m.Email, "", new { @class = "text-danger" }))`
- `Shop.Mvc/Views/Home/Contact.cshtml:19` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(m => m.Topic, "Subject")` -> `@H(Html.LabelFor(m => m.Topic, "Subject"))`
- `Shop.Mvc/Views/Home/Contact.cshtml:20` (f2-blazor): Html.DropDownListFor -> @H(Html.DropDownListFor) (ASP.NET Core IHtmlHelper): `@Html.DropDownListFor(m => m.Topic, (SelectList)ViewBag.Topics, "Choose...", new` -> `@H(Html.DropDownListFor(m => m.Topic, (SelectList)ViewBag.Topics, "Choose...", new { @class = "form-control" }))`
- `Shop.Mvc/Views/Home/Contact.cshtml:23` (f2-blazor): Html.TextAreaFor -> @H(Html.TextAreaFor) (ASP.NET Core IHtmlHelper): `@Html.TextAreaFor(m => m.Message, new { rows = 5 })` -> `@H(Html.TextAreaFor(m => m.Message, new { rows = 5 }))`
- `Shop.Mvc/Views/Home/Contact.cshtml:24` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(m => m.Message, "Please write a message")` -> `@H(Html.ValidationMessageFor(m => m.Message, "Please write a message"))`
- `Shop.Mvc/Views/Home/Contact.cshtml:27` (f2-blazor): form end: `}` -> `</EditForm>`
- `Shop.Mvc/Views/Home/Contact.cshtml:29` (f2-blazor): @section -> <SectionContent>: `@section scripts {` -> `<SectionContent SectionName="scripts">`
- `Shop.Mvc/Views/Home/Contact.cshtml:30` (f2-blazor): Scripts.Render -> static tags: `@Scripts.Render("~/Scripts/app.js")` -> `<script src="/Scripts/app.js"></script>`
- `Shop.Mvc/Views/Home/Contact.cshtml:31` (f2-blazor): @section end: `}` -> `</SectionContent>`
- `Shop.Mvc/Views/Home/Index.cshtml:1` (f2-blazor): drop @using System.Web.Mvc.Html: `@using System.Web.Mvc.Html` -> ``
- `Shop.Mvc/Views/Home/Index.cshtml:7` (f2-blazor): Html.Badge -> @H(Html.Badge) (ASP.NET Core IHtmlHelper): `@Html.Badge("new")` -> `@H(Html.Badge("new"))`
- `Shop.Mvc/Views/Home/Index.cshtml:8` (f2-blazor): Html.Partial -> component: `@Html.Partial("_Promo")` -> `<HomePromoView ModelArg="@(Model)" />`
- `Shop.Mvc/Views/Home/Index.cshtml:9` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("Product 7", "Product", new { id = 7 }, new { @class = "product` -> `<a href="@(Url.Action("Product", new { id = 7 }))" class="product" data-kind="promo">Product 7</a>`
- `Shop.Mvc/Views/Home/Index.cshtml:10` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink(ViewBag.Title, "Index")` -> `<a href="@(Url.Action("Index"))">@(ViewBag.Title)</a>`
- `Shop.Mvc/Views/Home/Menu.cshtml:1` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("Offers", "Index", "Home")` -> `<a href="@(Url.Action("Index", "Home"))">Offers</a>`
- `Shop.Mvc/Views/Shared/_Layout.cshtml:5` (f2-blazor): Styles.Render -> static tags: `@Styles.Render("~/Content/css")` -> `<link href="/Content/site.css" rel="stylesheet" />`
- `Shop.Mvc/Views/Shared/_Layout.cshtml:9` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("Home", "Index", "Home")` -> `<a href="@(Url.Action("Index", "Home"))">Home</a>`
- `Shop.Mvc/Views/Shared/_Layout.cshtml:10` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("Contact us", "Contact", "Home", null, new { @class = "nav-link` -> `<a href="@(Url.Action("Contact", "Home"))" class="nav-link">Contact us</a>`
- `Shop.Mvc/Views/Shared/_Layout.cshtml:11` (f2-blazor): Html.Action -> child component: `@Html.Action("Menu", "Home")` -> `<HomeMenuChild />`
- `Shop.Mvc/Views/Shared/_Layout.cshtml:13` (f2-blazor): @RenderBody() -> @Body: `@RenderBody()` -> `@Body`
- `Shop.Mvc/Views/Shared/_Layout.cshtml:14` (f2-blazor): request-isauthenticated: Request.IsAuthenticated: `Request.IsAuthenticated` -> `HttpContext.User.Identity.IsAuthenticated`
- `Shop.Mvc/Views/Shared/_Layout.cshtml:15` (f2-blazor): HtmlString local -> @H(...): `@since` -> `@H(since)`
- `Shop.Mvc/Views/Shared/_Layout.cshtml:16` (f2-blazor): Scripts.Render -> static tags: `@Scripts.Render("~/bundles/jquery", "~/bundles/app")` -> `<script src="/Scripts/jquery-1.0.0.js"></script>
    <script src="/Scripts/app.js"></script>`
- `Shop.Mvc/Views/Shared/_Layout.cshtml:17` (f2-blazor): @RenderSection -> <SectionOutlet>: `@RenderSection("scripts", required: false)` -> `<SectionOutlet SectionName="scripts" />`
- `Shop.Mvc/Components/App.razor` (f2-blazor): created
- `Shop.Mvc/Components/Layout/MainLayout.razor` (f2-blazor): created
- `Shop.Mvc/Components/Lma/LmaMvc.cs` (f2-blazor): created
- `Shop.Mvc/Components/Pages/Home/HomeContactPage.razor` (f2-blazor): created
- `Shop.Mvc/Components/Pages/Home/HomeIndexPage.razor` (f2-blazor): created
- `Shop.Mvc/Components/Pages/Home/HomeMenuChild.razor` (f2-blazor): created
- `Shop.Mvc/Components/Pages/Home/HomeProductPage.razor` (f2-blazor): created
- `Shop.Mvc/Components/Routes.razor` (f2-blazor): created
- `Shop.Mvc/Components/_Imports.razor` (f2-blazor): created
- `Shop.Mvc/Program.cs` (f2-blazor): created
- note: base: legacy cutoff (no Mode A migration for this repo yet)
- note: B1 deterministic upgrade of the project (4 change(s))
- note: web project: Microsoft.NET.Sdk.Web (ASP.NET Core shared framework)
- note: route facts: code (controllers + RouteConfig) cross-checked with 4 graph Endpoint node(s)
- note: Shop.Mvc/Views/Home/Index.cshtml: no @model, the component uses LmaView<object>
- note: Shop.Mvc/Views/Home/Menu.cshtml: no @model, the component uses LmaView<object>
- note: Shop.Mvc/Views/Home/_Promo.cshtml: no @model, the component uses LmaView<object>
- note: no ASP.NET Core host in the project (Mode A has not run): Program.cs generated (MVC services + routes for the bridge, static folders, Blazor static SSR)
- note: csproj: legacy views removed from Content, components added
- left for the agent: Shop.Mvc/Helpers/HtmlExtensions.cs:8 htmlhelper-extension: HtmlHelper extension method: port to IHtmlHelper with identical output (the components call it through IHtmlHelper)
- left for the agent: Shop.Mvc/Controllers/HomeController.cs:39 child-action-only: [ChildActionOnly] action: rendered by a child component through the bridge; the attribute does not exist in ASP.NET Core
- left for the agent: Shop.Mvc/Helpers/HtmlExtensions.cs:8 html-string: MvcHtmlString -> IHtmlContent / HtmlString
- left for the agent: Shop.Mvc/Helpers/HtmlExtensions.cs:10 html-string: MvcHtmlString -> IHtmlContent / HtmlString
- left for the agent: Shop.Mvc/Views/Home/Contact.cshtml:1 client-script: the view includes scripts (client-side behaviour): kept as static tags on the SSR page; a person decides whether a part needs interactivity
- left for the agent: Shop.Mvc/Views/Home/Index.cshtml:7 htmlhelper-extension-call: call to the project's HtmlHelper extension Badge: port it to IHtmlHelper with identical output
- left for the agent: Shop.Mvc/Views/Shared/_Layout.cshtml:11 child-action: child action: rendered by a child component that runs the action; a person checks it (MVC 5 child actions do not exist in ASP.NET Core)

## Agent

- attempt 1: errors before 10023, after 0; 24 turns, 23 tool calls, $0.299, 82.9 s. Shop.Mvc now builds on .NET 10 with no errors or warnings. The render check returned 200 for all five pages (`/`, `/Home`, `/Home/Contact`, `/Home/Product/1`, `/Home/Product/7`) and found no differences from the ASP.NET Core MVC views. Only the B1 upgrade had run, so I ported the four C# files that 

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (25)

- `Shop.Mvc/App_Start/BundleConfig.cs`
- `Shop.Mvc/App_Start/RouteConfig.cs`
- `Shop.Mvc/Components/App.razor`
- `Shop.Mvc/Components/Layout/MainLayout.razor`
- `Shop.Mvc/Components/Lma/LmaMvc.cs`
- `Shop.Mvc/Components/Pages/Home/HomeContactPage.razor`
- `Shop.Mvc/Components/Pages/Home/HomeIndexPage.razor`
- `Shop.Mvc/Components/Pages/Home/HomeMenuChild.razor`
- `Shop.Mvc/Components/Pages/Home/HomeProductPage.razor`
- `Shop.Mvc/Components/Routes.razor`
- `Shop.Mvc/Components/Views/Home/HomeContactView.razor`
- `Shop.Mvc/Components/Views/Home/HomeIndexView.razor`
- `Shop.Mvc/Components/Views/Home/HomeMenuView.razor`
- `Shop.Mvc/Components/Views/Home/HomePromoView.razor`
- `Shop.Mvc/Components/_Imports.razor`
- `Shop.Mvc/Controllers/HomeController.cs`
- `Shop.Mvc/Helpers/HtmlExtensions.cs`
- `Shop.Mvc/Program.cs`
- `Shop.Mvc/Shop.Mvc.csproj`
- `Shop.Mvc/Views/Home/Contact.cshtml`
- `Shop.Mvc/Views/Home/Index.cshtml`
- `Shop.Mvc/Views/Home/Menu.cshtml`
- `Shop.Mvc/Views/Home/_Promo.cshtml`
- `Shop.Mvc/Views/Shared/_Layout.cshtml`
- `Shop.Mvc/Views/_ViewStart.cshtml`

## Render check (new side only; this is not UI parity)

- app started: yes; 5 page(s) requested, 3 asset(s); 5.4 s; result: passed

| URL | HTTP | View | Result |
|---|---:|---|---|
| `/` | 200 | Home/Index.cshtml | ok |
| `/Home` | 200 | Home/Index.cshtml | ok |
| `/Home/Contact` | 200 | Home/Contact.cshtml | ok |
| `/Home/Product/1` | 200 | Home/Index.cshtml | ok |
| `/Home/Product/7` | 200 | Home/Index.cshtml | ok |

- assets served: 3/3
- views not reached by the crawl (need a POST, data or a link): `Home/Menu.cshtml`

## Structure comparison (new side vs the Razor-views build; not UI parity)

- reference: Razor-views build (workspaces/mvc-views/ui/shop/run/ui-shop-mvc/app); 5/5 page(s) structurally identical; result: passed
- normalised before comparing: attribute order, whitespace between tags, self-closing syntax, HTML comments; class names compared as a set; anti-forgery token value and its position in the form (the form must carry one); Blazor's `_handler` hidden field (SSR form name); form `action` missing on one side and equal to the page URL on the other; dates and times in text

| URL | HTTP new / Razor views | lines | Result |
|---|---|---:|---|
| `/` | 200 / 200 | 35 / 35 | identical |
| `/Home` | 200 / 200 | 35 / 35 | identical |
| `/Home/Contact` | 200 / 200 | 44 / 44 | identical |
| `/Home/Product/1` | 200 / 200 | 35 / 35 | identical |
| `/Home/Product/7` | 200 / 200 | 35 / 35 | identical |

## Rule pack f2_blazor

- 4 view(s) -> 4 component(s); 3 page(s); 41 rewrite(s); 10 helper call(s) rendered through IHtmlHelper; 0 not converted; 7 flag(s), 5 for a person

| Page | Routes | Route source | POST | Notes |
|---|---|---|---|---|
| HomeIndexPage | `/`, `/Home`, `/Home/Index` | conventional route {controller=Home}/{action=Index}/{id?} + Shop.Mvc/Controllers/HomeController.cs:9; graph Endpoint 'ANY /Home/Index' | - |  |
| HomeContactPage | `/Home/Contact` | conventional route {controller=Home}/{action=Index}/{id?} + Shop.Mvc/Controllers/HomeController.cs:16; graph Endpoint 'POST /Home/Contact' | Home.Contact | POST Contact: form 'home-contact' binds the posted fields under their legacy names (form fields only; MVC also read route and query values; conversion errors ar |
| HomeProductPage | `/Home/Product`, `/Home/Product/{id:int?}` | conventional route {controller=Home}/{action=Index}/{id?} + Shop.Mvc/Controllers/HomeController.cs:34; graph Endpoint 'ANY /Home/Product' | - |  |

- flag (person + agent) `Shop.Mvc/Helpers/HtmlExtensions.cs:8` htmlhelper-extension: HtmlHelper extension method: port to IHtmlHelper with identical output (the components call it through IHtmlHelper)
- flag (person + agent) `Shop.Mvc/Controllers/HomeController.cs:39` child-action-only: [ChildActionOnly] action: rendered by a child component through the bridge; the attribute does not exist in ASP.NET Core
- flag (agent) `Shop.Mvc/Helpers/HtmlExtensions.cs:8` html-string: MvcHtmlString -> IHtmlContent / HtmlString
- flag (agent) `Shop.Mvc/Helpers/HtmlExtensions.cs:10` html-string: MvcHtmlString -> IHtmlContent / HtmlString
- flag (person + agent) `Shop.Mvc/Views/Home/Contact.cshtml:1` client-script: the view includes scripts (client-side behaviour): kept as static tags on the SSR page; a person decides whether a part needs interactivity
- flag (person + agent) `Shop.Mvc/Views/Home/Index.cshtml:7` htmlhelper-extension-call: call to the project's HtmlHelper extension Badge: port it to IHtmlHelper with identical output
- flag (person + agent) `Shop.Mvc/Views/Shared/_Layout.cshtml:11` child-action: child action: rendered by a child component that runs the action; a person checks it (MVC 5 child actions do not exist in ASP.NET Core)

## What the fix worker changed (after the deterministic commit)

- 4 file(s), 109 diff line(s); full diff: `blazor-shop-mvc-worker.diff`
  - `Shop.Mvc/App_Start/BundleConfig.cs`
  - `Shop.Mvc/App_Start/RouteConfig.cs`
  - `Shop.Mvc/Controllers/HomeController.cs`
  - `Shop.Mvc/Helpers/HtmlExtensions.cs`
