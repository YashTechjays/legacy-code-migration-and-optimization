# YARP routes: eshop-mvc

17 routes from 24 endpoint handlers in 2 web unit(s); 3 to the migrated app, 14 to legacy; 17 flagged for a person. Unmatched requests go to legacy.

| unit | type | status |
|---|---|---|
| eShopPorted | library | compiles |
| eShopLegacyMVC | mvc | compiles |

| path | methods | cluster | unit | kind | handlers | flags |
|---|---|---|---|---|---|---|
| `/` | any | legacy | eShopPorted | mvc | CatalogController::Index, CatalogController::Index | defined by more than one unit (eShopPorted, eShopLegacyMVC): a person decides which app serves it |
| `/api/Brands` | any | migrated | eShopPorted | attribute | BrandsController::Index | overlaps /api/Brands/{id?} (legacy): YARP picks by route precedence (literal beats parameter), legacy by registration order; a person checks; overlaps /api/Bran |
| `/api/Brands/{id?}` | DELETE | legacy | eShopLegacyMVC | webapi | BrandsController::Delete | overlaps /api/Brands (migrated): YARP picks by route precedence (literal beats parameter), legacy by registration order; a person checks; overlaps /api/Brands/{ |
| `/api/Brands/{id?}` | GET | legacy | eShopLegacyMVC | webapi | BrandsController::Get | overlaps /api/Brands (migrated): YARP picks by route precedence (literal beats parameter), legacy by registration order; a person checks |
| `/api/Brands/{id}` | DELETE | migrated | eShopPorted | attribute | BrandsController::Delete | overlaps /api/Brands/{id?} (legacy): YARP picks by route precedence (literal beats parameter), legacy by registration order; a person checks |
| `/api/Files` | any | migrated | eShopPorted | attribute | FilesController::Index | overlaps /api/Files/{id?} (legacy): YARP picks by route precedence (literal beats parameter), legacy by registration order; a person checks |
| `/api/Files/{id?}` | GET | legacy | eShopLegacyMVC | webapi | FilesController::Get | overlaps /api/Files (migrated): YARP picks by route precedence (literal beats parameter), legacy by registration order; a person checks |
| `/Catalog` | any | legacy | eShopPorted | mvc | CatalogController::Index, CatalogController::Index | defined by more than one unit (eShopPorted, eShopLegacyMVC): a person decides which app serves it |
| `/Catalog/Create/{id?}` | any | legacy | eShopPorted | mvc | CatalogController::Create, CatalogController::Create | defined by more than one unit (eShopPorted, eShopLegacyMVC): a person decides which app serves it |
| `/Catalog/Create/{id?}` | POST | legacy | eShopPorted | mvc | CatalogController::Create, CatalogController::Create | defined by more than one unit (eShopPorted, eShopLegacyMVC): a person decides which app serves it |
| `/Catalog/Delete/{id?}` | any | legacy | eShopPorted | mvc | CatalogController::Delete, CatalogController::Delete | defined by more than one unit (eShopPorted, eShopLegacyMVC): a person decides which app serves it |
| `/Catalog/Delete/{id?}` | POST | legacy | eShopPorted | mvc | CatalogController::DeleteConfirmed, CatalogController::DeleteConfirmed | defined by more than one unit (eShopPorted, eShopLegacyMVC): a person decides which app serves it |
| `/Catalog/Details/{id?}` | any | legacy | eShopPorted | mvc | CatalogController::Details, CatalogController::Details | defined by more than one unit (eShopPorted, eShopLegacyMVC): a person decides which app serves it |
| `/Catalog/Edit/{id?}` | any | legacy | eShopPorted | mvc | CatalogController::Edit, CatalogController::Edit | defined by more than one unit (eShopPorted, eShopLegacyMVC): a person decides which app serves it |
| `/Catalog/Edit/{id?}` | POST | legacy | eShopPorted | mvc | CatalogController::Edit, CatalogController::Edit | defined by more than one unit (eShopPorted, eShopLegacyMVC): a person decides which app serves it |
| `/Catalog/Index/{id?}` | any | legacy | eShopPorted | mvc | CatalogController::Index, CatalogController::Index | defined by more than one unit (eShopPorted, eShopLegacyMVC): a person decides which app serves it |
| `/items/{catalogItemId:int}/pic` | GET | legacy | eShopPorted | attribute | PicController::Index, PicController::Index | defined by more than one unit (eShopPorted, eShopLegacyMVC): a person decides which app serves it |
