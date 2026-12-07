# YARP routes: eshop-mvc

11 routes from 12 endpoint handlers in 1 web unit(s); 4 to the migrated app, 7 to legacy; 0 flagged for a person. Unmatched requests go to legacy.

| unit | type | status |
|---|---|---|
| eShopLegacyMVC | mvc | compiles |

Endpoints in units that are not web apps (not routed): eShopPorted (library): 12

| path | methods | cluster | unit | kind | handlers | flags |
|---|---|---|---|---|---|---|
| `/` | any | legacy | eShopLegacyMVC | mvc | CatalogController::Index |  |
| `/api/Brands/{id?}` | DELETE | migrated | eShopLegacyMVC | webapi | BrandsController::Delete |  |
| `/api/Brands/{id?}` | GET | migrated | eShopLegacyMVC | webapi | BrandsController::Get |  |
| `/api/Files/{id?}` | GET | legacy | eShopLegacyMVC | webapi | FilesController::Get |  |
| `/Catalog` | any | legacy | eShopLegacyMVC | mvc | CatalogController::Index |  |
| `/Catalog/Create/{id?}` | any | legacy | eShopLegacyMVC | mvc | CatalogController::Create |  |
| `/Catalog/Delete/{id?}` | any | legacy | eShopLegacyMVC | mvc | CatalogController::Delete, CatalogController::DeleteConfirmed |  |
| `/Catalog/Details/{id?}` | any | migrated | eShopLegacyMVC | mvc | CatalogController::Details |  |
| `/Catalog/Edit/{id?}` | any | legacy | eShopLegacyMVC | mvc | CatalogController::Edit |  |
| `/Catalog/Index/{id?}` | any | legacy | eShopLegacyMVC | mvc | CatalogController::Index |  |
| `/items/{catalogItemId:int}/pic` | GET | migrated | eShopLegacyMVC | attribute | PicController::Index |  |
