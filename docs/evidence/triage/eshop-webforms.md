# Triage: eshop-legacy / eshop-webforms / eShopLegacyWebForms.sln

Commit `63bc9ec4414d`, generated 2026-12-05T20:37:06+00:00, rule pack B1 v2. Command: `lma triage real-targets/eshop-legacy --repo eshop-webforms --solution eShopLegacyWebForms.sln`.

Thresholds: rewrite if rewrite >= 50.0% of lines; reuse if refactor + rewrite < 5.0%; otherwise refactor. Low confidence if bind coverage < 90% or packages are missing.

> project targets v4.7.2; all are compiled against the .NET Framework 4.8 reference assemblies (a superset for 4.x)
> semantic analysis read from the cache for this commit

## Summary

| Bucket | Projects | Share of projects |
|---|---:|---:|
| rewrite | 1 | 100.0% |

| Lines | Count | Share |
|---|---:|---:|
| rewrite | 1193 | 54.5% |
| refactor | 675 | 30.9% |
| reuse | 319 | 14.6% |

Projects needing human review: 1 of 1. Low-confidence projects: 0.

## Projects

| Project | Type | TFM | Lines | Rewrite | Refactor | Reuse | Bucket | Human review | Bind coverage | Confidence |
|---|---|---|---:|---:|---:|---:|---|---|---:|---|
| eShopLegacyWebForms | webforms | v4.7.2 | 2187 | 54.5% | 30.9% | 14.6% | **rewrite** | webforms | 100.0% | high |

## Why each project landed where it did

### eShopLegacyWebForms (rewrite)

- `webforms` (rewrite): 1193 lines in 45 units, e.g. src/eShopLegacyWebForms/About.aspx:L1, src/eShopLegacyWebForms/About.aspx.cs:L7, src/eShopLegacyWebForms/About.aspx.cs:L11. Replacement: Razor Pages / Blazor (F2) or React (F1).
- `ef6` (refactor): 486 lines in 30 units, e.g. src/eShopLegacyWebForms/Global.asax.cs:L59, src/eShopLegacyWebForms/Models/CatalogDBContext.cs:L8, src/eShopLegacyWebForms/Models/CatalogDBContext.cs:L10. Replacement: EF Core 10.
- `system-web` (refactor): 313 lines in 22 units, e.g. src/eShopLegacyWebForms/App_Start/RouteConfig.cs:L7, src/eShopLegacyWebForms/Catalog/Create.aspx.cs:L30, src/eShopLegacyWebForms/Catalog/Delete.aspx.cs:L17. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 121 lines in 4 units, e.g. src/eShopLegacyWebForms/Global.asax.cs:L50, src/eShopLegacyWebForms/Global.asax.cs:L59, src/eShopLegacyWebForms/Models/Infrastructure/CatalogDBInitializer.cs:L26. Replacement: appsettings.json + IConfiguration.
- `package-no-netcore:Autofac.Web` (refactor): 62 lines in 6 units, e.g. src/eShopLegacyWebForms/Global.asax.cs:L17, src/eShopLegacyWebForms/Global.asax.cs:L29, src/eShopLegacyWebForms/Global.asax.cs:L41.
- `bundling` (refactor): 46 lines in 2 units, e.g. src/eShopLegacyWebForms/App_Start/BundleConfig.cs:L9, src/eShopLegacyWebForms/Global.asax.cs:L29. Replacement: build-time bundling (e.g. WebOptimizer).
- `package-no-netcore:Microsoft.AspNet.FriendlyUrls.Core` (refactor): 22 lines in 1 units, e.g. src/eShopLegacyWebForms/ViewSwitcher.ascx.cs:L20.

## Coupling hotspots

Unit: class. Metrics: fan_in, fan_out, scc_size. Score = mean percentile rank (0-1). Top 10% marked for human review. Churn: shallow clone: no history (set history: full and re-fetch).

