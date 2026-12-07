# YARP routes: eshop-ntier

2 routes from 10 endpoint handlers in 1 web unit(s); 2 to the migrated app, 0 to legacy; 0 flagged for a person. Unmatched requests go to legacy.

| unit | type | status |
|---|---|---|
| eShopWCFService | wcf-service | not migrated |

| path | methods | cluster | unit | kind | handlers | flags |
|---|---|---|---|---|---|---|
| `/CatalogService.svc` | any | migrated | eShopWCFService | wcf | CatalogService::CreateAvailableStock, CatalogService::CreateCatalogItem, Catalog |  |
| `/CatalogService.svc/{**rest}` | any | migrated | eShopWCFService | wcf | CatalogService::CreateAvailableStock, CatalogService::CreateCatalogItem, Catalog |  |
