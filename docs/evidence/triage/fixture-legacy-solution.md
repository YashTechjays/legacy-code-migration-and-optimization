# Triage: legacy-solution / shop / Shop.sln

Commit `ab55d0b1cf63`, generated 2026-12-05T20:38:44+00:00, rule pack B1 v2. Command: `lma triage tests/fixtures/dotnet/legacy-solution.manifest.yaml --solution Shop.sln --no-write`.

Thresholds: rewrite if rewrite >= 50.0% of lines; reuse if refactor + rewrite < 5.0%; otherwise refactor. Low confidence if bind coverage < 90% or packages are missing.

> NuGet packages not restored: run `lma fetch <target> --packages`

## Summary

| Bucket | Projects | Share of projects |
|---|---:|---:|
| refactor | 1 | 25.0% |
| reuse | 1 | 25.0% |
| rewrite | 2 | 50.0% |

| Lines | Count | Share |
|---|---:|---:|
| rewrite | 40 | 31.0% |
| refactor | 42 | 32.6% |
| reuse | 47 | 36.4% |

Projects needing human review: 2 of 4. Low-confidence projects: 1.

## Projects

| Project | Type | TFM | Lines | Rewrite | Refactor | Reuse | Bucket | Human review | Bind coverage | Confidence |
|---|---|---|---:|---:|---:|---:|---|---|---:|---|
| Shop.Core | library | v4.8 | 35 | 0.0% | 0.0% | 100.0% | **reuse** | no | 100.0% | high |
| Shop.Data | library | v4.8 | 31 | 0.0% | 83.9% | 16.1% | **refactor** | no | 100.0% | high |
| Shop.Services | wcf-service | v4.8 | 21 | 71.4% | 28.6% | 0.0% | **rewrite** | wcf-server | 100.0% | high |
| Shop.Web | webforms | v4.8 | 42 | 59.5% | 23.8% | 16.7% | **rewrite** | binary-reference, webforms | 94.4% | low |

## Why each project landed where it did

### Shop.Core (reuse)

- no refactor or rewrite tags: every bound API exists in .NET 10

### Shop.Data (refactor)

- `sqlclient` (refactor): 22 lines in 2 units, e.g. Shop.Data/OrderStore.cs:L14, Shop.Data/OrderStore.cs:L27. Replacement: Microsoft.Data.SqlClient.
- `config` (refactor): 4 lines in 1 units, e.g. Shop.Data/OrderStore.cs:L9. Replacement: appsettings.json + IConfiguration.

### Shop.Services (rewrite)

- `wcf-server` (rewrite): 15 lines in 3 units, e.g. Shop.Services/OrderService.svc:L1, Shop.Services/OrderService.svc.cs:L5, Shop.Services/OrderService.svc.cs:L9. Replacement: CoreWCF, gRPC or REST.
- `wcf` (refactor): 6 lines in 2 units, e.g. Shop.Services/IOrderService.cs:L5, Shop.Services/IOrderService.cs:L8. Replacement: CoreWCF (server contracts) or System.ServiceModel.* client packages.

### Shop.Web (rewrite)

- `webforms` (rewrite): 25 lines in 3 units, e.g. Shop.Web/Checkout.aspx:L1, Shop.Web/Checkout.aspx.cs:L11, Shop.Web/Checkout.aspx.cs:L13. Replacement: Razor Pages / Blazor (F2) or React (F1).
- `config` (refactor): 10 lines in 1 units, e.g. Shop.Web/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `system-web` (refactor): 9 lines in 1 units, e.g. Shop.Web/Checkout.aspx.cs:L13. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- human review: binary-only reference Acme.Legacy (lib/Acme.Legacy.dll, not in the repo)
- confidence: 1 package(s) not compiled against: Newtonsoft.Json 13.0.3 (not restored)

## Coupling hotspots

Unit: class. Metrics: fan_in, fan_out, scc_size. Score = mean percentile rank (0-1). Top 10% marked for human review. Churn: local tree: no git history for this repo.

| # | Class | Project | Fan-in | Fan-out | Cycle size | Churn commits | Churn lines | Score | Review |
|---:|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | `Shop.Core.PriceCalculator` (Shop.Core/PriceCalculator.cs:L7) | Shop.Core | 2 | 1 | 2 | n/a | n/a | 0.857 | yes |
| 2 | `Shop.Core.DiscountPolicy` (Shop.Core/DiscountPolicy.cs:L3) | Shop.Core | 1 | 1 | 2 | n/a | n/a | 0.762 |  |
| 3 | `Shop.Web.Checkout` (Shop.Web/Checkout.aspx.cs:L11) | Shop.Web | 0 | 3 | 1 | n/a | n/a | 0.524 |  |
| 4 | `Shop.Data.OrderStore` (Shop.Data/OrderStore.cs:L7) | Shop.Data | 2 | 0 | 1 | n/a | n/a | 0.500 |  |
| 5 | `Shop.Services.OrderService` (Shop.Services/OrderService.svc.cs:L5) | Shop.Services | 0 | 1 | 1 | n/a | n/a | 0.429 |  |
| 6 | `Shop.Common.Text` (Shop.Core/Text.cs:L3) | Shop.Core | 1 | 0 | 1 | n/a | n/a | 0.405 |  |
| 7 | `Shop.Core.Order` (Shop.Core/Order.cs:L5) | Shop.Core | 0 | 0 | 1 | n/a | n/a | 0.262 |  |
| 8 | `Shop.Services.IOrderService` (Shop.Services/IOrderService.cs:L5) | Shop.Services | 0 | 0 | 1 | n/a | n/a | 0.262 |  |

Dependency cycles between classes: 1.

- 2 classes: `Shop.Core.DiscountPolicy`, `Shop.Core.PriceCalculator`