| # | Class | Project | Fan-in | Fan-out | Cycle size | Churn commits | Churn lines | Score | Review |
|---:|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | `eShopLegacyWebForms.Global` (src/eShopLegacyWebForms/Global.asax.cs:L17) | eShopLegacyWebForms | 0 | 2 | 1 | n/a | n/a | 0.462 | yes |
| 2 | `eShopLegacyWebForms.Models.Infrastructure.CatalogDBInitializer` (src/eShopLegacyWebForms/Models/Infrastructure/CatalogDBInitializer.cs:L15) | eShopLegacyWebForms | 0 | 2 | 1 | n/a | n/a | 0.462 | yes |
| 3 | `eShopLegacyWebForms.Services.ICatalogService` (src/eShopLegacyWebForms/Services/ICatalogService.cs:L8) | eShopLegacyWebForms | 5 | 0 | 1 | n/a | n/a | 0.442 | yes |
| 4 | `eShopLegacyWebForms.Models.CatalogItemHiLoGenerator` (src/eShopLegacyWebForms/Models/CatalogItemHiLoGenerator.cs:L9) | eShopLegacyWebForms | 2 | 0 | 1 | n/a | n/a | 0.423 |  |
| 5 | `eShopLegacyWebForms.Models.Infrastructure.PreconfiguredData` (src/eShopLegacyWebForms/Models/Infrastructure/PreconfiguredData.cs:L8) | eShopLegacyWebForms | 2 | 0 | 1 | n/a | n/a | 0.423 |  |
| 6 | `eShopLegacyWebForms.Catalog.Create` (src/eShopLegacyWebForms/Catalog/Create.aspx.cs:L9) | eShopLegacyWebForms | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 7 | `eShopLegacyWebForms.Catalog.Delete` (src/eShopLegacyWebForms/Catalog/Delete.aspx.cs:L9) | eShopLegacyWebForms | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 8 | `eShopLegacyWebForms.Catalog.Details` (src/eShopLegacyWebForms/Catalog/Details.aspx.cs:L9) | eShopLegacyWebForms | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 9 | `eShopLegacyWebForms.Catalog.Edit` (src/eShopLegacyWebForms/Catalog/Edit.aspx.cs:L10) | eShopLegacyWebForms | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 10 | `eShopLegacyWebForms.Services.CatalogService` (src/eShopLegacyWebForms/Services/CatalogService.cs:L11) | eShopLegacyWebForms | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 11 | `eShopLegacyWebForms.Services.CatalogServiceMock` (src/eShopLegacyWebForms/Services/CatalogServiceMock.cs:L10) | eShopLegacyWebForms | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 12 | `eShopLegacyWebForms._Default` (src/eShopLegacyWebForms/Default.aspx.cs:L11) | eShopLegacyWebForms | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 13 | `eShopLegacyWebForms.BundleConfig` (src/eShopLegacyWebForms/App_Start/BundleConfig.cs:L6) | eShopLegacyWebForms | 1 | 0 | 1 | n/a | n/a | 0.397 |  |
| 14 | `eShopLegacyWebForms.RouteConfig` (src/eShopLegacyWebForms/App_Start/RouteConfig.cs:L5) | eShopLegacyWebForms | 1 | 0 | 1 | n/a | n/a | 0.397 |  |
| 15 | `eShopLegacyWebForms.About` (src/eShopLegacyWebForms/About.aspx.cs:L7) | eShopLegacyWebForms | 0 | 0 | 1 | n/a | n/a | 0.244 |  |
| 16 | `eShopLegacyWebForms.ActivityIdHelper` (src/eShopLegacyWebForms/Global.asax.cs:L80) | eShopLegacyWebForms | 0 | 0 | 1 | n/a | n/a | 0.244 |  |
| 17 | `eShopLegacyWebForms.Contact` (src/eShopLegacyWebForms/Contact.aspx.cs:L7) | eShopLegacyWebForms | 0 | 0 | 1 | n/a | n/a | 0.244 |  |
| 18 | `eShopLegacyWebForms.Models.CatalogBrand` (src/eShopLegacyWebForms/Models/CatalogBrand.cs:L8) | eShopLegacyWebForms | 0 | 0 | 1 | n/a | n/a | 0.244 |  |
| 19 | `eShopLegacyWebForms.Models.CatalogDBContext` (src/eShopLegacyWebForms/Models/CatalogDBContext.cs:L8) | eShopLegacyWebForms | 0 | 0 | 1 | n/a | n/a | 0.244 |  |
| 20 | `eShopLegacyWebForms.Models.CatalogItem` (src/eShopLegacyWebForms/Models/CatalogItem.cs:L6) | eShopLegacyWebForms | 0 | 0 | 1 | n/a | n/a | 0.244 |  |
| 21 | `eShopLegacyWebForms.Models.CatalogType` (src/eShopLegacyWebForms/Models/CatalogType.cs:L8) | eShopLegacyWebForms | 0 | 0 | 1 | n/a | n/a | 0.244 |  |
| 22 | `eShopLegacyWebForms.Modules.ApplicationModule` (src/eShopLegacyWebForms/Modules/ApplicationModule.cs:L8) | eShopLegacyWebForms | 0 | 0 | 1 | n/a | n/a | 0.244 |  |
| 23 | `eShopLegacyWebForms.SiteMaster` (src/eShopLegacyWebForms/Site.Master.cs:L10) | eShopLegacyWebForms | 0 | 0 | 1 | n/a | n/a | 0.244 |  |
| 24 | `eShopLegacyWebForms.Site_Mobile` (src/eShopLegacyWebForms/Site.Mobile.Master.cs:L10) | eShopLegacyWebForms | 0 | 0 | 1 | n/a | n/a | 0.244 |  |
| 25 | `eShopLegacyWebForms.ViewModel.PaginatedItemsViewModel` (src/eShopLegacyWebForms/ViewModel/PaginatedItemsViewModel.cs:L6) | eShopLegacyWebForms | 0 | 0 | 1 | n/a | n/a | 0.244 |  |

Dependency cycles between classes: 0.

