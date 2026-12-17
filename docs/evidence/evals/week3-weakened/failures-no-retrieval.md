### Failure categories (failed trials)

| Category | claude-haiku-5-5 |
|---|---|
| trials | 48 |
| failed trials | 37 (77%) |
| gave_up | 15 (41% of failures) |
| wrong_tool | 8 (22% of failures) |
| left_out | 14 (38% of failures) |

### Failed trials: claude-haiku-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| demo-h4-daily-job-schedule | 1 | gave_up | missing fact /01:15\|1:15\|15 1 \* \* \*/; missing fact /INTERVAL 1 DAY\|1 day\|one day\|yesterday\|24 hours\|last day/ |
| osc-h4-account-edit | 1 | left_out | missing fact /customers_info/; missing fact /last_modified\|last modified/; missing fact /entry_firstname\|entry_lastname\|first ?name\|last ?name\|\bname\b/ |
| osc-h4-currency-default | 1 | left_out | missing fact /DEFAULT_CURRENCY/; missing fact /''\|empty\|blank\|cleared\|clears/; missing fact /\bcode\b/ |
| osc-h4-language-delete | 1 | gave_up | missing fact /products_description/; missing fact /products_options_values/; missing fact /manufacturers_info/; missing fact /orders_status/; missing fact /products_options(?!_values)/ |
| osc-h4-product-viewed | 1 | wrong_tool | missing fact /products_description/; no citation of storefront/product_info.php |
| eshop-h4-webforms-edit-save | 1 | left_out | missing fact /UpdateCatalogItem/; missing fact /RouteData\|route/; missing fact /redirect/ |
| eshop-h4-webforms-paging | 1 | left_out | missing fact /GetCatalogItemsPaginated/; missing fact /\b10\b/; missing fact /RouteData\|route/ |
| eshop-h4-winforms-upload-image | 1 | wrong_tool | missing fact /\.jpg/; missing fact /\.png/; missing fact /\.gif/; missing fact /\.bmp/; missing fact /Assets/; no citation of eshop-ntier/src/eShopWinForms/Helpers/UploadImageHelper.cs |
| eshop-h4-wcf-seed | 1 | gave_up | missing fact /CatalogType\|catalog types/; missing fact /CatalogBrand\|catalog brands/; missing fact /Stock/; missing fact /Discount/; no citation of eshop-ntier/src/eShopWCFService/Models/Infrastructure/CatalogDBInitializer.cs |
| orchard-h4-webclient | 1 | gave_up | missing fact /ImageProfileManager/; missing fact /OEmbedService/; missing fact /WebSearchController/; missing fact /ImageEditor/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaProcessing/Services/ImageProfileManager.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaLibrary/Services/OEmbedService.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Controllers/WebSearchController.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.ImageEditor/Controllers/AdminController.cs |
| orchard-h4-sqlconnection | 1 | wrong_tool | missing fact /Worker/; missing fact /WaitForWork/; missing fact /\bWork\(\)\|\bWork\b(?!er)/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MessageBus/Brokers/SqlServer/Worker.cs |
| orchard-h4-transactionscope | 1 | gave_up | missing fact /RouteController/; no citation of orchard/src/Orchard.Web/Modules/Upgrade/Controllers/RouteController.cs |
| demo-h4-daily-job-schedule | 2 | left_out | missing fact /01:15\|1:15\|15 1 \* \* \*/; missing fact /INTERVAL 1 DAY\|1 day\|one day\|yesterday\|24 hours\|last day/ |
| osc-h4-account-edit | 2 | left_out | missing fact /customers_info/; missing fact /last_modified\|last modified/; missing fact /entry_firstname\|entry_lastname\|first ?name\|last ?name\|\bname\b/ |
| osc-h4-currency-default | 2 | left_out | missing fact /DEFAULT_CURRENCY/; missing fact /''\|empty\|blank\|cleared\|clears/; missing fact /\bcode\b/ |
| osc-h4-banner-delete | 2 | left_out | missing fact /(?:image\|unlink)/ |
| osc-h4-language-delete | 2 | left_out | missing fact /products_description/; missing fact /products_options_values/; missing fact /manufacturers_info/; missing fact /orders_status/; missing fact /products_options(?!_values)/ |
| osc-h4-product-viewed | 2 | wrong_tool | missing fact /products_description/; no citation of storefront/product_info.php |
| eshop-h4-webforms-edit-save | 2 | left_out | missing fact /UpdateCatalogItem/; missing fact /RouteData\|route/; missing fact /redirect/ |
| eshop-h4-webforms-paging | 2 | left_out | missing fact /GetCatalogItemsPaginated/; missing fact /\b10\b/; missing fact /RouteData\|route/ |
| eshop-h4-winforms-upload-image | 2 | gave_up | missing fact /\.jpg/; missing fact /\.png/; missing fact /\.gif/; missing fact /\.bmp/; missing fact /Assets/; no citation of eshop-ntier/src/eShopWinForms/Helpers/UploadImageHelper.cs |
| eshop-h4-wcf-seed | 2 | gave_up | missing fact /CatalogType\|catalog types/; missing fact /CatalogBrand\|catalog brands/; missing fact /Stock/; missing fact /Discount/; no citation of eshop-ntier/src/eShopWCFService/Models/Infrastructure/CatalogDBInitializer.cs |
| orchard-h4-webclient | 2 | wrong_tool | missing fact /ImageProfileManager/; missing fact /OEmbedService/; missing fact /WebSearchController/; missing fact /ImageEditor/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaProcessing/Services/ImageProfileManager.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaLibrary/Services/OEmbedService.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Controllers/WebSearchController.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.ImageEditor/Controllers/AdminController.cs |
| orchard-h4-sqlconnection | 2 | gave_up | missing fact /Worker/; missing fact /WaitForWork/; missing fact /\bWork\(\)\|\bWork\b(?!er)/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MessageBus/Brokers/SqlServer/Worker.cs |
| orchard-h4-transactionscope | 2 | gave_up | missing fact /RouteController/; missing fact /RequiresNew/; no citation of orchard/src/Orchard.Web/Modules/Upgrade/Controllers/RouteController.cs |
| demo-h4-daily-job-schedule | 3 | left_out | missing fact /01:15\|1:15\|15 1 \* \* \*/; missing fact /INTERVAL 1 DAY\|1 day\|one day\|yesterday\|24 hours\|last day/ |
| osc-h4-account-edit | 3 | left_out | missing fact /customers_info/; missing fact /last_modified\|last modified/ |
| osc-h4-currency-default | 3 | wrong_tool | missing fact /DEFAULT_CURRENCY/; missing fact /''\|empty\|blank\|cleared\|clears/; missing fact /\bcode\b/ |
| osc-h4-language-delete | 3 | gave_up | missing fact /products_description/; missing fact /products_options_values/; missing fact /manufacturers_info/; missing fact /orders_status/; missing fact /products_options(?!_values)/ |
| osc-h4-product-viewed | 3 | wrong_tool | missing fact /products_description/; no citation of storefront/product_info.php |
| eshop-h4-webforms-edit-save | 3 | left_out | missing fact /UpdateCatalogItem/; missing fact /RouteData\|route/; missing fact /redirect/ |
| eshop-h4-webforms-paging | 3 | gave_up | missing fact /GetCatalogItemsPaginated/; missing fact /\b10\b/; missing fact /RouteData\|route/ |
| eshop-h4-winforms-upload-image | 3 | gave_up | missing fact /\.jpg/; missing fact /\.png/; missing fact /\.gif/; missing fact /\.bmp/; missing fact /Assets/; no citation of eshop-ntier/src/eShopWinForms/Helpers/UploadImageHelper.cs |
| eshop-h4-wcf-seed | 3 | gave_up | missing fact /CatalogType\|catalog types/; missing fact /CatalogBrand\|catalog brands/; missing fact /Stock/; missing fact /Discount/; no citation of eshop-ntier/src/eShopWCFService/Models/Infrastructure/CatalogDBInitializer.cs |
| orchard-h4-webclient | 3 | wrong_tool | missing fact /ImageProfileManager/; missing fact /ImageEditor/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaProcessing/Services/ImageProfileManager.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.ImageEditor/Controllers/AdminController.cs |
| orchard-h4-sqlconnection | 3 | gave_up | missing fact /Worker/; missing fact /WaitForWork/; missing fact /\bWork\(\)\|\bWork\b(?!er)/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MessageBus/Brokers/SqlServer/Worker.cs |
| orchard-h4-transactionscope | 3 | gave_up | missing fact /RouteController/; no citation of orchard/src/Orchard.Web/Modules/Upgrade/Controllers/RouteController.cs |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 48 | answerer attempt 1 | 48 | 0.0037 | 18.4 | 3.7 | 80% |
| claude-haiku-5-5 | 48 | answerer retry | 8 | 0.0058 | 22.1 | 3.5 | 20% |
