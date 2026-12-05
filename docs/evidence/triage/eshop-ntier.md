# Triage: eshop-legacy / eshop-ntier / eShopLegacyNTier.sln

Commit `63bc9ec4414d`, generated 2026-12-05T20:37:10+00:00, rule pack B1 v2. Command: `lma triage real-targets/eshop-legacy --repo eshop-ntier --solution eShopLegacyNTier.sln`.

Thresholds: rewrite if rewrite >= 50.0% of lines; reuse if refactor + rewrite < 5.0%; otherwise refactor. Low confidence if bind coverage < 90% or packages are missing.

> project targets v4.6.1, v4.7; all are compiled against the .NET Framework 4.8 reference assemblies (a superset for 4.x)
> semantic analysis read from the cache for this commit

## Summary

| Bucket | Projects | Share of projects |
|---|---:|---:|
| refactor | 2 | 100.0% |

| Lines | Count | Share |
|---|---:|---:|
| rewrite | 107 | 4.2% |
| refactor | 1478 | 57.5% |
| reuse | 986 | 38.4% |

Projects needing human review: 1 of 2. Low-confidence projects: 0.

## Projects

| Project | Type | TFM | Lines | Rewrite | Refactor | Reuse | Bucket | Human review | Bind coverage | Confidence |
|---|---|---|---:|---:|---:|---:|---|---|---:|---|
| WcfService1 | wcf-service | v4.6.1 | 583 | 18.4% | 33.1% | 48.5% | **refactor** | wcf-server | 100.0% | high |
| eShopWinForms | winforms | v4.7 | 1988 | 0.0% | 64.6% | 35.4% | **refactor** | no | 100.0% | high |

## Why each project landed where it did

### WcfService1 (refactor)

- `wcf-server` (rewrite): 107 lines in 15 units, e.g. src/eShopWCFService/CatalogService.svc:L1, src/eShopWCFService/CatalogService.svc.cs:L14, src/eShopWCFService/CatalogService.svc.cs:L18. Replacement: CoreWCF, gRPC or REST.
- `ef6` (refactor): 145 lines in 15 units, e.g. src/eShopWCFService/CatalogService.svc.cs:L65, src/eShopWCFService/CatalogService.svc.cs:L73, src/eShopWCFService/CatalogService.svc.cs:L79. Replacement: EF Core 10.
- `config` (refactor): 65 lines in 1 units, e.g. src/eShopWCFService/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `wcf` (refactor): 24 lines in 11 units, e.g. src/eShopWCFService/ICatalogService.cs:L12, src/eShopWCFService/ICatalogService.cs:L15, src/eShopWCFService/ICatalogService.cs:L17. Replacement: CoreWCF (server contracts) or System.ServiceModel.* client packages.

### eShopWinForms (refactor)

- `winforms` (refactor): 836 lines in 19 units, e.g. src/eShopWinForms/Program.cs:L16, src/eShopWinForms/Views/CatalogView.Designer.cs:L3, src/eShopWinForms/Views/CatalogView.Designer.cs:L14. Replacement: WinForms on .NET 10 (Windows only).
- `system-drawing` (refactor): 829 lines in 3 units, e.g. src/eShopWinForms/Properties/Resources.Designer.cs:L22, src/eShopWinForms/Views/CatalogView.Designer.cs:L29, src/eShopWinForms/Views/CatalogView.cs:L48. Replacement: System.Drawing.Common (Windows only) or ImageSharp/SkiaSharp.
- `wcf` (refactor): 170 lines in 48 units, e.g. src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L497, src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L501, src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L504. Replacement: CoreWCF (server contracts) or System.ServiceModel.* client packages.
- `config` (refactor): 31 lines in 1 units, e.g. src/eShopWinForms/App.config:L1. Replacement: appsettings.json + IConfiguration.

## Coupling hotspots

Unit: class. Metrics: fan_in, fan_out, scc_size. Score = mean percentile rank (0-1). Top 10% marked for human review. Churn: shallow clone: no history (set history: full and re-fetch).

