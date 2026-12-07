# Evidence: eShopLegacyMVC (needs-review)

Project `blz-eshop-legacy`, repo `eshop-mvc`, unit `src/eShopLegacyMVC/eShopLegacyMVC.csproj` (mvc (UI)). Path F2 .NET UI -> Blazor Web App, static SSR (.NET 10). Legacy cutoff `63bc9ec4414d`, branch `lma/unit/blazor-eshoplegacymvc`, commit `fa644a6a3a97`. Generated 2026-12-07T20:28:51+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | 0 error(s), 9 warning(s) (components compiled with the project) |
| 2 | existing tests covering the unit pass, unchanged | not run | no test project references this project |
| 3 | characterization tests from recorded traffic | not run | no recorded traffic for this project (traffic recording is not approved) |
| 4 | database diff | not run | no database snapshot (DB snapshots are not approved; the database is kept as is) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | NOT run against the legacy app: UI parity needs the legacy .NET Framework UI running, which needs the Windows host (D25: cloud Windows VM, account still open). What ran instead covers the new side only: the render check, and the HTML structure comparison with the Razor-views build of the same pages (another port, not the legacy app) |
| 7 | performance baseline | not run | no performance baseline (optimization comes after parity) |

## Guards

- **2 UI item(s) need a person: client-script Create.cshtml:1; client-script Edit.cshtml:1**
- methods: 98 legacy, 121 migrated

## Deterministic changes (rule pack)

- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:1` (f2-blazor): @model IEnumerable<eShopLegacyMVC.Models.CatalogItem> -> @inherits LmaView<IEnumerable<eShopLegacyMVC.Models.CatalogItem>>: `@model IEnumerable<eShopLegacyMVC.Models.CatalogItem>` -> ``
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:9` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.Name)` -> `@H(Html.DisplayNameFor(model => model.Name))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:12` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.Description)` -> `@H(Html.DisplayNameFor(model => model.Description))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:15` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.CatalogBrand.Brand)` -> `@H(Html.DisplayNameFor(model => model.CatalogBrand.Brand))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:18` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.CatalogType.Type)` -> `@H(Html.DisplayNameFor(model => model.CatalogType.Type))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:21` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.Price)` -> `@H(Html.DisplayNameFor(model => model.Price))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:24` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.PictureFileName)` -> `@H(Html.DisplayNameFor(model => model.PictureFileName))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:27` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.AvailableStock)` -> `@H(Html.DisplayNameFor(model => model.AvailableStock))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:30` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.RestockThreshold)` -> `@H(Html.DisplayNameFor(model => model.RestockThreshold))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:33` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.MaxStockThreshold)` -> `@H(Html.DisplayNameFor(model => model.MaxStockThreshold))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:46` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(modelItem => item.Name)` -> `@H(Html.DisplayFor(modelItem => item.Name))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:49` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(modelItem => item.Description)` -> `@H(Html.DisplayFor(modelItem => item.Description))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:52` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(modelItem => item.CatalogBrand.Brand)` -> `@H(Html.DisplayFor(modelItem => item.CatalogBrand.Brand))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:55` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(modelItem => item.CatalogType.Type)` -> `@H(Html.DisplayFor(modelItem => item.CatalogType.Type))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:58` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(modelItem => item.Price)` -> `@H(Html.DisplayFor(modelItem => item.Price))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:61` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(modelItem => item.PictureFileName)` -> `@H(Html.DisplayFor(modelItem => item.PictureFileName))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:64` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(modelItem => item.AvailableStock)` -> `@H(Html.DisplayFor(modelItem => item.AvailableStock))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:67` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(modelItem => item.RestockThreshold)` -> `@H(Html.DisplayFor(modelItem => item.RestockThreshold))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:70` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(modelItem => item.MaxStockThreshold)` -> `@H(Html.DisplayFor(modelItem => item.MaxStockThreshold))`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:73` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("Edit", "Edit", new { id = item.Id }, new { @class = "esh-table` -> `<a href="@(Url.Action("Edit", new { id = item.Id }))" class="esh-table-link">Edit</a>`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:74` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("Details", "Details", new { id = item.Id }, new { @class = "esh` -> `<a href="@(Url.Action("Details", new { id = item.Id }))" class="esh-table-link">Details</a>`
- `src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:75` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("Delete", "Delete", new { id = item.Id }, new { @class = "esh-t` -> `<a href="@(Url.Action("Delete", new { id = item.Id }))" class="esh-table-link">Delete</a>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:1` (f2-blazor): @model eShopLegacyMVC.Models.CatalogItem -> @inherits LmaView<eShopLegacyMVC.Models.CatalogItem>: `@model eShopLegacyMVC.Models.CatalogItem` -> ``
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:10` (f2-blazor): Html.BeginForm -> <EditForm> (SSR form post, antiforgery included): `@using (Html.BeginForm())
{` -> `<EditForm Model="FormModel" FormName="catalog-create" method="post">`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:12` (f2-blazor): Html.AntiForgeryToken -> EditForm's token: `@Html.AntiForgeryToken()` -> ``
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:15` (f2-blazor): Html.ValidationSummary -> @H(Html.ValidationSummary) (ASP.NET Core IHtmlHelper): `@Html.ValidationSummary(true, "", new { @class = "text-danger" })` -> `@H(Html.ValidationSummary(true, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:17` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.Name, htmlAttributes: new { @class = "control-labe` -> `@H(Html.LabelFor(model => model.Name, htmlAttributes: new { @class = "control-label col-md-2" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:19` (f2-blazor): Html.EditorFor -> @H(Html.EditorFor) (ASP.NET Core IHtmlHelper): `@Html.EditorFor(model => model.Name, new { htmlAttributes = new { @class = "form` -> `@H(Html.EditorFor(model => model.Name, new { htmlAttributes = new { @class = "form-control" } }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:20` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.Name, "", new { @class = "text-danger"` -> `@H(Html.ValidationMessageFor(model => model.Name, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:25` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.Description, htmlAttributes: new { @class = "contr` -> `@H(Html.LabelFor(model => model.Description, htmlAttributes: new { @class = "control-label col-md-2" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:27` (f2-blazor): Html.EditorFor -> @H(Html.EditorFor) (ASP.NET Core IHtmlHelper): `@Html.EditorFor(model => model.Description, new { htmlAttributes = new { @class ` -> `@H(Html.EditorFor(model => model.Description, new { htmlAttributes = new { @class = "form-control" } }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:28` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.Description, "", new { @class = "text-` -> `@H(Html.ValidationMessageFor(model => model.Description, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:33` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.CatalogBrandId, htmlAttributes: new { @class = "co` -> `@H(Html.LabelFor(model => model.CatalogBrandId, htmlAttributes: new { @class = "control-label col-md-2" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:35` (f2-blazor): Html.DropDownList -> @H(Html.DropDownList) (ASP.NET Core IHtmlHelper): `@Html.DropDownList("CatalogBrandId", null, htmlAttributes: new { @class = "form-` -> `@H(Html.DropDownList("CatalogBrandId", null, htmlAttributes: new { @class = "form-control" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:36` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.CatalogBrandId, "", new { @class = "te` -> `@H(Html.ValidationMessageFor(model => model.CatalogBrandId, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:41` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.CatalogTypeId, htmlAttributes: new { @class = "con` -> `@H(Html.LabelFor(model => model.CatalogTypeId, htmlAttributes: new { @class = "control-label col-md-2" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:43` (f2-blazor): Html.DropDownList -> @H(Html.DropDownList) (ASP.NET Core IHtmlHelper): `@Html.DropDownList("CatalogTypeId", null, htmlAttributes: new { @class = "form-c` -> `@H(Html.DropDownList("CatalogTypeId", null, htmlAttributes: new { @class = "form-control" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:44` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.CatalogTypeId, "", new { @class = "tex` -> `@H(Html.ValidationMessageFor(model => model.CatalogTypeId, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:49` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.Price, htmlAttributes: new { @class = "control-lab` -> `@H(Html.LabelFor(model => model.Price, htmlAttributes: new { @class = "control-label col-md-2" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:51` (f2-blazor): Html.EditorFor -> @H(Html.EditorFor) (ASP.NET Core IHtmlHelper): `@Html.EditorFor(model => model.Price, new { htmlAttributes = new { @class = "for` -> `@H(Html.EditorFor(model => model.Price, new { htmlAttributes = new { @class = "form-control" } }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:52` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.Price, "", new { @class = "text-danger` -> `@H(Html.ValidationMessageFor(model => model.Price, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:57` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.PictureFileName, htmlAttributes: new { @class = "c` -> `@H(Html.LabelFor(model => model.PictureFileName, htmlAttributes: new { @class = "control-label col-md-2" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:66` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.AvailableStock, htmlAttributes: new { @class = "co` -> `@H(Html.LabelFor(model => model.AvailableStock, htmlAttributes: new { @class = "control-label col-md-2" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:68` (f2-blazor): Html.EditorFor -> @H(Html.EditorFor) (ASP.NET Core IHtmlHelper): `@Html.EditorFor(model => model.AvailableStock, new { htmlAttributes = new { @cla` -> `@H(Html.EditorFor(model => model.AvailableStock, new { htmlAttributes = new { @class = "form-control" } }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:69` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.AvailableStock, "", new { @class = "te` -> `@H(Html.ValidationMessageFor(model => model.AvailableStock, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:74` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.RestockThreshold, htmlAttributes: new { @class = "` -> `@H(Html.LabelFor(model => model.RestockThreshold, htmlAttributes: new { @class = "control-label col-md-2" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:76` (f2-blazor): Html.EditorFor -> @H(Html.EditorFor) (ASP.NET Core IHtmlHelper): `@Html.EditorFor(model => model.RestockThreshold, new { htmlAttributes = new { @c` -> `@H(Html.EditorFor(model => model.RestockThreshold, new { htmlAttributes = new { @class = "form-control" } }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:77` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.RestockThreshold, "", new { @class = "` -> `@H(Html.ValidationMessageFor(model => model.RestockThreshold, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:82` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.MaxStockThreshold, htmlAttributes: new { @class = ` -> `@H(Html.LabelFor(model => model.MaxStockThreshold, htmlAttributes: new { @class = "control-label col-md-2" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:84` (f2-blazor): Html.EditorFor -> @H(Html.EditorFor) (ASP.NET Core IHtmlHelper): `@Html.EditorFor(model => model.MaxStockThreshold, new { htmlAttributes = new { @` -> `@H(Html.EditorFor(model => model.MaxStockThreshold, new { htmlAttributes = new { @class = "form-control" } }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:85` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.MaxStockThreshold, "", new { @class = ` -> `@H(Html.ValidationMessageFor(model => model.MaxStockThreshold, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:91` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("[ Cancel ]", "Index", null, new { @class = "btn esh-button esh` -> `<a href="@(Url.Action("Index"))" class="btn esh-button esh-button-secondary">[ Cancel ]</a>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:96` (f2-blazor): form end: `}` -> `</EditForm>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:102` (f2-blazor): @section -> <SectionContent>: `@section Scripts {` -> `<SectionContent SectionName="scripts">`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:103` (f2-blazor): Scripts.Render -> static tags: `@Scripts.Render("~/bundles/jqueryval")` -> `<script src="/Scripts/jquery.validate.js"></script>
    <script src="/Scripts/jquery.validate.unobtrusive.js"></script>`
- `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:104` (f2-blazor): @section end: `}` -> `</SectionContent>`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:1` (f2-blazor): @model eShopLegacyMVC.Models.CatalogItem -> @inherits LmaView<eShopLegacyMVC.Models.CatalogItem>: `@model eShopLegacyMVC.Models.CatalogItem` -> ``
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:15` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.Name)` -> `@H(Html.DisplayNameFor(model => model.Name))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:19` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.Name)` -> `@H(Html.DisplayFor(model => model.Name))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:23` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.Description)` -> `@H(Html.DisplayNameFor(model => model.Description))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:27` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.Description)` -> `@H(Html.DisplayFor(model => model.Description))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:31` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.CatalogBrand.Brand)` -> `@H(Html.DisplayNameFor(model => model.CatalogBrand.Brand))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:35` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.CatalogBrand.Brand)` -> `@H(Html.DisplayFor(model => model.CatalogBrand.Brand))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:39` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.CatalogType.Type)` -> `@H(Html.DisplayNameFor(model => model.CatalogType.Type))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:43` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.CatalogType.Type)` -> `@H(Html.DisplayFor(model => model.CatalogType.Type))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:46` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.Price)` -> `@H(Html.DisplayNameFor(model => model.Price))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:50` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.Price)` -> `@H(Html.DisplayFor(model => model.Price))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:54` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.PictureFileName)` -> `@H(Html.DisplayNameFor(model => model.PictureFileName))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:58` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.PictureFileName)` -> `@H(Html.DisplayFor(model => model.PictureFileName))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:62` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.AvailableStock)` -> `@H(Html.DisplayNameFor(model => model.AvailableStock))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:66` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.AvailableStock)` -> `@H(Html.DisplayFor(model => model.AvailableStock))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:70` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.RestockThreshold)` -> `@H(Html.DisplayNameFor(model => model.RestockThreshold))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:74` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.RestockThreshold)` -> `@H(Html.DisplayFor(model => model.RestockThreshold))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:78` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.MaxStockThreshold)` -> `@H(Html.DisplayNameFor(model => model.MaxStockThreshold))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:82` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.MaxStockThreshold)` -> `@H(Html.DisplayFor(model => model.MaxStockThreshold))`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:89` (f2-blazor): Html.BeginForm -> <EditForm> (SSR form post, antiforgery included): `@using (Html.BeginForm())
                {` -> `<EditForm Model="FormModel" FormName="catalog-delete" method="post">`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:91` (f2-blazor): Html.AntiForgeryToken -> EditForm's token: `@Html.AntiForgeryToken()` -> ``
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:92` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("[ Cancel ]", "Index", null, new { @class = "btn esh-button esh` -> `<a href="@(Url.Action("Index"))" class="btn esh-button esh-button-secondary">[ Cancel ]</a>`
- `src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:94` (f2-blazor): form end: `}` -> `</EditForm>`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:1` (f2-blazor): @model eShopLegacyMVC.Models.CatalogItem -> @inherits LmaView<eShopLegacyMVC.Models.CatalogItem>: `@model eShopLegacyMVC.Models.CatalogItem` -> ``
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:14` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.Name)` -> `@H(Html.DisplayNameFor(model => model.Name))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:18` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.Name)` -> `@H(Html.DisplayFor(model => model.Name))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:22` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.Description)` -> `@H(Html.DisplayNameFor(model => model.Description))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:26` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.Description)` -> `@H(Html.DisplayFor(model => model.Description))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:30` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.CatalogBrand.Brand)` -> `@H(Html.DisplayNameFor(model => model.CatalogBrand.Brand))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:34` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.CatalogBrand.Brand)` -> `@H(Html.DisplayFor(model => model.CatalogBrand.Brand))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:38` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.CatalogType.Type)` -> `@H(Html.DisplayNameFor(model => model.CatalogType.Type))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:42` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.CatalogType.Type)` -> `@H(Html.DisplayFor(model => model.CatalogType.Type))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:46` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.Price)` -> `@H(Html.DisplayNameFor(model => model.Price))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:50` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.Price)` -> `@H(Html.DisplayFor(model => model.Price))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:54` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.PictureFileName)` -> `@H(Html.DisplayNameFor(model => model.PictureFileName))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:58` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.PictureFileName)` -> `@H(Html.DisplayFor(model => model.PictureFileName))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:62` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.AvailableStock)` -> `@H(Html.DisplayNameFor(model => model.AvailableStock))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:66` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.AvailableStock)` -> `@H(Html.DisplayFor(model => model.AvailableStock))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:70` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.RestockThreshold)` -> `@H(Html.DisplayNameFor(model => model.RestockThreshold))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:74` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.RestockThreshold)` -> `@H(Html.DisplayFor(model => model.RestockThreshold))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:78` (f2-blazor): Html.DisplayNameFor -> @H(Html.DisplayNameFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayNameFor(model => model.MaxStockThreshold)` -> `@H(Html.DisplayNameFor(model => model.MaxStockThreshold))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:82` (f2-blazor): Html.DisplayFor -> @H(Html.DisplayFor) (ASP.NET Core IHtmlHelper): `@Html.DisplayFor(model => model.MaxStockThreshold)` -> `@H(Html.DisplayFor(model => model.MaxStockThreshold))`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:88` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("Edit", "Edit", new { id = Model.Id }, new { @class = "esh-link` -> `<a href="@(Url.Action("Edit", new { id = Model.Id }))" class="esh-link-item">Edit</a>`
- `src/eShopLegacyMVC/Views/Catalog/Details.cshtml:89` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("Back to List", "Index", null, new { @class = "esh-link-item" }` -> `<a href="@(Url.Action("Index"))" class="esh-link-item">Back to List</a>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:1` (f2-blazor): @model eShopLegacyMVC.Models.CatalogItem -> @inherits LmaView<eShopLegacyMVC.Models.CatalogItem>: `@model eShopLegacyMVC.Models.CatalogItem` -> ``
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:10` (f2-blazor): Html.BeginForm -> <EditForm> (SSR form post, antiforgery included): `@using (Html.BeginForm())
{` -> `<EditForm Model="FormModel" FormName="catalog-edit" method="post">`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:12` (f2-blazor): Html.AntiForgeryToken -> EditForm's token: `@Html.AntiForgeryToken()` -> ``
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:17` (f2-blazor): Html.ValidationSummary -> @H(Html.ValidationSummary) (ASP.NET Core IHtmlHelper): `@Html.ValidationSummary(true, "", new { @class = "text-danger" })` -> `@H(Html.ValidationSummary(true, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:18` (f2-blazor): Html.HiddenFor -> @H(Html.HiddenFor) (ASP.NET Core IHtmlHelper): `@Html.HiddenFor(model => model.Id)` -> `@H(Html.HiddenFor(model => model.Id))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:21` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.Name, htmlAttributes: new { @class = "control-labe` -> `@H(Html.LabelFor(model => model.Name, htmlAttributes: new { @class = "control-label col-md-4" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:23` (f2-blazor): Html.EditorFor -> @H(Html.EditorFor) (ASP.NET Core IHtmlHelper): `@Html.EditorFor(model => model.Name, new { htmlAttributes = new { @class = "form` -> `@H(Html.EditorFor(model => model.Name, new { htmlAttributes = new { @class = "form-control" } }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:24` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.Name, "", new { @class = "text-danger"` -> `@H(Html.ValidationMessageFor(model => model.Name, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:29` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.Description, htmlAttributes: new { @class = "contr` -> `@H(Html.LabelFor(model => model.Description, htmlAttributes: new { @class = "control-label col-md-4" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:31` (f2-blazor): Html.EditorFor -> @H(Html.EditorFor) (ASP.NET Core IHtmlHelper): `@Html.EditorFor(model => model.Description, new { htmlAttributes = new { @class ` -> `@H(Html.EditorFor(model => model.Description, new { htmlAttributes = new { @class = "form-control" } }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:32` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.Description, "", new { @class = "text-` -> `@H(Html.ValidationMessageFor(model => model.Description, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:37` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.CatalogBrandId, "CatalogBrandId", htmlAttributes: ` -> `@H(Html.LabelFor(model => model.CatalogBrandId, "CatalogBrandId", htmlAttributes: new { @class = "control-label col-md-4`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:39` (f2-blazor): Html.DropDownList -> @H(Html.DropDownList) (ASP.NET Core IHtmlHelper): `@Html.DropDownList("CatalogBrandId", null, htmlAttributes: new { @class = "form-` -> `@H(Html.DropDownList("CatalogBrandId", null, htmlAttributes: new { @class = "form-control" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:40` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.CatalogBrandId, "", new { @class = "te` -> `@H(Html.ValidationMessageFor(model => model.CatalogBrandId, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:45` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.CatalogTypeId, "CatalogTypeId", htmlAttributes: ne` -> `@H(Html.LabelFor(model => model.CatalogTypeId, "CatalogTypeId", htmlAttributes: new { @class = "control-label col-md-4" `
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:47` (f2-blazor): Html.DropDownList -> @H(Html.DropDownList) (ASP.NET Core IHtmlHelper): `@Html.DropDownList("CatalogTypeId", null, htmlAttributes: new { @class = "form-c` -> `@H(Html.DropDownList("CatalogTypeId", null, htmlAttributes: new { @class = "form-control" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:48` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.CatalogTypeId, "", new { @class = "tex` -> `@H(Html.ValidationMessageFor(model => model.CatalogTypeId, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:53` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.Price, htmlAttributes: new { @class = "control-lab` -> `@H(Html.LabelFor(model => model.Price, htmlAttributes: new { @class = "control-label col-md-4" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:55` (f2-blazor): Html.EditorFor -> @H(Html.EditorFor) (ASP.NET Core IHtmlHelper): `@Html.EditorFor(model => model.Price, new { htmlAttributes = new { @class = "for` -> `@H(Html.EditorFor(model => model.Price, new { htmlAttributes = new { @class = "form-control" } }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:56` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.Price, "", new { @class = "text-danger` -> `@H(Html.ValidationMessageFor(model => model.Price, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:61` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.PictureFileName, htmlAttributes: new { @class = "c` -> `@H(Html.LabelFor(model => model.PictureFileName, htmlAttributes: new { @class = "control-label col-md-4" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:63` (f2-blazor): Html.EditorFor -> @H(Html.EditorFor) (ASP.NET Core IHtmlHelper): `@Html.EditorFor(model => model.PictureFileName, new { htmlAttributes = new { @cl` -> `@H(Html.EditorFor(model => model.PictureFileName, new { htmlAttributes = new { @class = "form-control", @readonly = "rea`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:64` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.PictureFileName, "", new { @class = "t` -> `@H(Html.ValidationMessageFor(model => model.PictureFileName, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:69` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.AvailableStock, htmlAttributes: new { @class = "co` -> `@H(Html.LabelFor(model => model.AvailableStock, htmlAttributes: new { @class = "control-label col-md-4" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:71` (f2-blazor): Html.EditorFor -> @H(Html.EditorFor) (ASP.NET Core IHtmlHelper): `@Html.EditorFor(model => model.AvailableStock, new { htmlAttributes = new { @cla` -> `@H(Html.EditorFor(model => model.AvailableStock, new { htmlAttributes = new { @class = "form-control" } }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:72` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.AvailableStock, "", new { @class = "te` -> `@H(Html.ValidationMessageFor(model => model.AvailableStock, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:77` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.RestockThreshold, htmlAttributes: new { @class = "` -> `@H(Html.LabelFor(model => model.RestockThreshold, htmlAttributes: new { @class = "control-label col-md-4" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:79` (f2-blazor): Html.EditorFor -> @H(Html.EditorFor) (ASP.NET Core IHtmlHelper): `@Html.EditorFor(model => model.RestockThreshold, new { htmlAttributes = new { @c` -> `@H(Html.EditorFor(model => model.RestockThreshold, new { htmlAttributes = new { @class = "form-control" } }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:80` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.RestockThreshold, "", new { @class = "` -> `@H(Html.ValidationMessageFor(model => model.RestockThreshold, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:85` (f2-blazor): Html.LabelFor -> @H(Html.LabelFor) (ASP.NET Core IHtmlHelper): `@Html.LabelFor(model => model.MaxStockThreshold, htmlAttributes: new { @class = ` -> `@H(Html.LabelFor(model => model.MaxStockThreshold, htmlAttributes: new { @class = "control-label col-md-4" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:87` (f2-blazor): Html.EditorFor -> @H(Html.EditorFor) (ASP.NET Core IHtmlHelper): `@Html.EditorFor(model => model.MaxStockThreshold, new { htmlAttributes = new { @` -> `@H(Html.EditorFor(model => model.MaxStockThreshold, new { htmlAttributes = new { @class = "form-control" } }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:88` (f2-blazor): Html.ValidationMessageFor -> @H(Html.ValidationMessageFor) (ASP.NET Core IHtmlHelper): `@Html.ValidationMessageFor(model => model.MaxStockThreshold, "", new { @class = ` -> `@H(Html.ValidationMessageFor(model => model.MaxStockThreshold, "", new { @class = "text-danger" }))`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:94` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("[ Cancel ]", "Index", null, new { @class = "btn esh-button esh` -> `<a href="@(Url.Action("Index"))" class="btn esh-button esh-button-secondary">[ Cancel ]</a>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:101` (f2-blazor): form end: `}` -> `</EditForm>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:103` (f2-blazor): @section -> <SectionContent>: `@section Scripts {` -> `<SectionContent SectionName="scripts">`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:104` (f2-blazor): Scripts.Render -> static tags: `@Scripts.Render("~/bundles/jqueryval")` -> `<script src="/Scripts/jquery.validate.js"></script>
    <script src="/Scripts/jquery.validate.unobtrusive.js"></script>`
- `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:105` (f2-blazor): @section end: `}` -> `</SectionContent>`
- `src/eShopLegacyMVC/Views/Catalog/Index.cshtml:1` (f2-blazor): @model eShopLegacyMVC.ViewModel.PaginatedItemsViewModel<eShopLegacyMVC.Models.CatalogItem> -> @inherits LmaView<eShopLegacyMVC.ViewModel.PaginatedItemsViewModel<eShopLegacyMVC.Models.CatalogItem>>: `@model eShopLegacyMVC.ViewModel.PaginatedItemsViewModel<eShopLegacyMVC.Models.Ca` -> ``
- `src/eShopLegacyMVC/Views/Catalog/Index.cshtml:9` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("Create New", "Create", null, new { @class = "btn esh-button es` -> `<a href="@(Url.Action("Create"))" class="btn esh-button esh-button-primary">Create New</a>`
- `src/eShopLegacyMVC/Views/Catalog/Index.cshtml:12` (f2-blazor): Html.Partial -> component: `@Html.Partial("CatalogTable", Model.Data)` -> `<CatalogCatalogTableView ModelArg="@(Model.Data)" />`
- `src/eShopLegacyMVC/Views/Catalog/Index.cshtml:21` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("Previous", "Index", new { pageSize = Model.ItemsPerPage, pageI` -> `<a href="@(Url.Action("Index", new { pageSize = Model.ItemsPerPage, pageIndex = Model.ActualPage - 1 }))" class="esh-pag`
- `src/eShopLegacyMVC/Views/Catalog/Index.cshtml:25` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("Previous", "Index", new { pageSize = Model.ItemsPerPage, pageI` -> `<a href="@(Url.Action("Index", new { pageSize = Model.ItemsPerPage, pageIndex = Model.ActualPage - 1 }))" class="esh-pag`
- `src/eShopLegacyMVC/Views/Catalog/Index.cshtml:34` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("Next", "Index", new { pageSize = Model.ItemsPerPage, pageIndex` -> `<a href="@(Url.Action("Index", new { pageSize = Model.ItemsPerPage, pageIndex = Model.ActualPage + 1 }))" class="esh-pag`
- `src/eShopLegacyMVC/Views/Catalog/Index.cshtml:38` (f2-blazor): Html.ActionLink -> <a href=Url.Action>: `@Html.ActionLink("Next", "Index", new { pageSize = Model.ItemsPerPage, pageIndex` -> `<a href="@(Url.Action("Index", new { pageSize = Model.ItemsPerPage, pageIndex = Model.ActualPage + 1 }))" class="esh-pag`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:7` (f2-blazor): Styles.Render -> static tags: `@Styles.Render("~/Content/css")` -> `<link href="/Content/bootstrap.css" rel="stylesheet" />
    <link href="/Content/custom.css" rel="stylesheet" />
    <li`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:8` (f2-blazor): Scripts.Render -> static tags: `@Scripts.Render("~/bundles/modernizr")` -> `<script src="/Scripts/modernizr-2.6.2.js"></script>
    <script src="/Scripts/modernizr-2.8.3.js"></script>`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:14` (f2-blazor): ~/ -> / (no path base): `~/` -> `/`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:24` (f2-blazor): @RenderBody() -> @Body: `@RenderBody()` -> `@Body`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:30` (f2-blazor): ~/ -> / (no path base): `~/` -> `/`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:33` (f2-blazor): ~/ -> / (no path base): `~/` -> `/`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:35` (f2-blazor): httpcontext-current: HttpContext.Current.: `HttpContext.Current.` -> `HttpContext.`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:35` (f2-blazor): httpcontext-current: HttpContext.Current.: `HttpContext.Current.` -> `HttpContext.`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:36` (f2-blazor): HtmlString local -> @H(...): `@sessionInfo` -> `@H(sessionInfo)`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:43` (f2-blazor): Scripts.Render -> static tags: `@Scripts.Render("~/bundles/jquery")` -> `<script src="/Scripts/jquery-3.3.1.js"></script>`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:44` (f2-blazor): Scripts.Render -> static tags: `@Scripts.Render("~/bundles/bootstrap")` -> `<script src="/Scripts/bootstrap.js"></script>
    <script src="/Scripts/respond.js"></script>`
- `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:45` (f2-blazor): @RenderSection -> <SectionOutlet>: `@RenderSection("scripts", required: false)` -> `<SectionOutlet SectionName="scripts" />`
- `src/eShopLegacyMVC/Components/App.razor` (f2-blazor): created
- `src/eShopLegacyMVC/Components/Layout/MainLayout.razor` (f2-blazor): created
- `src/eShopLegacyMVC/Components/Lma/LmaMvc.cs` (f2-blazor): created
- `src/eShopLegacyMVC/Components/Pages/Catalog/CatalogCreatePage.razor` (f2-blazor): created
- `src/eShopLegacyMVC/Components/Pages/Catalog/CatalogDeletePage.razor` (f2-blazor): created
- `src/eShopLegacyMVC/Components/Pages/Catalog/CatalogDetailsPage.razor` (f2-blazor): created
- `src/eShopLegacyMVC/Components/Pages/Catalog/CatalogEditPage.razor` (f2-blazor): created
- `src/eShopLegacyMVC/Components/Pages/Catalog/CatalogIndexPage.razor` (f2-blazor): created
- `src/eShopLegacyMVC/Components/Routes.razor` (f2-blazor): created
- `src/eShopLegacyMVC/Components/_Imports.razor` (f2-blazor): created
- note: base: Mode A migration branch c3adaf9f7cd4 (workspaces/blz-eshop-legacy/migration/eshop-mvc/mirror)
- note: route facts: code (controllers + RouteConfig) cross-checked with 15 graph Endpoint node(s)
- note: src/eShopLegacyMVC/Views/Shared/Error.cshtml: no @model, the component uses LmaView<object>
- note: csproj: legacy views removed from Content, components added
- left for the agent: src/eShopLegacyMVC/Views/Catalog/Create.cshtml:1 client-script: the view includes scripts (client-side behaviour): kept as static tags on the SSR page; a person decides whether a part needs interactivity
- left for the agent: src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:1 client-script: the view includes scripts (client-side behaviour): kept as static tags on the SSR page; a person decides whether a part needs interactivity
- left for the agent: src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:35 session-in-view: Session indexer: ASP.NET Core session stores strings/bytes (HttpContext.Session.GetString)
- left for the agent: src/eShopLegacyMVC/Global.asax.cs:0 host-not-wired: Program.cs shape not recognised: add AddRazorComponents / UseAntiforgery / MapRazorComponents<App>

## Agent

- attempt 1: errors before 10002, after 0; 27 turns, 26 tool calls, $0.402, 110.4 s. The project now builds on .NET 10 and every page renders: the render check found no failures and no HTML differences from the Razor-views build across all 13 page requests. I didn't change any controllers, views or pages, or the generated `LmaMvc.cs`.

**What I changed**

1. **`Components/Layout/Mai

## Build

- final build: ok, 0 error(s), 9 warning(s)

## Files changed (28)

- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/App.razor`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/Layout/MainLayout.razor`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/Lma/LmaMvc.cs`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/Pages/Catalog/CatalogCreatePage.razor`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/Pages/Catalog/CatalogDeletePage.razor`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/Pages/Catalog/CatalogDetailsPage.razor`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/Pages/Catalog/CatalogEditPage.razor`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/Pages/Catalog/CatalogIndexPage.razor`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/Routes.razor`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/Views/Catalog/CatalogCatalogTableView.razor`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/Views/Catalog/CatalogCreateView.razor`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/Views/Catalog/CatalogDeleteView.razor`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/Views/Catalog/CatalogDetailsView.razor`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/Views/Catalog/CatalogEditView.razor`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/Views/Catalog/CatalogIndexView.razor`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/Views/Shared/SharedErrorView.razor`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/_Imports.razor`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Global.asax.cs`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Views/Catalog/Create.cshtml`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Views/Catalog/Delete.cshtml`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Views/Catalog/Details.cshtml`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Views/Catalog/Edit.cshtml`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Views/Catalog/Index.cshtml`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Views/Shared/_Layout.cshtml`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Views/_ViewImports.cshtml`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/Views/_ViewStart.cshtml`
- `eShopLegacyMVCSolution/src/eShopLegacyMVC/eShopLegacyMVC.csproj`

## Render check (new side only; this is not UI parity)

- app started: yes; 13 page(s) requested, 26 asset(s); 9.2 s; result: passed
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

## Structure comparison (new side vs the Razor-views build; not UI parity)

- reference: Razor-views build (workspaces/blz-eshop-legacy/ui/eshop-mvc/run/ui-eshoplegacymvc/app); 13/13 page(s) structurally identical; result: passed
- normalised before comparing: attribute order, whitespace between tags, self-closing syntax, HTML comments; class names compared as a set; anti-forgery token value and its position in the form (the form must carry one); Blazor's `_handler` hidden field (SSR form name); form `action` missing on one side and equal to the page URL on the other; dates and times in text

| URL | HTTP new / Razor views | lines | Result |
|---|---|---:|---|
| `/` | 200 / 200 | 374 / 374 | identical |
| `/Catalog` | 200 / 200 | 374 / 374 | identical |
| `/Catalog/Create` | 200 / 200 | 119 / 119 | identical |
| `/Catalog/Edit/1` | 200 / 200 | 124 / 124 | identical |
| `/Catalog/Details/1` | 200 / 200 | 84 / 84 | identical |
| `/Catalog/Delete/1` | 200 / 200 | 87 / 87 | identical |
| `/Catalog/Edit/2` | 200 / 200 | 124 / 124 | identical |
| `/Catalog/Details/2` | 200 / 200 | 84 / 84 | identical |
| `/Catalog/Delete/2` | 200 / 200 | 87 / 87 | identical |
| `/?pageSize=10&pageIndex=-1` | 200 / 200 | 374 / 374 | identical |
| `/?pageSize=10&pageIndex=1` | 200 / 200 | 134 / 134 | identical |
| `/?pageSize=10&pageIndex=-2` | 200 / 200 | 374 / 374 | identical |
| `/?pageSize=10&pageIndex=0` | 200 / 200 | 374 / 374 | identical |

## Rule pack f2_blazor

- 7 view(s) -> 7 component(s); 5 page(s); 166 rewrite(s); 109 helper call(s) rendered through IHtmlHelper; 0 not converted; 4 flag(s), 2 for a person

| Page | Routes | Route source | POST | Notes |
|---|---|---|---|---|
| CatalogIndexPage | `/`, `/Catalog`, `/Catalog/Index` | conventional route {controller=Catalog}/{action=Index}/{id?} + src/eShopLegacyMVC/Controllers/CatalogController.cs:23; graph Endpoint 'ANY /Catalog/Index' | - |  |
| CatalogDetailsPage | `/Catalog/Details`, `/Catalog/Details/{id:int?}` | conventional route {controller=Catalog}/{action=Index}/{id?} + src/eShopLegacyMVC/Controllers/CatalogController.cs:32; graph Endpoint 'ANY /Catalog/Details' | - |  |
| CatalogCreatePage | `/Catalog/Create` | conventional route {controller=Catalog}/{action=Index}/{id?} + src/eShopLegacyMVC/Controllers/CatalogController.cs:50; graph Endpoint 'POST /Catalog/Create' | Catalog.Create | POST Create: form 'catalog-create' binds the posted fields under their legacy names (form fields only; MVC also read route and query values; conversion errors a |
| CatalogEditPage | `/Catalog/Edit`, `/Catalog/Edit/{id:int?}` | conventional route {controller=Catalog}/{action=Index}/{id?} + src/eShopLegacyMVC/Controllers/CatalogController.cs:78; graph Endpoint 'ANY /Catalog/Edit' | Catalog.Edit | POST Edit: form 'catalog-edit' binds the posted fields under their legacy names (form fields only; MVC also read route and query values; conversion errors are n |
| CatalogDeletePage | `/Catalog/Delete`, `/Catalog/Delete/{id:int?}` | conventional route {controller=Catalog}/{action=Index}/{id?} + src/eShopLegacyMVC/Controllers/CatalogController.cs:115; graph Endpoint 'ANY /Catalog/Delete' | Catalog.DeleteConfirmed | POST DeleteConfirmed: form 'catalog-delete' binds the posted fields under their legacy names (form fields only; MVC also read route and query values; conversion |

- flag (person + agent) `src/eShopLegacyMVC/Views/Catalog/Create.cshtml:1` client-script: the view includes scripts (client-side behaviour): kept as static tags on the SSR page; a person decides whether a part needs interactivity
- flag (person + agent) `src/eShopLegacyMVC/Views/Catalog/Edit.cshtml:1` client-script: the view includes scripts (client-side behaviour): kept as static tags on the SSR page; a person decides whether a part needs interactivity
- flag (agent) `src/eShopLegacyMVC/Views/Shared/_Layout.cshtml:35` session-in-view: Session indexer: ASP.NET Core session stores strings/bytes (HttpContext.Session.GetString)
- flag (agent) `src/eShopLegacyMVC/Global.asax.cs:0` host-not-wired: Program.cs shape not recognised: add AddRazorComponents / UseAntiforgery / MapRazorComponents<App>

## What the fix worker changed (after the deterministic commit)

- 2 file(s), 46 diff line(s); full diff: `blazor-eshoplegacymvc-worker.diff`
  - `eShopLegacyMVCSolution/src/eShopLegacyMVC/Components/Layout/MainLayout.razor`
  - `eShopLegacyMVCSolution/src/eShopLegacyMVC/Global.asax.cs`
