# Triage: eshop-legacy / eshop-mvc / eShopLegacyMVC.sln

Commit `63bc9ec4414d`, generated 2026-12-05T20:37:03+00:00, rule pack B1 v2. Command: `lma triage real-targets/eshop-legacy --repo eshop-mvc --solution eShopLegacyMVC.sln`.

Thresholds: rewrite if rewrite >= 50.0% of lines; reuse if refactor + rewrite < 5.0%; otherwise refactor. Low confidence if bind coverage < 90% or packages are missing.

> project targets net461, v4.6.1, v4.7.2; all are compiled against the .NET Framework 4.8 reference assemblies (a superset for 4.x)
> semantic analysis read from the cache for this commit

## Summary

| Bucket | Projects | Share of projects |
|---|---:|---:|
| refactor | 3 | 100.0% |

| Lines | Count | Share |
|---|---:|---:|
| rewrite | 0 | 0.0% |
| refactor | 2326 | 55.8% |
| reuse | 1843 | 44.2% |

Projects needing human review: 0 of 3. Low-confidence projects: 0.

## Projects

| Project | Type | TFM | Lines | Rewrite | Refactor | Reuse | Bucket | Human review | Bind coverage | Confidence |
|---|---|---|---:|---:|---:|---:|---|---|---:|---|
| eShopLegacy.Utilities | library | v4.6.1 | 18 | 0.0% | 77.8% | 22.2% | **refactor** | no | 100.0% | high |
| eShopPorted | library | net461 | 2162 | 0.0% | 29.6% | 70.4% | **refactor** | no | 95.0% | high |
| eShopLegacyMVC | mvc | v4.7.2 | 1989 | 0.0% | 84.0% | 16.0% | **refactor** | no | 99.9% | high |

## Why each project landed where it did

### eShopLegacy.Utilities (refactor)

- `binaryformatter` (refactor): 14 lines in 2 units, e.g. eShopLegacy.Utilities/Serializing.cs:L8, eShopLegacy.Utilities/Serializing.cs:L17. Replacement: System.Text.Json or a safe serializer (BinaryFormatter is removed).

### eShopPorted (refactor)

- `razor` (refactor): 592 lines in 9 units, e.g. eShopPorted/Views/Catalog/CatalogTable.cshtml:L1, eShopPorted/Views/Catalog/Create.cshtml:L1, eShopPorted/Views/Catalog/Delete.cshtml:L1.
- `config` (refactor): 49 lines in 2 units, e.g. eShopPorted/Views/Web.config:L1, eShopPorted/app.config:L1. Replacement: appsettings.json + IConfiguration.

### eShopLegacyMVC (refactor)

- `razor` (refactor): 591 lines in 9 units, e.g. src/eShopLegacyMVC/Views/Catalog/CatalogTable.cshtml:L1, src/eShopLegacyMVC/Views/Catalog/Create.cshtml:L1, src/eShopLegacyMVC/Views/Catalog/Delete.cshtml:L1.
- `ef6` (refactor): 487 lines in 30 units, e.g. src/eShopLegacyMVC/Global.asax.cs:L83, src/eShopLegacyMVC/Models/CatalogDBContext.cs:L8, src/eShopLegacyMVC/Models/CatalogDBContext.cs:L10. Replacement: EF Core 10.
- `aspnet-mvc` (refactor): 293 lines in 23 units, e.g. src/eShopLegacyMVC/App_Start/FilterConfig.cs:L8, src/eShopLegacyMVC/App_Start/RouteConfig.cs:L8, src/eShopLegacyMVC/Controllers/Api/CatalogController.cs:L5. Replacement: ASP.NET Core MVC.
- `system-web` (refactor): 200 lines in 14 units, e.g. src/eShopLegacyMVC/App_Start/RouteConfig.cs:L8, src/eShopLegacyMVC/Controllers/CatalogController.cs:L160, src/eShopLegacyMVC/Controllers/PicController.cs:L23. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 198 lines in 5 units, e.g. src/eShopLegacyMVC/Global.asax.cs:L60, src/eShopLegacyMVC/Global.asax.cs:L83, src/eShopLegacyMVC/Models/Infrastructure/CatalogDBInitializer.cs:L26. Replacement: appsettings.json + IConfiguration.
- `aspnet-webapi` (refactor): 111 lines in 11 units, e.g. src/eShopLegacyMVC/App_Start/WebApiConfig.cs:L7, src/eShopLegacyMVC/Controllers/WebApi/BrandsController.cs:L12, src/eShopLegacyMVC/Controllers/WebApi/BrandsController.cs:L16. Replacement: ASP.NET Core controllers.
- `bundling` (refactor): 33 lines in 2 units, e.g. src/eShopLegacyMVC/App_Start/BundleConfig.cs:L8, src/eShopLegacyMVC/Global.asax.cs:L27. Replacement: build-time bundling (e.g. WebOptimizer).
- `package-no-netcore:Autofac.Mvc5` (refactor): 22 lines in 1 units, e.g. src/eShopLegacyMVC/Global.asax.cs:L60.

## Coupling hotspots

Unit: class. Metrics: fan_in, fan_out, scc_size. Score = mean percentile rank (0-1). Top 10% marked for human review. Churn: shallow clone: no history (set history: full and re-fetch).

