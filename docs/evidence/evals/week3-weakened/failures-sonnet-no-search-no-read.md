### Failure categories (failed trials)

| Category | claude-sonnet-5-5 |
|---|---|
| trials | 48 |
| failed trials | 29 (60%) |
| gave_up | 12 (41% of failures) |
| wrong_tool | 3 (10% of failures) |
| left_out | 14 (48% of failures) |

### Failed trials: claude-sonnet-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| demo-h4-daily-job-schedule | 1 | gave_up | missing fact /01:15\|1:15\|15 1 \* \* \*/; missing fact /INTERVAL 1 DAY\|1 day\|one day\|yesterday\|24 hours\|last day/ |
| demo-h4-checkout-total | 1 | left_out | missing fact /_POST\|\bPOST\b\|form/ |
| osc-h4-account-edit | 1 | gave_up | missing fact /last_modified\|last modified/; missing fact /entry_firstname\|entry_lastname\|first ?name\|last ?name\|\bname\b/ |
| osc-h4-currency-default | 1 | left_out | missing fact /''\|empty\|blank\|cleared\|clears/; missing fact /\bcode\b/ |
| eshop-h4-webforms-edit-save | 1 | left_out | missing fact /RouteData\|route/ |
| eshop-h4-webforms-paging | 1 | left_out | missing fact /\b10\b/ |
| eshop-h4-winforms-upload-image | 1 | gave_up | missing fact /\.jpg/; missing fact /\.png/; missing fact /\.gif/; missing fact /\.bmp/; missing fact /Assets/ |
| orchard-h4-webclient | 1 | wrong_tool | missing fact /ImageProfileManager/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaProcessing/Services/ImageProfileManager.cs |
| orchard-h4-sqlconnection | 1 | wrong_tool | missing fact /Worker/; missing fact /WaitForWork/; missing fact /\bWork\(\)\|\bWork\b(?!er)/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MessageBus/Brokers/SqlServer/Worker.cs |
| orchard-h4-transactionscope | 1 | gave_up | missing fact /RouteController/; no citation of orchard/src/Orchard.Web/Modules/Upgrade/Controllers/RouteController.cs |
| demo-h4-daily-job-schedule | 2 | left_out | missing fact /01:15\|1:15\|15 1 \* \* \*/; missing fact /INTERVAL 1 DAY\|1 day\|one day\|yesterday\|24 hours\|last day/ |
| demo-h4-checkout-total | 2 | left_out | missing fact /_POST\|\bPOST\b\|form/ |
| osc-h4-account-edit | 2 | left_out | missing fact /last_modified\|last modified/; missing fact /entry_firstname\|entry_lastname\|first ?name\|last ?name\|\bname\b/ |
| osc-h4-currency-default | 2 | left_out | missing fact /''\|empty\|blank\|cleared\|clears/; missing fact /\bcode\b/ |
| eshop-h4-webforms-edit-save | 2 | left_out | missing fact /RouteData\|route/ |
| eshop-h4-webforms-paging | 2 | left_out | missing fact /\b10\b/; missing fact /RouteData\|route/ |
| eshop-h4-winforms-upload-image | 2 | gave_up | missing fact /\.jpg/; missing fact /\.png/; missing fact /\.gif/; missing fact /\.bmp/; missing fact /Assets/; no citation of eshop-ntier/src/eShopWinForms/Helpers/UploadImageHelper.cs |
| orchard-h4-webclient | 2 | gave_up | missing fact /ImageProfileManager/; missing fact /OEmbedService/; missing fact /WebSearchController/; missing fact /ImageEditor/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaProcessing/Services/ImageProfileManager.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaLibrary/Services/OEmbedService.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Controllers/WebSearchController.cs; no citation of orchard/src/Orchard.Web/Modules/Orchard.ImageEditor/Controllers/AdminController.cs |
| orchard-h4-sqlconnection | 2 | wrong_tool | missing fact /Worker/; missing fact /WaitForWork/; missing fact /\bWork\(\)\|\bWork\b(?!er)/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MessageBus/Brokers/SqlServer/Worker.cs |
| orchard-h4-transactionscope | 2 | gave_up | missing fact /RouteController/; missing fact /RequiresNew/; no citation of orchard/src/Orchard.Web/Modules/Upgrade/Controllers/RouteController.cs |
| demo-h4-daily-job-schedule | 3 | left_out | missing fact /01:15\|1:15\|15 1 \* \* \*/; missing fact /INTERVAL 1 DAY\|1 day\|one day\|yesterday\|24 hours\|last day/ |
| osc-h4-account-edit | 3 | gave_up | missing fact /last_modified\|last modified/; missing fact /entry_firstname\|entry_lastname\|first ?name\|last ?name\|\bname\b/ |
| osc-h4-currency-default | 3 | left_out | missing fact /DEFAULT_CURRENCY/; missing fact /''\|empty\|blank\|cleared\|clears/; missing fact /\bcode\b/ |
| eshop-h4-webforms-edit-save | 3 | left_out | missing fact /RouteData\|route/ |
| eshop-h4-webforms-paging | 3 | left_out | missing fact /\b10\b/ |
| eshop-h4-winforms-upload-image | 3 | gave_up | missing fact /\.jpg/; missing fact /\.png/; missing fact /\.gif/; missing fact /\.bmp/; missing fact /Assets/; no citation of eshop-ntier/src/eShopWinForms/Helpers/UploadImageHelper.cs |
| orchard-h4-webclient | 3 | gave_up | missing fact /ImageProfileManager/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MediaProcessing/Services/ImageProfileManager.cs |
| orchard-h4-sqlconnection | 3 | gave_up | missing fact /Worker/; missing fact /WaitForWork/; missing fact /\bWork\(\)\|\bWork\b(?!er)/; no citation of orchard/src/Orchard.Web/Modules/Orchard.MessageBus/Brokers/SqlServer/Worker.cs |
| orchard-h4-transactionscope | 3 | gave_up | missing fact /RouteController/; missing fact /RequiresNew/; no citation of orchard/src/Orchard.Web/Modules/Upgrade/Controllers/RouteController.cs |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 48 | answerer attempt 1 | 48 | 0.0557 | 12.8 | 4.6 | 73% |
| claude-sonnet-5-5 | 48 | answerer retry | 10 | 0.0989 | 9.7 | 3.5 | 27% |