| # | Class | Project | Fan-in | Fan-out | Cycle size | Churn commits | Churn lines | Score | Review |
|---:|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | `eShopWinForms.Controllers.CatalogController` (src/eShopWinForms/Controllers/CatalogController.cs:L8) | eShopWinForms | 1 | 2 | 1 | n/a | n/a | 0.643 | yes |
| 2 | `eShopWCFService.Models.Infrastructure.PreconfiguredData` (src/eShopWCFService/Models/Infrastructure/PreconfiguredData.cs:L8) | WcfService1 | 2 | 0 | 1 | n/a | n/a | 0.476 | yes |
| 3 | `eShopWinForms.Controllers.ICatalogView` (src/eShopWinForms/Controllers/ICatalogView.cs:L65) | eShopWinForms | 1 | 0 | 1 | n/a | n/a | 0.452 | yes |
| 4 | `eShopWinForms.eShopServiceReference.ICatalogService` (src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L497) | eShopWinForms | 1 | 0 | 1 | n/a | n/a | 0.452 |  |
| 5 | `eShopWCFService.CatalogServiceMock` (src/eShopWCFService/CatalogServiceMock.cs:L11) | WcfService1 | 0 | 1 | 1 | n/a | n/a | 0.452 |  |
| 6 | `eShopWCFService.Models.Infrastructure.CatalogDBInitializer` (src/eShopWCFService/Models/Infrastructure/CatalogDBInitializer.cs:L11) | WcfService1 | 0 | 1 | 1 | n/a | n/a | 0.452 |  |
| 7 | `eShopWinForms.Program` (src/eShopWinForms/Program.cs:L11) | eShopWinForms | 0 | 1 | 1 | n/a | n/a | 0.452 |  |
| 8 | `eShopWCFService.CatalogItemsStock` (src/eShopWCFService/Models/CatalogItemsStock.cs:L10) | WcfService1 | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 9 | `eShopWCFService.CatalogService` (src/eShopWCFService/CatalogService.svc.cs:L14) | WcfService1 | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 10 | `eShopWCFService.EntityModel` (src/eShopWCFService/EntityModel.cs:L10) | WcfService1 | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 11 | `eShopWCFService.ICatalogService` (src/eShopWCFService/ICatalogService.cs:L12) | WcfService1 | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 12 | `eShopWCFService.Models.CatalogBrand` (src/eShopWCFService/Models/CatalogBrand.cs:L10) | WcfService1 | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 13 | `eShopWCFService.Models.CatalogItem` (src/eShopWCFService/Models/CatalogItem.cs:L10) | WcfService1 | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 14 | `eShopWCFService.Models.CatalogType` (src/eShopWCFService/Models/CatalogType.cs:L10) | WcfService1 | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 15 | `eShopWCFService.Models.DiscountItem` (src/eShopWCFService/Models/DiscountItem.cs:L11) | WcfService1 | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 16 | `eShopWCFService.Models.Infrastructure.CatalogConfiguration` (src/eShopWCFService/Models/Infrastructure/CatalogConfiguration.cs:L8) | WcfService1 | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 17 | `eShopWinForms.CatalogView` (src/eShopWinForms/Views/CatalogView.Designer.cs:L3) | eShopWinForms | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 18 | `eShopWinForms.Controllers.AvailabilityEventArgs` (src/eShopWinForms/Controllers/ICatalogView.cs:L34) | eShopWinForms | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 19 | `eShopWinForms.Controllers.FilterEventArgs` (src/eShopWinForms/Controllers/ICatalogView.cs:L18) | eShopWinForms | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 20 | `eShopWinForms.Controllers.SearchStockEventArgs` (src/eShopWinForms/Controllers/ICatalogView.cs:L53) | eShopWinForms | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 21 | `eShopWinForms.Properties.Resources` (src/eShopWinForms/Properties/Resources.Designer.cs:L22) | eShopWinForms | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 22 | `eShopWinForms.Properties.Settings` (src/eShopWinForms/Properties/Settings.Designer.cs:L14) | eShopWinForms | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 23 | `eShopWinForms.eShopServiceReference.CatalogBrand` (src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L189) | eShopWinForms | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 24 | `eShopWinForms.eShopServiceReference.CatalogItem` (src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L16) | eShopWinForms | 0 | 0 | 1 | n/a | n/a | 0.286 |  |
| 25 | `eShopWinForms.eShopServiceReference.CatalogItemsStock` (src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L311) | eShopWinForms | 0 | 0 | 1 | n/a | n/a | 0.286 |  |

Dependency cycles between classes: 0.

