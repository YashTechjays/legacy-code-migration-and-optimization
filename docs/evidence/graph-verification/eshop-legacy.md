# Graph verification: eshop-legacy

Generated 2026-12-05T20:36:59+00:00. Command: `lma verify-graph real-targets/eshop-legacy`.

## Compiler check: eshop-mvc (commit `63bc9ec4414d`)

CALLS edges re-resolved by Roslyn with one compilation per project and real references (.NET Framework 4.8 reference assemblies, restored NuGet DLLs, project references). Same compiler as the graph build, better inputs.

| Checked | Confirmed | Contradicted | Unverifiable | Confirmed share |
|---:|---:|---:|---:|---:|
| 95 | 95 | 0 | 0 | 100.0% |

In-source calls the compiler finds that the graph lacks: 0 (plus 0 whose caller or callee has no Function node). UNRESOLVED edges: 0, of which the compiler resolves 0 (candidates only; the graph is not changed).

Not checked by a compiler (structure or SQL/route facts): CONTAINS 300, DEPENDS_ON 97, EXPOSES 24, READS 10, WRITES 9.

## Compiler check: eshop-webforms (commit `63bc9ec4414d`)

CALLS edges re-resolved by Roslyn with one compilation per project and real references (.NET Framework 4.8 reference assemblies, restored NuGet DLLs, project references). Same compiler as the graph build, better inputs.

| Checked | Confirmed | Contradicted | Unverifiable | Confirmed share |
|---:|---:|---:|---:|---:|
| 53 | 53 | 0 | 0 | 100.0% |

In-source calls the compiler finds that the graph lacks: 0 (plus 0 whose caller or callee has no Function node). UNRESOLVED edges: 0, of which the compiler resolves 0 (candidates only; the graph is not changed).

Not checked by a compiler (structure or SQL/route facts): CONTAINS 195, DEPENDS_ON 65, EXPOSES 10, READS 6, WRITES 6.

## Compiler check: eshop-ntier (commit `63bc9ec4414d`)

CALLS edges re-resolved by Roslyn with one compilation per project and real references (.NET Framework 4.8 reference assemblies, restored NuGet DLLs, project references). Same compiler as the graph build, better inputs.

| Checked | Confirmed | Contradicted | Unverifiable | Confirmed share |
|---:|---:|---:|---:|---:|
| 52 | 44 | 0 | 8 | 84.6% |

In-source calls the compiler finds that the graph lacks: 20 (plus 4 whose caller or callee has no Function node). UNRESOLVED edges: 0, of which the compiler resolves 0 (candidates only; the graph is not changed).

Not checked by a compiler (structure or SQL/route facts): CONTAINS 252, DEPENDS_ON 41, EXPOSES 10, READS 10, WRITES 9.

Unverifiable, by reason:

- file is in no compiled project: 8

Missing edges (first 20):

- `eShopWinForms.eShopServiceReference.CatalogServiceClient::FindCatalogItem` -> `eShopWinForms.eShopServiceReference.ICatalogService::FindCatalogItem` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L590
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::FindCatalogItemAsync` -> `eShopWinForms.eShopServiceReference.ICatalogService::FindCatalogItemAsync` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L594
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::GetCatalogBrands` -> `eShopWinForms.eShopServiceReference.ICatalogService::GetCatalogBrands` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L598
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::GetCatalogBrandsAsync` -> `eShopWinForms.eShopServiceReference.ICatalogService::GetCatalogBrandsAsync` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L602
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::GetCatalogItems` -> `eShopWinForms.eShopServiceReference.ICatalogService::GetCatalogItems` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L606
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::GetCatalogItemsAsync` -> `eShopWinForms.eShopServiceReference.ICatalogService::GetCatalogItemsAsync` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L610
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::GetCatalogTypes` -> `eShopWinForms.eShopServiceReference.ICatalogService::GetCatalogTypes` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L614
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::GetCatalogTypesAsync` -> `eShopWinForms.eShopServiceReference.ICatalogService::GetCatalogTypesAsync` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L618
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::GetAvailableStock` -> `eShopWinForms.eShopServiceReference.ICatalogService::GetAvailableStock` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L622
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::GetAvailableStockAsync` -> `eShopWinForms.eShopServiceReference.ICatalogService::GetAvailableStockAsync` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L626
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::CreateAvailableStock` -> `eShopWinForms.eShopServiceReference.ICatalogService::CreateAvailableStock` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L630
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::CreateAvailableStockAsync` -> `eShopWinForms.eShopServiceReference.ICatalogService::CreateAvailableStockAsync` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L634
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::CreateCatalogItem` -> `eShopWinForms.eShopServiceReference.ICatalogService::CreateCatalogItem` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L638
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::CreateCatalogItemAsync` -> `eShopWinForms.eShopServiceReference.ICatalogService::CreateCatalogItemAsync` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L642
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::UpdateCatalogItem` -> `eShopWinForms.eShopServiceReference.ICatalogService::UpdateCatalogItem` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L646
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::UpdateCatalogItemAsync` -> `eShopWinForms.eShopServiceReference.ICatalogService::UpdateCatalogItemAsync` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L650
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::RemoveCatalogItem` -> `eShopWinForms.eShopServiceReference.ICatalogService::RemoveCatalogItem` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L654
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::RemoveCatalogItemAsync` -> `eShopWinForms.eShopServiceReference.ICatalogService::RemoveCatalogItemAsync` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L658
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::GetDiscount` -> `eShopWinForms.eShopServiceReference.ICatalogService::GetDiscount` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L662
- `eShopWinForms.eShopServiceReference.CatalogServiceClient::GetDiscountAsync` -> `eShopWinForms.eShopServiceReference.ICatalogService::GetDiscountAsync` at src/eShopWinForms/Connected Services/eShopServiceReference/Reference.cs:L666

## build A (seed 11) vs build B (seed 29)

Nodes 771 / 771, edges 1247 / 1247. Differences: **0**.


## IR vs Neo4j

Nodes 771 / 771, edges 1247 / 1247. Differences: **0**.


