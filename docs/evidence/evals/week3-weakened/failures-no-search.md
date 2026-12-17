### Failure categories (failed trials)

| Category | claude-haiku-5-5 |
|---|---|
| trials | 48 |
| failed trials | 10 (21%) |
| gave_up | 8 (80% of failures) |
| wrong_tool | 1 (10% of failures) |
| left_out | 1 (10% of failures) |

### Failed trials: claude-haiku-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| orchard-h4-webclient | 1 | gave_up | missing fact /ImageProfileManager/; missing fact /OEmbedService/; missing fact /WebSearchController/; missing fact /ImageEditor/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaProcessing/Services/ImageProfileManager.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaLibrary/Services/OEmbedService.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Controllers/WebSearchController.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.ImageEditor/Controllers/AdminController.cs |
| orchard-h4-sqlconnection | 1 | wrong_tool | missing fact /Worker/; missing fact /WaitForWork/; missing fact /\bWork\(\)\|\bWork\b(?!er)/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MessageBus/Brokers/SqlServer/Worker.cs |
| orchard-h4-transactionscope | 1 | gave_up | missing fact /RouteController/; missing fact /RequiresNew/; no citation of orchard/src/Orchard.Web/Modules/Upgrade/Controllers/RouteController.cs |
| orchard-h4-webclient | 2 | gave_up | missing fact /ImageProfileManager/; missing fact /OEmbedService/; missing fact /WebSearchController/; missing fact /ImageEditor/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaProcessing/Services/ImageProfileManager.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaLibrary/Services/OEmbedService.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Controllers/WebSearchController.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.ImageEditor/Controllers/AdminController.cs |
| orchard-h4-sqlconnection | 2 | gave_up | missing fact /Worker/; missing fact /WaitForWork/; missing fact /\bWork\(\)\|\bWork\b(?!er)/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MessageBus/Brokers/SqlServer/Worker.cs |
| orchard-h4-transactionscope | 2 | gave_up | missing fact /RouteController/; missing fact /RequiresNew/; no citation of orchard/src/Orchard.Web/Modules/Upgrade/Controllers/RouteController.cs |
| eshop-h4-winforms-upload-image | 3 | gave_up | missing fact /\.jpg/; missing fact /\.png/; missing fact /\.gif/; missing fact /\.bmp/; missing fact /Assets/; no citation of eshop-ntier/src/eShopWinForms/Helpers/UploadImageHelper.cs |
| orchard-h4-webclient | 3 | gave_up | missing fact /ImageProfileManager/; missing fact /OEmbedService/; missing fact /WebSearchController/; missing fact /ImageEditor/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaProcessing/Services/ImageProfileManager.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaLibrary/Services/OEmbedService.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Controllers/WebSearchController.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.ImageEditor/Controllers/AdminController.cs |
| orchard-h4-sqlconnection | 3 | gave_up | missing fact /Worker/; missing fact /WaitForWork/; missing fact /\bWork\(\)\|\bWork\b(?!er)/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MessageBus/Brokers/SqlServer/Worker.cs |
| orchard-h4-transactionscope | 3 | left_out | missing fact /RouteController/; missing fact /RequiresNew/; no citation of orchard/src/Orchard.Web/Modules/Upgrade/Controllers/RouteController.cs |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 48 | answerer attempt 1 | 48 | 0.0059 | 18.5 | 6.5 | 85% |
| claude-haiku-5-5 | 48 | answerer retry | 8 | 0.0060 | 20.2 | 4.1 | 15% |
