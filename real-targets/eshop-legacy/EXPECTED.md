# eShopModernizing (legacy .NET Framework): hand-checked ground truth

Source: github.com/dotnet-architecture/eShopModernizing @ 63bc9ec4414d (fetched read-only
into `workspaces/`, never committed). Three legacy apps, ingested as three repos:

| Repo | Subdir | Stack |
|---|---|---|
| eshop-mvc | eShopLegacyMVCSolution | ASP.NET MVC 5 + EF6 (also contains `eShopPorted`, an EF Core port) |
| eshop-webforms | eShopLegacyWebFormsSolution | ASP.NET Web Forms + EF6 |
| eshop-ntier | eShopLegacyNTier | WCF service (`CatalogService.svc`) + WinForms client, EF6 |

## Graph facts (checked against source with grep)
- The MVC and Web Forms apps map `CatalogItem` to the physical table **`Catalog`** with
  `builder.ToTable("Catalog")`:
  `eShopLegacyMVCSolution/src/eShopLegacyMVC/Models/CatalogDBContext.cs:59`, and the Web Forms copy at line 59 of its `CatalogDBContext.cs`.
  `CatalogBrand` and `CatalogType` are mapped the same way. So these apps share **3 tables**:
  `catalog`, `catalogbrand` and `catalogtype`.
- eshop-ntier has **no `ToTable`**. `EntityModel.cs:18-22` declares `DbSet<CatalogItem> CatalogItems`
  and similar sets, so EF6's pluralising convention gives `catalogitems`, `catalogbrands`,
  `catalogtypes` and `discountitems`. `CatalogItemsStock` has an explicit `[Table("CatalogItemsStock")]`.
  The convention edges must be **low confidence**, because a convention can be switched off in
  `OnModelCreating` or by a database-first EDMX.
- Writes to the catalog:
  - MVC: `CatalogService.cs:54` `db.CatalogItems.Add(catalogItem)`
  - Web Forms: `CatalogService.cs:55`
  - N-tier: `CatalogService.svc.cs:69` `ents.CatalogItems.Add(catalogItem)`
- No HTTP calls cross between the apps. The WinForms client reaches WCF through a generated
  service reference, which is not linked yet. So the expected result is **0 HTTP links**.
- The WinForms `CatalogController` is not an MVC controller, so it must get **no routes**.
- WCF routes cover only the `[OperationContract]` methods: `Dispose` must not be an endpoint.

## Q1: "What reads and writes the Catalog table, across all three apps?"
A correct answer:
1. lists the MVC and Web Forms `CatalogService` reads (`GetCatalogItemsPaginated`,
   `FindCatalogItem`) and writes (`Create`/`Update`/`RemoveCatalogItem`), plus the seed
   writer `CatalogDBInitializer::AddCatalogItems`;
2. says that eshop-ntier does **not** use `catalog` but `catalogitems`, at convention or low
   confidence, and cites `CatalogService.svc.cs`;
3. says it is **unknown** whether `catalogitems` and `Catalog` are the same physical table,
   or whether the apps share a database, because nothing in the code proves it.

Result: matched on all three points (see `docs/evidence/eshop-legacy/q1-catalog-table.jsonl`
and `docs/real-repo-run.md` section 5).