| # | Class | Project | Fan-in | Fan-out | Cycle size | Churn commits | Churn lines | Score | Review |
|---:|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | `eShopLegacyMVC.MvcApplication` (src/eShopLegacyMVC/Global.asax.cs:L21) | eShopLegacyMVC | 0 | 3 | 1 | n/a | n/a | 0.468 | yes |
| 2 | `eShopLegacyMVC.Controllers.WebApi.FilesController` (src/eShopLegacyMVC/Controllers/WebApi/FilesController.cs:L11) | eShopLegacyMVC | 0 | 2 | 1 | n/a | n/a | 0.454 | yes |
| 3 | `eShopLegacyMVC.Models.Infrastructure.CatalogDBInitializer` (src/eShopLegacyMVC/Models/Infrastructure/CatalogDBInitializer.cs:L15) | eShopLegacyMVC | 0 | 2 | 1 | n/a | n/a | 0.454 | yes |
| 4 | `eShopPorted.Controllers.FilesController` (eShopPorted/Controllers/Api/FilesController.cs:L9) | eShopPorted | 0 | 2 | 1 | n/a | n/a | 0.454 | yes |
| 5 | `eShopLegacyMVC.Services.ICatalogService` (src/eShopLegacyMVC/Services/ICatalogService.cs:L8) | eShopLegacyMVC | 4 | 0 | 1 | n/a | n/a | 0.443 | yes |
| 6 | `eShopPorted.Services.ICatalogService` (eShopPorted/Services/ICatalogService.cs:L8) | eShopPorted | 4 | 0 | 1 | n/a | n/a | 0.443 |  |
| 7 | `eShopPorted.Models.Infrastructure.PreconfiguredData` (eShopPorted/Models/Infrastructure/PreconfiguredData.cs:L8) | eShopPorted | 3 | 0 | 1 | n/a | n/a | 0.433 |  |
| 8 | `eShopLegacy.Utilities.Serializing` (eShopLegacy.Utilities/Serializing.cs:L6) | eShopLegacy.Utilities | 2 | 0 | 1 | n/a | n/a | 0.418 |  |
| 9 | `eShopLegacyMVC.Models.CatalogItemHiLoGenerator` (src/eShopLegacyMVC/Models/CatalogItemHiLoGenerator.cs:L9) | eShopLegacyMVC | 2 | 0 | 1 | n/a | n/a | 0.418 |  |
| 10 | `eShopLegacyMVC.Models.Infrastructure.PreconfiguredData` (src/eShopLegacyMVC/Models/Infrastructure/PreconfiguredData.cs:L8) | eShopLegacyMVC | 2 | 0 | 1 | n/a | n/a | 0.418 |  |
| 11 | `eShopLegacyMVC.Controllers.CatalogController` (src/eShopLegacyMVC/Controllers/CatalogController.cs:L10) | eShopLegacyMVC | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 12 | `eShopLegacyMVC.Controllers.PicController` (src/eShopLegacyMVC/Controllers/PicController.cs:L9) | eShopLegacyMVC | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 13 | `eShopLegacyMVC.Controllers.WebApi.BrandsController` (src/eShopLegacyMVC/Controllers/WebApi/BrandsController.cs:L12) | eShopLegacyMVC | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 14 | `eShopLegacyMVC.Services.CatalogService` (src/eShopLegacyMVC/Services/CatalogService.cs:L10) | eShopLegacyMVC | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 15 | `eShopLegacyMVC.Services.CatalogServiceMock` (src/eShopLegacyMVC/Services/CatalogServiceMock.cs:L10) | eShopLegacyMVC | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 16 | `eShopPorted.Controllers.BrandsController` (eShopPorted/Controllers/Api/BrandsController.cs:L7) | eShopPorted | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 17 | `eShopPorted.Controllers.CatalogController` (eShopPorted/Controllers/CatalogController.cs:L11) | eShopPorted | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 18 | `eShopPorted.Controllers.PicController` (eShopPorted/Controllers/PicController.cs:L9) | eShopPorted | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 19 | `eShopPorted.Models.Config.CatalogBrandConfig` (eShopPorted/Models/Config/CatalogBrandConfig.cs:L7) | eShopPorted | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 20 | `eShopPorted.Models.Config.CatalogItemConfig` (eShopPorted/Models/Config/CatalogItemConfig.cs:L7) | eShopPorted | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 21 | `eShopPorted.Services.CatalogServiceMock` (eShopPorted/Services/CatalogServiceMock.cs:L10) | eShopPorted | 0 | 1 | 1 | n/a | n/a | 0.404 |  |
| 22 | `eShopLegacyMVC.BundleConfig` (src/eShopLegacyMVC/App_Start/BundleConfig.cs:L5) | eShopLegacyMVC | 1 | 0 | 1 | n/a | n/a | 0.397 |  |
| 23 | `eShopLegacyMVC.FilterConfig` (src/eShopLegacyMVC/App_Start/FilterConfig.cs:L6) | eShopLegacyMVC | 1 | 0 | 1 | n/a | n/a | 0.397 |  |
| 24 | `eShopLegacyMVC.RouteConfig` (src/eShopLegacyMVC/App_Start/RouteConfig.cs:L6) | eShopLegacyMVC | 1 | 0 | 1 | n/a | n/a | 0.397 |  |
| 25 | `eShopLegacyMVC.ActivityIdHelper` (src/eShopLegacyMVC/Global.asax.cs:L95) | eShopLegacyMVC | 0 | 0 | 1 | n/a | n/a | 0.248 |  |

Dependency cycles between classes: 0.

