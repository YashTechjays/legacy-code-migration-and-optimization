# Evidence: eShopLegacyMVC (compiles)

Project `eshop-legacy`, repo `eshop-mvc`, unit `src/eShopLegacyMVC/eShopLegacyMVC.csproj` (mvc (UI)). Path F2 .NET UI -> ASP.NET Core Razor (.NET 10). Legacy cutoff `63bc9ec4414d`, branch `lma/unit/ui-eshoplegacymvc`, commit `fdc462608fd2`. Generated 2026-12-08T11:11:02+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | 0 error(s), 9 warning(s) (views compiled with the project) |
| 2 | existing tests covering the unit pass, unchanged | not run | no test project references this project |
| 3 | characterization tests from recorded traffic | not run | no recorded traffic for this project (traffic recording is not approved) |
| 4 | database diff | not run | no database snapshot (DB snapshots are not approved; the database is kept as is) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | passed | 13/13 screens identical (incl. 0 hidden): text 13, forms 13, links 13, interactions 13, screenshot 13 (worst 0.04%, threshold 1.00%); legacy on the Windows host (gcp:lma-windows-host/us-central1-a e2-standard-4) |
| 7 | performance baseline | not run | no performance baseline (optimization comes after parity) |

## Guards

- none fired
- methods: 0 legacy, 0 migrated

## UI parity cases (rung 6)

| Case | Hidden | Result | Screenshot diff | Problems |
|---|---|---|---:|---|
| p00-root | no | passed | 0.02% |  |
| p01-catalog | no | passed | 0.02% |  |
| p02-catalog-create | no | passed | 0.03% |  |
| p03-catalog-edit-1 | no | passed | 0.03% |  |
| p04-catalog-details-1 | no | passed | 0.03% |  |
| p05-catalog-delete-1 | no | passed | 0.03% |  |
| p06-catalog-edit-2 | no | passed | 0.03% |  |
| p07-catalog-details-2 | no | passed | 0.03% |  |
| p08-catalog-delete-2 | no | passed | 0.03% |  |
| p09-pagesize-10-pageindex-1 | no | passed | 0.02% |  |
| p10-pagesize-10-pageindex-1 | no | passed | 0.04% |  |
| p11-pagesize-10-pageindex-2 | no | passed | 0.02% |  |
| p12-pagesize-10-pageindex-0 | no | passed | 0.02% |  |

## Deterministic changes (rule pack)

- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:73` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("Edit", "Edit", new { id = item.Id }, new { @class = "esh-table` -> `<a asp-action="Edit" asp-route-id="@(item.Id)" class="esh-table-link">Edit</a>`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:74` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("Details", "Details", new { id = item.Id }, new { @class = "esh` -> `<a asp-action="Details" asp-route-id="@(item.Id)" class="esh-table-link">Details</a>`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:75` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("Delete", "Delete", new { id = item.Id }, new { @class = "esh-t` -> `<a asp-action="Delete" asp-route-id="@(item.Id)" class="esh-table-link">Delete</a>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:15` (f2): Html.ValidationSummary -> tag helper: `@Html.ValidationSummary(true, "", new { @class = "text-danger" })` -> `<div asp-validation-summary="ModelOnly" class="text-danger"></div>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:17` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.Name, htmlAttributes: new { @class = "control-labe` -> `<label asp-for="Name" class="control-label col-md-2"></label>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:20` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.Name, "", new { @class = "text-danger"` -> `<span asp-validation-for="Name" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:25` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.Description, htmlAttributes: new { @class = "contr` -> `<label asp-for="Description" class="control-label col-md-2"></label>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:28` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.Description, "", new { @class = "text-` -> `<span asp-validation-for="Description" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:33` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.CatalogBrandId, htmlAttributes: new { @class = "co` -> `<label asp-for="CatalogBrandId" class="control-label col-md-2"></label>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:36` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.CatalogBrandId, "", new { @class = "te` -> `<span asp-validation-for="CatalogBrandId" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:41` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.CatalogTypeId, htmlAttributes: new { @class = "con` -> `<label asp-for="CatalogTypeId" class="control-label col-md-2"></label>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:44` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.CatalogTypeId, "", new { @class = "tex` -> `<span asp-validation-for="CatalogTypeId" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:49` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.Price, htmlAttributes: new { @class = "control-lab` -> `<label asp-for="Price" class="control-label col-md-2"></label>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:52` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.Price, "", new { @class = "text-danger` -> `<span asp-validation-for="Price" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:57` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.PictureFileName, htmlAttributes: new { @class = "c` -> `<label asp-for="PictureFileName" class="control-label col-md-2"></label>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:66` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.AvailableStock, htmlAttributes: new { @class = "co` -> `<label asp-for="AvailableStock" class="control-label col-md-2"></label>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:69` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.AvailableStock, "", new { @class = "te` -> `<span asp-validation-for="AvailableStock" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:74` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.RestockThreshold, htmlAttributes: new { @class = "` -> `<label asp-for="RestockThreshold" class="control-label col-md-2"></label>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:77` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.RestockThreshold, "", new { @class = "` -> `<span asp-validation-for="RestockThreshold" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:82` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.MaxStockThreshold, htmlAttributes: new { @class = ` -> `<label asp-for="MaxStockThreshold" class="control-label col-md-2"></label>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:85` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.MaxStockThreshold, "", new { @class = ` -> `<span asp-validation-for="MaxStockThreshold" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:91` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("[ Cancel ]", "Index", null, new { @class = "btn esh-button esh` -> `<a asp-action="Index" class="btn esh-button esh-button-secondary">[ Cancel ]</a>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:103` (f2): Scripts.Render -> static tags: `@Scripts.Render("~/bundles/jqueryval")` -> `<script src="~/Scripts/jquery.validate.js"></script>
    <script src="~/Scripts/jquery.validate.unobtrusive.js"></script`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:92` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("[ Cancel ]", "Index", null, new { @class = "btn esh-button esh` -> `<a asp-action="Index" class="btn esh-button esh-button-secondary">[ Cancel ]</a>`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:88` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("Edit", "Edit", new { id = Model.Id }, new { @class = "esh-link` -> `<a asp-action="Edit" asp-route-id="@(Model.Id)" class="esh-link-item">Edit</a>`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:89` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("Back to List", "Index", null, new { @class = "esh-link-item" }` -> `<a asp-action="Index" class="esh-link-item">Back to List</a>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:17` (f2): Html.ValidationSummary -> tag helper: `@Html.ValidationSummary(true, "", new { @class = "text-danger" })` -> `<div asp-validation-summary="ModelOnly" class="text-danger"></div>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:18` (f2): Html.HiddenFor -> tag helper: `@Html.HiddenFor(model => model.Id)` -> `<input asp-for="Id" type="hidden" />`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:21` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.Name, htmlAttributes: new { @class = "control-labe` -> `<label asp-for="Name" class="control-label col-md-4"></label>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:24` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.Name, "", new { @class = "text-danger"` -> `<span asp-validation-for="Name" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:29` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.Description, htmlAttributes: new { @class = "contr` -> `<label asp-for="Description" class="control-label col-md-4"></label>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:32` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.Description, "", new { @class = "text-` -> `<span asp-validation-for="Description" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:37` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.CatalogBrandId, "CatalogBrandId", htmlAttributes: ` -> `<label asp-for="CatalogBrandId" class="control-label col-md-4">CatalogBrandId</label>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:40` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.CatalogBrandId, "", new { @class = "te` -> `<span asp-validation-for="CatalogBrandId" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:45` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.CatalogTypeId, "CatalogTypeId", htmlAttributes: ne` -> `<label asp-for="CatalogTypeId" class="control-label col-md-4">CatalogTypeId</label>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:48` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.CatalogTypeId, "", new { @class = "tex` -> `<span asp-validation-for="CatalogTypeId" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:53` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.Price, htmlAttributes: new { @class = "control-lab` -> `<label asp-for="Price" class="control-label col-md-4"></label>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:56` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.Price, "", new { @class = "text-danger` -> `<span asp-validation-for="Price" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:61` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.PictureFileName, htmlAttributes: new { @class = "c` -> `<label asp-for="PictureFileName" class="control-label col-md-4"></label>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:64` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.PictureFileName, "", new { @class = "t` -> `<span asp-validation-for="PictureFileName" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:69` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.AvailableStock, htmlAttributes: new { @class = "co` -> `<label asp-for="AvailableStock" class="control-label col-md-4"></label>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:72` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.AvailableStock, "", new { @class = "te` -> `<span asp-validation-for="AvailableStock" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:77` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.RestockThreshold, htmlAttributes: new { @class = "` -> `<label asp-for="RestockThreshold" class="control-label col-md-4"></label>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:80` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.RestockThreshold, "", new { @class = "` -> `<span asp-validation-for="RestockThreshold" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:85` (f2): Html.LabelFor -> tag helper: `@Html.LabelFor(model => model.MaxStockThreshold, htmlAttributes: new { @class = ` -> `<label asp-for="MaxStockThreshold" class="control-label col-md-4"></label>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:88` (f2): Html.ValidationMessageFor -> tag helper: `@Html.ValidationMessageFor(model => model.MaxStockThreshold, "", new { @class = ` -> `<span asp-validation-for="MaxStockThreshold" class="text-danger"></span>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:94` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("[ Cancel ]", "Index", null, new { @class = "btn esh-button esh` -> `<a asp-action="Index" class="btn esh-button esh-button-secondary">[ Cancel ]</a>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:104` (f2): Scripts.Render -> static tags: `@Scripts.Render("~/bundles/jqueryval")` -> `<script src="~/Scripts/jquery.validate.js"></script>
    <script src="~/Scripts/jquery.validate.unobtrusive.js"></script`
- `src/eShopLegacyMVC/Views/Catalog/Index.cshtml:9` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("Create New", "Create", null, new { @class = "btn esh-button es` -> `<a asp-action="Create" class="btn esh-button esh-button-primary">Create New</a>`
- `src/eShopLegacyMVC/Views/Catalog/Index.cshtml:12` (f2): Html.Partial -> tag helper: `@Html.Partial("CatalogTable", Model.Data)` -> `<partial name="CatalogTable" model="Model.Data" />`
- `src/eShopLegacyMVC/Views/Catalog/Index.cshtml:21` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("Previous", "Index", new { pageSize = Model.ItemsPerPage, pageI` -> `<a asp-action="Index" asp-route-pageSize="@(Model.ItemsPerPage)" asp-route-pageIndex="@(Model.ActualPage - 1)" class="es`
- `src/eShopLegacyMVC/Views/Catalog/Index.cshtml:25` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("Previous", "Index", new { pageSize = Model.ItemsPerPage, pageI` -> `<a asp-action="Index" asp-route-pageSize="@(Model.ItemsPerPage)" asp-route-pageIndex="@(Model.ActualPage - 1)" class="es`
- `src/eShopLegacyMVC/Views/Catalog/Index.cshtml:34` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("Next", "Index", new { pageSize = Model.ItemsPerPage, pageIndex` -> `<a asp-action="Index" asp-route-pageSize="@(Model.ItemsPerPage)" asp-route-pageIndex="@(Model.ActualPage + 1)" class="es`
- `src/eShopLegacyMVC/Views/Catalog/Index.cshtml:38` (f2): Html.ActionLink -> tag helper: `@Html.ActionLink("Next", "Index", new { pageSize = Model.ItemsPerPage, pageIndex` -> `<a asp-action="Index" asp-route-pageSize="@(Model.ItemsPerPage)" asp-route-pageIndex="@(Model.ActualPage + 1)" class="es`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:7` (f2): Styles.Render -> static tags: `@Styles.Render("~/Content/css")` -> `<link href="~/Content/bootstrap.css" rel="stylesheet" />
    <link href="~/Content/custom.css" rel="stylesheet" />
    <`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:8` (f2): Scripts.Render -> static tags: `@Scripts.Render("~/bundles/modernizr")` -> `<script src="~/Scripts/modernizr-2.6.2.js"></script>
    <script src="~/Scripts/modernizr-2.8.3.js"></script>`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:35` (f2): httpcontext-current: HttpContext.Current. -> Context.: `HttpContext.Current.` -> `Context.`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:35` (f2): httpcontext-current: HttpContext.Current. -> Context.: `HttpContext.Current.` -> `Context.`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:43` (f2): Scripts.Render -> static tags: `@Scripts.Render("~/bundles/jquery")` -> `<script src="~/Scripts/jquery-3.3.1.js"></script>`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:44` (f2): Scripts.Render -> static tags: `@Scripts.Render("~/bundles/bootstrap")` -> `<script src="~/Scripts/bootstrap.js"></script>
    <script src="~/Scripts/respond.js"></script>`
- `src/eShopLegacyMVC/Views/_ViewImports.cshtml` (f2): created from src/eShopLegacyMVC/Views/web.config namespaces (dropped: System.Web.Mvc, System.Web.Mvc.Ajax, System.Web.Mvc.Html, System.Web.Optimization, System.Web.Routing) + MVC tag helpers
- note: base: Mode A migration branch c3adaf9f7cd4 (workspaces/eshop-legacy/migration/eshop-mvc/mirror)
- note: views reset to the legacy cutoff: src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml, src/eShopLegacyMVC/Views/Catalog/Create.cshtml, src/eShopLegacyMVC/Views/Catalog/Delete.cshtml, src/eShopLegacyMVC/Views/Catalog/Details.cshtml, src/eShopLegacyMVC/Views/Catalog/Edit.cshtml, src/eShopLegacyMVC/Views/Catalog/Index.cshtml, src/eShopLegacyMVC/Views/Shared/_Layout.cshtml, src/eShopLegacyMVC/Views/_ViewImports.cshtml (removed; not in the legacy project)
- left for the agent: src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:35 session-in-view: Session indexer: ASP.NET Core session stores strings/bytes (Context.Session.GetString)

## Agent

- attempt 1: errors before 10002, after 0; 6 turns, 5 tool calls, $0.055, 23.6 s. I made one small fix in `_Layout.cshtml`. The project now builds on .NET 10 with 0 errors, and every page I requested (13 URLs: Index with several paging values, Create, and Edit, Details and Delete for items 1 and 2) returned 200 with no render failures.

**What I changed**
- The footer in `Views/S

## Build

- final build: ok, 0 error(s), 9 warning(s)

## Files changed (1)

- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Views/Shared/_Layout.cshtml`

## Render check (new side only; this is not UI parity)

- app started: yes; 13 page(s) requested, 26 asset(s); 4.1 s; result: passed
- stand-in setting (run copy only): eShopLegacyMVC.dll.config: UseMockData=true
- stand-in setting (run copy only): appsettings.json: UseMockData=true

| URL | HTTP | View | Result |
|---|---:|---|---|
| `/` | 200 | Catalog/Index.cshtml | ok |
| `/Catalog` | 200 | Catalog/Index.cshtml | ok |
| `/Catalog/Create` | 200 | Catalog/Create.cshtml | ok |
| `/Catalog/Edit/1` | 200 | Catalog/Edit.cshtml | ok |
| `/Catalog/Details/1` | 200 | Catalog/Details.cshtml | ok |
| `/Catalog/Delete/1` | 200 | Catalog/Delete.cshtml | ok |
| `/Catalog/Edit/2` | 200 | Catalog/Edit.cshtml | ok |
| `/Catalog/Details/2` | 200 | Catalog/Details.cshtml | ok |
| `/Catalog/Delete/2` | 200 | Catalog/Delete.cshtml | ok |
| `/?pageSize=10&pageIndex=-1` | 200 | Catalog/Index.cshtml | ok |
| `/?pageSize=10&pageIndex=1` | 200 | Catalog/Index.cshtml | ok |
| `/?pageSize=10&pageIndex=-2` | 200 | Catalog/Index.cshtml | ok |
| `/?pageSize=10&pageIndex=0` | 200 | Catalog/Index.cshtml | ok |

- assets served: 26/26

## Rule pack f2_razor

- 9 view(s); 61 rewrite(s); 74 helper call(s) kept (same output on IHtmlHelper); 0 not converted; 1 flag(s), 0 for a person
- kept: AntiForgeryToken x3, DisplayFor x27, DisplayNameFor x27, DropDownList x4, EditorFor x13
- bundle `~/Content/css` -> `~/Content/bootstrap.css`, `~/Content/custom.css`, `~/Content/base.css`, `~/Content/Site.css`
- bundle `~/bundles/bootstrap` -> `~/Scripts/bootstrap.js`, `~/Scripts/respond.js`
- bundle `~/bundles/jquery` -> `~/Scripts/jquery-3.3.1.js`
- bundle `~/bundles/jqueryval` -> `~/Scripts/jquery.validate.js`, `~/Scripts/jquery.validate.unobtrusive.js`
- bundle `~/bundles/modernizr` -> `~/Scripts/modernizr-2.6.2.js`, `~/Scripts/modernizr-2.8.3.js`
- flag (agent) `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:35` session-in-view: Session indexer: ASP.NET Core session stores strings/bytes (Context.Session.GetString)
