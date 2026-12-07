# YARP routes: orchard

309 routes from 530 endpoint handlers in 47 web unit(s); 0 to the migrated app, 309 to legacy; 309 flagged for a person. Unmatched requests go to legacy.

| unit | type | status |
|---|---|---|
| Orchard.Core | mvc | not migrated |
| Orchard.Alias | mvc | not migrated |
| Orchard.AntiSpam | mvc | not migrated |
| Orchard.AuditTrail | mvc | not migrated |
| Orchard.Blogs | mvc | not migrated |
| Orchard.Comments | mvc | not migrated |
| Orchard.ContentPicker | mvc | not migrated |
| Orchard.ContentPreview | mvc | not migrated |
| Orchard.ContentTypes | mvc | not migrated |
| Orchard.CustomForms | mvc | not migrated |
| Orchard.Dashboards | mvc | not migrated |
| Orchard.DesignerTools | mvc | not migrated |
| Orchard.DynamicForms | mvc | not migrated |
| Orchard.Email | mvc | not migrated |
| Orchard.ImageEditor | mvc | not migrated |
| Orchard.ImportExport | mvc | not migrated |
| Orchard.Indexing | mvc | not migrated |
| Orchard.JobsQueue | mvc | not migrated |
| Orchard.Layouts | mvc | not migrated |
| Orchard.Lists | mvc | not migrated |
| Orchard.Localization | mvc | not migrated |
| Orchard.Media | mvc | not migrated |
| Orchard.MediaLibrary.WebSearch | mvc | not migrated |
| Orchard.MediaLibrary | mvc | not migrated |
| Orchard.MediaPicker | mvc | not migrated |
| Orchard.MediaProcessing | mvc | not migrated |
| Orchard.Modules | mvc | not migrated |
| Orchard.MultiTenancy | mvc | not migrated |
| Orchard.OpenId | mvc | not migrated |
| Orchard.OutputCache | mvc | not migrated |
| Orchard.Packaging | mvc | not migrated |
| Orchard.Projections | mvc | not migrated |
| Orchard.Recipes | mvc | not migrated |
| Orchard.Roles | mvc | not migrated |
| Orchard.Rules | mvc | not migrated |
| Orchard.Search | mvc | not migrated |
| Orchard.Setup | mvc | not migrated |
| Orchard.Tags | mvc | not migrated |
| Orchard.Taxonomies | mvc | not migrated |
| Orchard.Templates | mvc | not migrated |
| Orchard.Themes | mvc | not migrated |
| Orchard.Tokens | mvc | not migrated |
| Orchard.Users | mvc | not migrated |
| Orchard.Warmup | mvc | not migrated |
| Orchard.Widgets | mvc | not migrated |
| Orchard.Workflows | mvc | not migrated |
| Upgrade | mvc | not migrated |

Endpoints in units that are not web apps (not routed): Orchard.Framework.Tests (mvc): 7

| path | methods | cluster | unit | kind | handlers | flags |
|---|---|---|---|---|---|---|
| `/` | any | legacy | Orchard.Tags | mvc | HomeController::Index | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/` | POST | legacy | Orchard.Core | mvc | HomeController::ServiceEndpoint | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Account/AccessDenied/{id?}` | any | legacy | Orchard.OpenId | mvc | AccountController::AccessDenied, AccountController::AccessDenied | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Account/Challenge/{id?}` | any | legacy | Orchard.OpenId | mvc | AccountController::Challenge | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Account/ChallengeEmail/{id?}` | any | legacy | Orchard.Users | mvc | AccountController::ChallengeEmail | route table not found in source; template default assumed |
| `/Account/ChallengeEmailFail/{id?}` | any | legacy | Orchard.Users | mvc | AccountController::ChallengeEmailFail | route table not found in source; template default assumed |
| `/Account/ChallengeEmailSent/{id?}` | any | legacy | Orchard.Users | mvc | AccountController::ChallengeEmailSent | route table not found in source; template default assumed |
| `/Account/ChallengeEmailSuccess/{id?}` | any | legacy | Orchard.Users | mvc | AccountController::ChallengeEmailSuccess | route table not found in source; template default assumed |
| `/Account/ChangeExpiredPassword/{id?}` | any | legacy | Orchard.Users | mvc | AccountController::ChangeExpiredPassword | route table not found in source; template default assumed |
| `/Account/ChangePassword/{id?}` | any | legacy | Orchard.Users | mvc | AccountController::ChangePassword | route table not found in source; template default assumed |
| `/Account/ChangePasswordSuccess/{id?}` | any | legacy | Orchard.Users | mvc | AccountController::ChangePasswordSuccess | route table not found in source; template default assumed |
| `/Account/Error/{id?}` | any | legacy | Orchard.OpenId | mvc | AccountController::Error | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Account/LogOff/{id?}` | any | legacy | Orchard.OpenId | mvc | AccountController::LogOff, AccountController::LogOff | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Account/LogOn/{id?}` | any | legacy | Orchard.Users | mvc | AccountController::LogOn | route table not found in source; template default assumed |
| `/Account/LogOn/{id?}` | GET | legacy | Orchard.OpenId | mvc | AccountController::LogOn | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Account/LogOn/{id?}` | POST | legacy | Orchard.OpenId | mvc | AccountController::LogOn, AccountController::LogOn | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Account/LogonCallback/{id?}` | any | legacy | Orchard.OpenId | mvc | AccountController::LogonCallback | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Account/LostPassword/{id?}` | any | legacy | Orchard.Users | mvc | AccountController::LostPassword | route table not found in source; template default assumed |
| `/Account/Register/{id?}` | any | legacy | Orchard.Users | mvc | AccountController::Register | route table not found in source; template default assumed |
| `/Account/RegistrationPending/{id?}` | any | legacy | Orchard.Users | mvc | AccountController::RegistrationPending | route table not found in source; template default assumed |
| `/Account/RequestChallengeEmail/{id?}` | any | legacy | Orchard.Users | mvc | AccountController::RequestChallengeEmail, AccountController::RequestChallengeEma | route table not found in source; template default assumed |
| `/Account/RequestLostPassword/{id?}` | any | legacy | Orchard.Users | mvc | AccountController::RequestLostPassword | route table not found in source; template default assumed |
| `/Action/Add/{id?}` | any | legacy | Orchard.Rules | mvc | ActionController::Add | route table not found in source; template default assumed |
| `/Action/Delete/{id?}` | POST | legacy | Orchard.Rules | mvc | ActionController::Delete | route table not found in source; template default assumed |
| `/Action/Edit/{id?}` | any | legacy | Orchard.Rules | mvc | ActionController::Edit, ActionController::EditPost | route table not found in source; template default assumed |
| `/Admin` | any | legacy | Orchard.Core | mvc | AdminController::Index, AdminController::Index, AdminController::Index, AdminCon | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin` | POST | legacy | Orchard.Core | mvc | AdminController::Index, AdminController::Index, AdminController::IndexPOST, Admi | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin/Activate/{id?}` | POST | legacy | Orchard.Themes | mvc | AdminController::Activate | route table not found in source; template default assumed |
| `/Admin/Add/{id?}` | any | legacy | Orchard.Alias | mvc | AdminController::Add, AdminController::Add, AdminController::Add | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin/Add/{id?}` | POST | legacy | Orchard.Alias | mvc | AdminController::Add, AdminController::Add, AdminController::AddPost | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin/AddCulture/{id?}` | POST | legacy | Orchard.Core | mvc | AdminController::AddCulture | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/AddFieldTo/{id?}` | any | legacy | Orchard.ContentTypes | mvc | AdminController::AddFieldTo, AdminController::AddFieldToPOST | route table not found in source; template default assumed |
| `/Admin/AddFromClient/{id?}` | POST | legacy | Orchard.Media | mvc | AdminController::AddFromClient | route table not found in source; template default assumed |
| `/Admin/AddLayer/{id?}` | any | legacy | Orchard.Widgets | mvc | AdminController::AddLayer, AdminController::AddLayerPOST | route table not found in source; template default assumed |
| `/Admin/AddModelError/{id?}` | any | legacy | Orchard.MediaProcessing | mvc | AdminController::AddModelError, AdminController::AddModelError, AdminController: | route table not found in source; template default assumed; defined by more than one unit (Orchard.MediaProcessing, Orchard.Projections, Orchard.Rules, Orchard.U |
| `/Admin/AddPartsTo/{id?}` | any | legacy | Orchard.ContentTypes | mvc | AdminController::AddPartsTo, AdminController::AddPartsToPOST | route table not found in source; template default assumed |
| `/Admin/AddWidget/{id?}` | any | legacy | Orchard.Widgets | mvc | AdminController::AddWidget, AdminController::AddWidgetPublishPOST, AdminControll | route table not found in source; template default assumed |
| `/Admin/Approve/{id?}` | POST | legacy | Orchard.Comments | mvc | AdminController::Approve, AdminController::Approve | route table not found in source; template default assumed; defined by more than one unit (Orchard.Comments, Orchard.Users): a person decides which app serves it |
| `/Admin/Assign/{id?}` | any | legacy | Orchard.Roles | mvc | AdminController::Assign, AdminController::AssignPOST | route table not found in source; template default assumed |
| `/Admin/ChildFolders/{id?}` | any | legacy | Orchard.MediaLibrary | mvc | AdminController::ChildFolders | route table not found in source; template default assumed |
| `/Admin/ChooseWidget/{id?}` | any | legacy | Orchard.Widgets | mvc | AdminController::ChooseWidget | route table not found in source; template default assumed |
| `/Admin/Clone/{id?}` | POST | legacy | Orchard.Core | mvc | AdminController::Clone, AdminController::Clone | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin/ContentTypeName/{id?}` | any | legacy | Orchard.ContentTypes | mvc | AdminController::ContentTypeName | route table not found in source; template default assumed |
| `/Admin/Create/{id?}` | any | legacy | Orchard.Core | mvc | AdminController::Create, AdminController::Create, AdminController::Create, Admin | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin/Create/{id?}` | POST | legacy | Orchard.Core | mvc | AdminController::CreatePOST, AdminController::CreateAndPublishPOST, AdminControl | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin/CreateFolder/{id?}` | POST | legacy | Orchard.MediaPicker | mvc | AdminController::CreateFolder | route table not found in source; template default assumed |
| `/Admin/CreateMenuItem/{id?}` | any | legacy | Orchard.Core | mvc | AdminController::CreateMenuItem, AdminController::CreateMenuItemPost | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/CreatePart/{id?}` | any | legacy | Orchard.ContentTypes | mvc | AdminController::CreatePart, AdminController::CreatePartPOST | route table not found in source; template default assumed |
| `/Admin/Culture/{id?}` | any | legacy | Orchard.Core | mvc | AdminController::Culture | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/Delete/{id?}` | POST | legacy | Orchard.Core | mvc | AdminController::Delete, AdminController::Delete, AdminController::Delete, Admin | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin/DeleteCulture/{id?}` | POST | legacy | Orchard.Core | mvc | AdminController::DeleteCulture | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/DeleteWorkflow/{id?}` | POST | legacy | Orchard.Workflows | mvc | AdminController::DeleteWorkflow | route table not found in source; template default assumed |
| `/Admin/Detail/{id?}` | any | legacy | Orchard.AuditTrail | mvc | AdminController::Detail | route table not found in source; template default assumed |
| `/Admin/Details/{id?}` | any | legacy | Orchard.Comments | mvc | AdminController::Details, AdminController::Details | route table not found in source; template default assumed; defined by more than one unit (Orchard.Comments, Orchard.JobsQueue): a person decides which app serve |
| `/Admin/Details/{id?}` | POST | legacy | Orchard.Comments | mvc | AdminController::Details | route table not found in source; template default assumed |
| `/Admin/Disable/{id?}` | any | legacy | Orchard.Rules | mvc | AdminController::Disable | route table not found in source; template default assumed |
| `/Admin/Disable/{id?}` | POST | legacy | Orchard.Comments | mvc | AdminController::Disable, AdminController::Disable, AdminController::Disable | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin/DiscardDraft/{id?}` | POST | legacy | Orchard.Core | mvc | AdminController::DiscardDraft | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/Display/{id?}` | any | legacy | Orchard.Core | mvc | AdminController::Display | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/Edit/{id?}` | any | legacy | Orchard.Core | mvc | AdminController::Edit, AdminController::Edit, AdminController::Edit, AdminContro | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin/Edit/{id?}` | POST | legacy | Orchard.Core | mvc | AdminController::Edit, AdminController::Edit, AdminController::Delete, AdminCont | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin/EditActivity/{id?}` | any | legacy | Orchard.Workflows | mvc | AdminController::EditActivity, AdminController::EditActivityPost, AdminControlle | route table not found in source; template default assumed |
| `/Admin/EditField/{id?}` | any | legacy | Orchard.ContentTypes | mvc | AdminController::EditField, AdminController::EditFieldPOST | route table not found in source; template default assumed |
| `/Admin/EditLayer/{id?}` | any | legacy | Orchard.Widgets | mvc | AdminController::EditLayer, AdminController::EditLayerDeletePOST, AdminControlle | route table not found in source; template default assumed |
| `/Admin/EditMedia/{id?}` | any | legacy | Orchard.Media | mvc | AdminController::EditMedia, AdminController::EditMediaDeletePOST | route table not found in source; template default assumed |
| `/Admin/EditPart/{id?}` | any | legacy | Orchard.ContentTypes | mvc | AdminController::DeletePart, AdminController::EditPart, AdminController::EditPar | route table not found in source; template default assumed |
| `/Admin/EditPlacement/{id?}` | any | legacy | Orchard.ContentTypes | mvc | AdminController::EditPlacement, AdminController::EditPlacementPost, AdminControl | route table not found in source; template default assumed |
| `/Admin/EditProperties/{id?}` | any | legacy | Orchard.Media | mvc | AdminController::EditProperties, AdminController::EditProperties | route table not found in source; template default assumed; defined by more than one unit (Orchard.Media, Orchard.Workflows): a person decides which app serves i |
| `/Admin/EditProperties/{id?}` | POST | legacy | Orchard.Media | mvc | AdminController::EditProperties, AdminController::EditPropertiesDeletePOST, Admi | route table not found in source; template default assumed; defined by more than one unit (Orchard.Media, Orchard.Workflows): a person decides which app serves i |
| `/Admin/EditWidget/{id?}` | any | legacy | Orchard.Widgets | mvc | AdminController::EditWidget, AdminController::EditWidgetDeletePOST, AdminControl | route table not found in source; template default assumed |
| `/Admin/Enable/{id?}` | any | legacy | Orchard.Rules | mvc | AdminController::Enable | route table not found in source; template default assumed |
| `/Admin/Enable/{id?}` | POST | legacy | Orchard.Comments | mvc | AdminController::Enable, AdminController::Enable, AdminController::Enable | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin/Export/{id?}` | any | legacy | Orchard.ImportExport | mvc | AdminController::Export, AdminController::ExportPOST | route table not found in source; template default assumed |
| `/Admin/Features/{id?}` | any | legacy | Orchard.Modules | mvc | AdminController::Features, AdminController::FeaturesPOST | route table not found in source; template default assumed |
| `/Admin/FetchSimilarTags/{id?}` | any | legacy | Orchard.Tags | mvc | AdminController::FetchSimilarTags | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/FieldName/{id?}` | any | legacy | Orchard.ContentTypes | mvc | AdminController::FieldName | route table not found in source; template default assumed |
| `/Admin/GetEnabledFeatures/{id?}` | any | legacy | Orchard.Themes | mvc | AdminController::GetEnabledFeatures | route table not found in source; template default assumed |
| `/Admin/GetTechnicalName/{id?}` | any | legacy | Orchard.DynamicForms | mvc | AdminController::GetTechnicalName | route table not found in source; template default assumed |
| `/Admin/Import/{id?}` | any | legacy | Orchard.ImportExport | mvc | AdminController::Import, AdminController::Import, AdminController::Import | route table not found in source; template default assumed; defined by more than one unit (Orchard.ImportExport, Orchard.MediaLibrary, Orchard.Taxonomies): a per |
| `/Admin/Import/{id?}` | POST | legacy | Orchard.ImportExport | mvc | AdminController::ImportPOST, AdminController::ImportPost | route table not found in source; template default assumed; defined by more than one unit (Orchard.ImportExport, Orchard.Taxonomies): a person decides which app  |
| `/Admin/ImportResult/{id?}` | any | legacy | Orchard.ImportExport | mvc | AdminController::ImportResult | route table not found in source; template default assumed |
| `/Admin/Index/{id?}` | any | legacy | Orchard.Core | mvc | AdminController::Index, AdminController::Index, AdminController::Index, AdminCon | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin/Index/{id?}` | POST | legacy | Orchard.Core | mvc | AdminController::Index, AdminController::Index, AdminController::IndexPOST, Admi | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin/IndexManaged/{id?}` | any | legacy | Orchard.Alias | mvc | AdminController::IndexManaged | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/IndexUnmanaged/{id?}` | any | legacy | Orchard.Alias | mvc | AdminController::IndexUnmanaged | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/Insert/{id?}` | POST | legacy | Orchard.Lists | mvc | AdminController::Insert | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/Item/{id?}` | any | legacy | Orchard.CustomForms | mvc | AdminController::Item | route table not found in source; template default assumed |
| `/Admin/List/{id?}` | any | legacy | Orchard.Core | mvc | AdminController::List, AdminController::List, AdminController::List, AdminContro | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin/List/{id?}` | POST | legacy | Orchard.Core | mvc | AdminController::ListFilterPOST, AdminController::ListPOST, AdminController::Fil | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin/ListParts/{id?}` | any | legacy | Orchard.ContentTypes | mvc | AdminController::ListParts | route table not found in source; template default assumed |
| `/Admin/MediaItem/{id?}` | any | legacy | Orchard.MediaLibrary | mvc | AdminController::MediaItem | route table not found in source; template default assumed |
| `/Admin/MediaItems/{id?}` | any | legacy | Orchard.MediaLibrary | mvc | AdminController::MediaItems | route table not found in source; template default assumed |
| `/Admin/Moderate/{id?}` | POST | legacy | Orchard.Users | mvc | AdminController::Moderate | route table not found in source; template default assumed |
| `/Admin/Move/{id?}` | any | legacy | Orchard.MediaProcessing | mvc | AdminController::Move, AdminController::Move | route table not found in source; template default assumed; defined by more than one unit (Orchard.MediaProcessing, Orchard.Rules): a person decides which app se |
| `/Admin/Preview/{id?}` | any | legacy | Orchard.MediaProcessing | mvc | AdminController::Preview, AdminController::Preview | route table not found in source; template default assumed; defined by more than one unit (Orchard.MediaProcessing, Orchard.Projections): a person decides which  |
| `/Admin/Preview/{id?}` | POST | legacy | Orchard.Themes | mvc | AdminController::ApplyPreview, AdminController::CancelPreview, AdminController:: | route table not found in source; template default assumed |
| `/Admin/Proxy/{id?}` | any | legacy | Orchard.ImageEditor | mvc | AdminController::Proxy | route table not found in source; template default assumed |
| `/Admin/Publish/{id?}` | POST | legacy | Orchard.Core | mvc | AdminController::Publish, AdminController::Publish | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/Purge/{id?}` | POST | legacy | Orchard.MediaProcessing | mvc | AdminController::Purge | route table not found in source; template default assumed |
| `/Admin/PurgeObsolete/{id?}` | POST | legacy | Orchard.MediaProcessing | mvc | AdminController::PurgeObsolete | route table not found in source; template default assumed |
| `/Admin/Rebuild/{id?}` | POST | legacy | Orchard.Indexing | mvc | AdminController::Rebuild | route table not found in source; template default assumed |
| `/Admin/RecentMediaItems/{id?}` | any | legacy | Orchard.MediaLibrary | mvc | AdminController::RecentMediaItems | route table not found in source; template default assumed |
| `/Admin/RecipeResult/{id?}` | any | legacy | Orchard.Recipes | mvc | AdminController::RecipeResult | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/Recipes/{id?}` | POST | legacy | Orchard.Recipes | mvc | AdminController::RecipesPOST | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/Remove/{id?}` | POST | legacy | Orchard.Core | mvc | AdminController::Remove, AdminController::Remove | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/Admin/RemoveFieldFrom/{id?}` | any | legacy | Orchard.ContentTypes | mvc | AdminController::RemoveFieldFrom, AdminController::RemoveFieldFromPOST | route table not found in source; template default assumed |
| `/Admin/RemovePartFrom/{id?}` | any | legacy | Orchard.ContentTypes | mvc | AdminController::RemovePartFrom, AdminController::RemovePartFromPOST | route table not found in source; template default assumed |
| `/Admin/RenderActivity/{id?}` | POST | legacy | Orchard.Workflows | mvc | AdminController::RenderActivity | route table not found in source; template default assumed |
| `/Admin/ReportHam/{id?}` | POST | legacy | Orchard.AntiSpam | mvc | AdminController::ReportHam | route table not found in source; template default assumed |
| `/Admin/ReportSpam/{id?}` | POST | legacy | Orchard.AntiSpam | mvc | AdminController::ReportSpam | route table not found in source; template default assumed |
| `/Admin/Reset/{id?}` | any | legacy | Orchard.MultiTenancy | mvc | AdminController::Reset, AdminController::ResetPost | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/SelectType/{id?}` | any | legacy | Orchard.Lists | mvc | AdminController::SelectType | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/SendChallengeEmail/{id?}` | POST | legacy | Orchard.Users | mvc | AdminController::SendChallengeEmail | route table not found in source; template default assumed |
| `/Admin/State/{id?}` | any | legacy | Orchard.Workflows | mvc | AdminController::State | route table not found in source; template default assumed |
| `/Admin/Tokens/{id?}` | any | legacy | Orchard.Tokens | mvc | AdminController::Tokens | route table not found in source; template default assumed |
| `/Admin/Translate/{id?}` | POST | legacy | Orchard.Localization | mvc | AdminController::Translate | route table not found in source; template default assumed |
| `/Admin/Unapprove/{id?}` | POST | legacy | Orchard.Comments | mvc | AdminController::Unapprove | route table not found in source; template default assumed |
| `/Admin/Unpublish/{id?}` | POST | legacy | Orchard.Core | mvc | AdminController::Unpublish, AdminController::Unpublish | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/Update/{id?}` | POST | legacy | Orchard.Indexing | mvc | AdminController::Update, AdminController::Update | route table not found in source; template default assumed; defined by more than one unit (Orchard.Indexing, Orchard.Themes): a person decides which app serves i |
| `/Admin/UpdatePositions/{id?}` | POST | legacy | Orchard.Lists | mvc | AdminController::UpdatePositions | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Admin/Upload/{id?}` | POST | legacy | Orchard.ImageEditor | mvc | AdminController::Upload | route table not found in source; template default assumed |
| `/AdminCultureSelector/ChangeCulture/{id?}` | any | legacy | Orchard.Localization | mvc | AdminCultureSelectorController::ChangeCulture | route table not found in source; template default assumed |
| `/AdminLocalizedTaxonomy/GetTaxonomy/{id?}` | any | legacy | Orchard.Taxonomies | mvc | AdminLocalizedTaxonomyController::GetTaxonomy | route table not found in source; template default assumed |
| `/Alternate/Create/{id?}` | any | legacy | Orchard.DesignerTools | mvc | AlternateController::Create | route table not found in source; template default assumed |
| `/api/Tags/{id?}` | GET | legacy | Orchard.Taxonomies | webapi | TagsController::Get | route table not found in source; template default assumed |
| `/api/WebSearchApi/{id?}` | GET | legacy | Orchard.MediaLibrary.WebSearch | webapi | WebSearchApiController::GetImages | route table not found in source; template default assumed |
| `/Binding` | any | legacy | Orchard.Projections | mvc | BindingController::Index | route table not found in source; template default assumed |
| `/Binding/Create/{id?}` | any | legacy | Orchard.Projections | mvc | BindingController::Create, BindingController::CreatePost | route table not found in source; template default assumed |
| `/Binding/Delete/{id?}` | POST | legacy | Orchard.Projections | mvc | BindingController::Delete | route table not found in source; template default assumed |
| `/Binding/Edit/{id?}` | any | legacy | Orchard.Projections | mvc | BindingController::Edit | route table not found in source; template default assumed |
| `/Binding/Index/{id?}` | any | legacy | Orchard.Projections | mvc | BindingController::Index | route table not found in source; template default assumed |
| `/Binding/Select/{id?}` | any | legacy | Orchard.Projections | mvc | BindingController::Select | route table not found in source; template default assumed |
| `/Blog/Item/{id?}` | any | legacy | Orchard.Blogs | mvc | BlogController::Item | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Blog/List/{id?}` | any | legacy | Orchard.Blogs | mvc | BlogController::List | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlogAdmin/Create/{id?}` | any | legacy | Orchard.Blogs | mvc | BlogAdminController::Create, BlogAdminController::CreatePOST | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlogAdmin/Edit/{id?}` | any | legacy | Orchard.Blogs | mvc | BlogAdminController::Edit, BlogAdminController::EditDeletePOST, BlogAdminControl | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlogAdmin/Item/{id?}` | any | legacy | Orchard.Blogs | mvc | BlogAdminController::Item | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlogAdmin/List/{id?}` | any | legacy | Orchard.Blogs | mvc | BlogAdminController::List | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlogAdmin/Remove/{id?}` | POST | legacy | Orchard.Blogs | mvc | BlogAdminController::Remove | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlogPost/ListByArchive/{id?}` | any | legacy | Orchard.Blogs | mvc | BlogPostController::ListByArchive | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlogPostAdmin/Create/{id?}` | any | legacy | Orchard.Blogs | mvc | BlogPostAdminController::Create, BlogPostAdminController::CreateAndPublishPOST,  | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlogPostAdmin/CreateWithoutBlog/{id?}` | any | legacy | Orchard.Blogs | mvc | BlogPostAdminController::CreateWithoutBlog | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlogPostAdmin/Delete/{id?}` | any | legacy | Orchard.Blogs | mvc | BlogPostAdminController::Delete | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlogPostAdmin/DiscardDraft/{id?}` | any | legacy | Orchard.Blogs | mvc | BlogPostAdminController::DiscardDraft | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlogPostAdmin/Edit/{id?}` | any | legacy | Orchard.Blogs | mvc | BlogPostAdminController::Edit, BlogPostAdminController::EditAndPublishPOST, Blog | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlogPostAdmin/EditPOST/{id?}` | any | legacy | Orchard.Blogs | mvc | BlogPostAdminController::EditPOST | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlogPostAdmin/Publish/{id?}` | any | legacy | Orchard.Blogs | mvc | BlogPostAdminController::Publish | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlogPostAdmin/Unpublish/{id?}` | any | legacy | Orchard.Blogs | mvc | BlogPostAdminController::Unpublish | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlogSearch` | any | legacy | Orchard.Search | mvc | BlogSearchController::Index | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlogSearch/Index/{id?}` | any | legacy | Orchard.Search | mvc | BlogSearchController::Index | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlueprintAdmin` | any | legacy | Orchard.Layouts | mvc | BlueprintAdminController::BulkDelete, BlueprintAdminController::Index | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlueprintAdmin/Browse/{id?}` | any | legacy | Orchard.Layouts | mvc | BlueprintAdminController::Browse | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlueprintAdmin/Create/{id?}` | any | legacy | Orchard.Layouts | mvc | BlueprintAdminController::Create | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlueprintAdmin/Delete/{id?}` | POST | legacy | Orchard.Layouts | mvc | BlueprintAdminController::Delete | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlueprintAdmin/Edit/{id?}` | any | legacy | Orchard.Layouts | mvc | BlueprintAdminController::Edit | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlueprintAdmin/Index/{id?}` | any | legacy | Orchard.Layouts | mvc | BlueprintAdminController::BulkDelete, BlueprintAdminController::Index | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/BlueprintAdmin/Properties/{id?}` | any | legacy | Orchard.Layouts | mvc | BlueprintAdminController::Properties | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/ClientStorage` | any | legacy | Orchard.MediaLibrary | mvc | ClientStorageController::Index | route table not found in source; template default assumed |
| `/ClientStorage/Index/{id?}` | any | legacy | Orchard.MediaLibrary | mvc | ClientStorageController::Index | route table not found in source; template default assumed |
| `/ClientStorage/Replace/{id?}` | POST | legacy | Orchard.MediaLibrary | mvc | ClientStorageController::Replace | route table not found in source; template default assumed |
| `/ClientStorage/Upload/{id?}` | POST | legacy | Orchard.MediaLibrary | mvc | ClientStorageController::Upload | route table not found in source; template default assumed |
| `/Comment/Approve/{id?}` | any | legacy | Orchard.Comments | mvc | CommentController::Approve | route table not found in source; template default assumed |
| `/Comment/Create/{id?}` | POST | legacy | Orchard.Comments | mvc | CommentController::Create | route table not found in source; template default assumed |
| `/Comment/Delete/{id?}` | any | legacy | Orchard.Comments | mvc | CommentController::Delete | route table not found in source; template default assumed |
| `/Comment/Moderate/{id?}` | any | legacy | Orchard.Comments | mvc | CommentController::Moderate | route table not found in source; template default assumed |
| `/Content/Detail/{id?}` | any | legacy | Orchard.AuditTrail | mvc | ContentController::Detail | route table not found in source; template default assumed |
| `/Content/Restore/{id?}` | POST | legacy | Orchard.AuditTrail | mvc | ContentController::Restore | route table not found in source; template default assumed |
| `/ContentPicker` | any | legacy | Orchard.Search | mvc | ContentPickerController::Index, ContentPickerController::Index | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/ContentPicker` | POST | legacy | Upgrade | mvc | ContentPickerController::IndexPOST | route table not found in source; template default assumed |
| `/ContentPicker/Index/{id?}` | any | legacy | Orchard.Search | mvc | ContentPickerController::Index, ContentPickerController::Index | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ; defined by more  |
| `/ContentPicker/Index/{id?}` | POST | legacy | Upgrade | mvc | ContentPickerController::IndexPOST | route table not found in source; template default assumed |
| `/Dashboard/Display/{id?}` | any | legacy | Orchard.Dashboards | mvc | DashboardController::Display | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Dashboard/Edit/{id?}` | any | legacy | Orchard.Dashboards | mvc | DashboardController::Edit, DashboardController::Publish, DashboardController::Sa | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Element/Edit/{id?}` | any | legacy | Orchard.Layouts | mvc | ElementController::Edit | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Element/Update/{id?}` | POST | legacy | Orchard.Layouts | mvc | ElementController::Update | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/EmailAdmin/TestSettings/{id?}` | POST | legacy | Orchard.Email | mvc | EmailAdminController::TestSettings | route table not found in source; template default assumed |
| `/Error/NotFound/{id?}` | any | legacy | Orchard.Core | mvc | ErrorController::NotFound | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Event/Add/{id?}` | any | legacy | Orchard.Rules | mvc | EventController::Add | route table not found in source; template default assumed |
| `/Event/Delete/{id?}` | any | legacy | Orchard.Rules | mvc | EventController::Delete | route table not found in source; template default assumed |
| `/Event/Edit/{id?}` | any | legacy | Orchard.Rules | mvc | EventController::Edit, EventController::EditPost | route table not found in source; template default assumed |
| `/Feed` | any | legacy | Orchard.Core | mvc | FeedController::Index | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Feed/Index/{id?}` | any | legacy | Orchard.Core | mvc | FeedController::Index | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Field` | any | legacy | Upgrade | mvc | FieldController::Index, FieldController::IndexPOST | route table not found in source; template default assumed |
| `/Field/Index/{id?}` | any | legacy | Upgrade | mvc | FieldController::Index, FieldController::IndexPOST | route table not found in source; template default assumed |
| `/Filter/Add/{id?}` | any | legacy | Orchard.MediaProcessing | mvc | FilterController::Add, FilterController::Add | route table not found in source; template default assumed; defined by more than one unit (Orchard.MediaProcessing, Orchard.Projections): a person decides which  |
| `/Filter/AddGroup/{id?}` | any | legacy | Orchard.Projections | mvc | FilterController::AddGroup | route table not found in source; template default assumed |
| `/Filter/Delete/{id?}` | any | legacy | Orchard.MediaProcessing | mvc | FilterController::Delete, FilterController::Delete | route table not found in source; template default assumed; defined by more than one unit (Orchard.MediaProcessing, Orchard.Projections): a person decides which  |
| `/Filter/DeleteGroup/{id?}` | POST | legacy | Orchard.Projections | mvc | FilterController::DeleteGroup | route table not found in source; template default assumed |
| `/Filter/Edit/{id?}` | any | legacy | Orchard.MediaProcessing | mvc | FilterController::Edit, FilterController::Edit | route table not found in source; template default assumed; defined by more than one unit (Orchard.MediaProcessing, Orchard.Projections): a person decides which  |
| `/Filter/Edit/{id?}` | POST | legacy | Orchard.MediaProcessing | mvc | FilterController::EditPost, FilterController::EditPost | route table not found in source; template default assumed; defined by more than one unit (Orchard.MediaProcessing, Orchard.Projections): a person decides which  |
| `/Folder/Create/{id?}` | any | legacy | Orchard.MediaLibrary | mvc | FolderController::Create | route table not found in source; template default assumed |
| `/Folder/Edit/{id?}` | any | legacy | Orchard.MediaLibrary | mvc | FolderController::Delete, FolderController::Edit | route table not found in source; template default assumed |
| `/Folder/Move/{id?}` | POST | legacy | Orchard.MediaLibrary | mvc | FolderController::Move | route table not found in source; template default assumed |
| `/Form/Submit/{id?}` | POST | legacy | Orchard.DynamicForms | mvc | FormController::Submit | route table not found in source; template default assumed |
| `/Gallery/AddSource/{id?}` | any | legacy | Orchard.Packaging | mvc | GalleryController::AddSource | route table not found in source; template default assumed |
| `/Gallery/Modules/{id?}` | any | legacy | Orchard.Packaging | mvc | GalleryController::Modules | route table not found in source; template default assumed |
| `/Gallery/Remove/{id?}` | POST | legacy | Orchard.Packaging | mvc | GalleryController::Remove | route table not found in source; template default assumed |
| `/Gallery/Sources/{id?}` | any | legacy | Orchard.Packaging | mvc | GalleryController::Sources | route table not found in source; template default assumed |
| `/Gallery/Themes/{id?}` | any | legacy | Orchard.Packaging | mvc | GalleryController::Themes | route table not found in source; template default assumed |
| `/GalleryUpdates/ModulesUpdates/{id?}` | any | legacy | Orchard.Packaging | mvc | GalleryUpdatesController::ModulesUpdates | route table not found in source; template default assumed |
| `/GalleryUpdates/ReloadUpdates/{id?}` | any | legacy | Orchard.Packaging | mvc | GalleryUpdatesController::ReloadUpdates | route table not found in source; template default assumed |
| `/GalleryUpdates/ThemesUpdates/{id?}` | any | legacy | Orchard.Packaging | mvc | GalleryUpdatesController::ThemesUpdates | route table not found in source; template default assumed |
| `/Home` | any | legacy | Orchard.Tags | mvc | HomeController::Index | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Home` | POST | legacy | Orchard.Core | mvc | HomeController::ServiceEndpoint | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Home/Index/{id?}` | any | legacy | Orchard.Tags | mvc | HomeController::Index | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Home/Index/{id?}` | POST | legacy | Orchard.Core | mvc | HomeController::ServiceEndpoint | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Home/Search/{id?}` | any | legacy | Orchard.Tags | mvc | HomeController::Search | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Infoset` | any | legacy | Upgrade | mvc | InfosetController::Index, InfosetController::IndexPost | route table not found in source; template default assumed |
| `/Infoset/FixContentItemVersionPart/{id?}` | POST | legacy | Upgrade | mvc | InfosetController::FixContentItemVersionPart | route table not found in source; template default assumed |
| `/Infoset/Index/{id?}` | any | legacy | Upgrade | mvc | InfosetController::Index, InfosetController::IndexPost | route table not found in source; template default assumed |
| `/Infoset/MigrateBody/{id?}` | POST | legacy | Upgrade | mvc | InfosetController::MigrateBody | route table not found in source; template default assumed |
| `/Infoset/MigrateContentMenuItemPart/{id?}` | POST | legacy | Upgrade | mvc | InfosetController::MigrateContentMenuItemPart | route table not found in source; template default assumed |
| `/Infoset/MigrateContentPermissionsPart/{id?}` | POST | legacy | Upgrade | mvc | InfosetController::MigrateContentPermissionsPart | route table not found in source; template default assumed |
| `/Infoset/MigrateLayerPart/{id?}` | POST | legacy | Upgrade | mvc | InfosetController::MigrateLayerPart | route table not found in source; template default assumed |
| `/Infoset/MigrateMedia/{id?}` | POST | legacy | Upgrade | mvc | InfosetController::MigrateMedia | route table not found in source; template default assumed |
| `/Infoset/MigrateMenuItemPart/{id?}` | POST | legacy | Upgrade | mvc | InfosetController::MigrateMenuItemPart | route table not found in source; template default assumed |
| `/Infoset/MigrateMenuWidgetPart/{id?}` | POST | legacy | Upgrade | mvc | InfosetController::MigrateMenuWidgetPart | route table not found in source; template default assumed |
| `/Infoset/MigrateShapeMenuItemPart/{id?}` | POST | legacy | Upgrade | mvc | InfosetController::MigrateShapeMenuItemPart | route table not found in source; template default assumed |
| `/Infoset/MigrateTagsPart/{id?}` | POST | legacy | Upgrade | mvc | InfosetController::MigrateTagsPart | route table not found in source; template default assumed |
| `/Infoset/MigrateWidgetPart/{id?}` | POST | legacy | Upgrade | mvc | InfosetController::MigrateWidgetPart | route table not found in source; template default assumed |
| `/Item/Create/{id?}` | any | legacy | Orchard.CustomForms | mvc | ItemController::Create, ItemController::CreateAndPublishPOST, ItemController::Cr | route table not found in source; template default assumed |
| `/Item/Display/{id?}` | any | legacy | Orchard.Core | mvc | ItemController::Display | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Item/Preview/{id?}` | any | legacy | Orchard.Core | mvc | ItemController::Preview | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Layout/Add/{id?}` | any | legacy | Orchard.Projections | mvc | LayoutController::Add | route table not found in source; template default assumed |
| `/Layout/ApplyTemplate/{id?}` | POST | legacy | Orchard.Layouts | mvc | LayoutController::ApplyTemplate | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Layout/Create/{id?}` | any | legacy | Orchard.Projections | mvc | LayoutController::Create, LayoutController::CreatePost | route table not found in source; template default assumed |
| `/Layout/Delete/{id?}` | POST | legacy | Orchard.Projections | mvc | LayoutController::Delete | route table not found in source; template default assumed |
| `/Layout/Edit/{id?}` | any | legacy | Orchard.Projections | mvc | LayoutController::Edit, LayoutController::EditPost | route table not found in source; template default assumed |
| `/LiveWriter/Manifest/{id?}` | any | legacy | Orchard.Core | mvc | LiveWriterController::Manifest | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/LocalizedMedia/MediaItems/{id?}` | any | legacy | Orchard.MediaLibrary | mvc | LocalizedMediaController::MediaItems | route table not found in source; template default assumed |
| `/LocalizedTaxonomy/GetTaxonomy/{id?}` | any | legacy | Orchard.Taxonomies | mvc | LocalizedTaxonomyController::GetTaxonomy | route table not found in source; template default assumed |
| `/Media` | any | legacy | Upgrade | mvc | MediaController::Index | route table not found in source; template default assumed |
| `/Media/ImportMedia/{id?}` | POST | legacy | Upgrade | mvc | MediaController::ImportMedia | route table not found in source; template default assumed |
| `/Media/Index/{id?}` | any | legacy | Upgrade | mvc | MediaController::Index | route table not found in source; template default assumed |
| `/Media/MediaItems/{id?}` | any | legacy | Orchard.Search | mvc | MediaController::MediaItems | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Media/MediaPicker/{id?}` | POST | legacy | Upgrade | mvc | MediaController::MediaPicker | route table not found in source; template default assumed |
| `/Menu` | any | legacy | Upgrade | mvc | MenuController::Index, MenuController::IndexPOST | route table not found in source; template default assumed |
| `/Menu/Index/{id?}` | any | legacy | Upgrade | mvc | MenuController::Index, MenuController::IndexPOST | route table not found in source; template default assumed |
| `/Messaging` | any | legacy | Upgrade | mvc | MessagingController::Index, MessagingController::IndexPOST | route table not found in source; template default assumed |
| `/Messaging/Index/{id?}` | any | legacy | Upgrade | mvc | MessagingController::Index, MessagingController::IndexPOST | route table not found in source; template default assumed |
| `/OEmbed` | any | legacy | Orchard.MediaLibrary | mvc | OEmbedController::Index, OEmbedController::IndexPOST | route table not found in source; template default assumed |
| `/OEmbed/Import/{id?}` | POST | legacy | Orchard.MediaLibrary | mvc | OEmbedController::Import | route table not found in source; template default assumed |
| `/OEmbed/Index/{id?}` | any | legacy | Orchard.MediaLibrary | mvc | OEmbedController::Index, OEmbedController::IndexPOST | route table not found in source; template default assumed |
| `/OEmbed/Replace/{id?}` | POST | legacy | Orchard.MediaLibrary | mvc | OEmbedController::Replace | route table not found in source; template default assumed |
| `/PackagingServices/AddModule/{id?}` | any | legacy | Orchard.Packaging | mvc | PackagingServicesController::AddModule | route table not found in source; template default assumed |
| `/PackagingServices/AddTheme/{id?}` | any | legacy | Orchard.Packaging | mvc | PackagingServicesController::AddTheme | route table not found in source; template default assumed |
| `/PackagingServices/InstallGallery/{id?}` | any | legacy | Orchard.Packaging | mvc | PackagingServicesController::InstallGallery | route table not found in source; template default assumed |
| `/PackagingServices/InstallLocally/{id?}` | any | legacy | Orchard.Packaging | mvc | PackagingServicesController::InstallLocally | route table not found in source; template default assumed |
| `/PackagingServices/InstallPackageDetails/{id?}` | POST | legacy | Orchard.Packaging | mvc | PackagingServicesController::InstallPackageDetailsPOST | route table not found in source; template default assumed |
| `/PackagingServices/UninstallModule/{id?}` | POST | legacy | Orchard.Packaging | mvc | PackagingServicesController::UninstallModulePost | route table not found in source; template default assumed |
| `/PackagingServices/UninstallTheme/{id?}` | POST | legacy | Orchard.Packaging | mvc | PackagingServicesController::UninstallThemePost | route table not found in source; template default assumed |
| `/Preview` | any | legacy | Orchard.ContentPreview | mvc | PreviewController::Index | route table not found in source; template default assumed |
| `/Preview/Index/{id?}` | any | legacy | Orchard.ContentPreview | mvc | PreviewController::Index | route table not found in source; template default assumed |
| `/Preview/Render/{id?}` | POST | legacy | Orchard.ContentPreview | mvc | PreviewController::Render | route table not found in source; template default assumed |
| `/Projections` | any | legacy | Upgrade | mvc | ProjectionsController::Index | route table not found in source; template default assumed |
| `/Projections/Index/{id?}` | any | legacy | Upgrade | mvc | ProjectionsController::Index | route table not found in source; template default assumed |
| `/Projections/MigrateLatestValue/{id?}` | POST | legacy | Upgrade | mvc | ProjectionsController::MigrateLatestValue | route table not found in source; template default assumed |
| `/Property/Add/{id?}` | any | legacy | Orchard.Projections | mvc | PropertyController::Add | route table not found in source; template default assumed |
| `/Property/Delete/{id?}` | POST | legacy | Orchard.Projections | mvc | PropertyController::Delete | route table not found in source; template default assumed |
| `/Property/Edit/{id?}` | any | legacy | Orchard.Projections | mvc | PropertyController::Edit, PropertyController::EditPost | route table not found in source; template default assumed |
| `/Property/Move/{id?}` | any | legacy | Orchard.Projections | mvc | PropertyController::Move | route table not found in source; template default assumed |
| `/RecycleBin` | any | legacy | Orchard.AuditTrail | mvc | RecycleBinController::ExecuteAction, RecycleBinController::Index | route table not found in source; template default assumed |
| `/RecycleBin/Index/{id?}` | any | legacy | Orchard.AuditTrail | mvc | RecycleBinController::ExecuteAction, RecycleBinController::Index | route table not found in source; template default assumed |
| `/RecycleBin/Restore/{id?}` | POST | legacy | Orchard.AuditTrail | mvc | RecycleBinController::Restore | route table not found in source; template default assumed |
| `/RemoteBlogPublishing/Rsd/{id?}` | any | legacy | Orchard.Blogs | mvc | RemoteBlogPublishingController::Rsd | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Route` | any | legacy | Upgrade | mvc | RouteController::Index, RouteController::IndexPOST | route table not found in source; template default assumed |
| `/Route/Index/{id?}` | any | legacy | Upgrade | mvc | RouteController::Index, RouteController::IndexPOST | route table not found in source; template default assumed |
| `/Search` | any | legacy | Orchard.Search | mvc | SearchController::Index | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Search/Index/{id?}` | any | legacy | Orchard.Search | mvc | SearchController::Index | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Setup` | any | legacy | Orchard.Setup | mvc | SetupController::Index, SetupController::IndexPOST | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Setup/Index/{id?}` | any | legacy | Orchard.Setup | mvc | SetupController::Index, SetupController::IndexPOST | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/ShapeTracing/ActivateTracing/{id?}` | POST | legacy | Orchard.DesignerTools | mvc | ShapeTracingController::ActivateTracing | route table not found in source; template default assumed |
| `/ShapeTracing/DeactivateTracing/{id?}` | POST | legacy | Orchard.DesignerTools | mvc | ShapeTracingController::DeactivateTracing | route table not found in source; template default assumed |
| `/Signal/Trigger/{id?}` | any | legacy | Orchard.Workflows | mvc | SignalController::Trigger | route table not found in source; template default assumed |
| `/SortCriterion/Add/{id?}` | any | legacy | Orchard.Projections | mvc | SortCriterionController::Add | route table not found in source; template default assumed |
| `/SortCriterion/Delete/{id?}` | POST | legacy | Orchard.Projections | mvc | SortCriterionController::Delete | route table not found in source; template default assumed |
| `/SortCriterion/Edit/{id?}` | any | legacy | Orchard.Projections | mvc | SortCriterionController::Edit, SortCriterionController::EditPost | route table not found in source; template default assumed |
| `/SortCriterion/Move/{id?}` | any | legacy | Orchard.Projections | mvc | SortCriterionController::Move | route table not found in source; template default assumed |
| `/Statistics` | any | legacy | Orchard.OutputCache | mvc | StatisticsController::Index | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Statistics/Evict/{id?}` | any | legacy | Orchard.OutputCache | mvc | StatisticsController::Evict | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Statistics/EvictAll/{id?}` | POST | legacy | Orchard.OutputCache | mvc | StatisticsController::EvictAll | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/Statistics/Index/{id?}` | any | legacy | Orchard.OutputCache | mvc | StatisticsController::Index | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/SubmissionAdmin` | any | legacy | Orchard.DynamicForms | mvc | SubmissionAdminController::BulkDelete, SubmissionAdminController::Index | route table not found in source; template default assumed |
| `/SubmissionAdmin/Delete/{id?}` | any | legacy | Orchard.DynamicForms | mvc | SubmissionAdminController::Delete | route table not found in source; template default assumed |
| `/SubmissionAdmin/Details/{id?}` | any | legacy | Orchard.DynamicForms | mvc | SubmissionAdminController::Details | route table not found in source; template default assumed |
| `/SubmissionAdmin/Export/{id?}` | any | legacy | Orchard.DynamicForms | mvc | SubmissionAdminController::Export | route table not found in source; template default assumed |
| `/SubmissionAdmin/Index/{id?}` | any | legacy | Orchard.DynamicForms | mvc | SubmissionAdminController::BulkDelete, SubmissionAdminController::Index | route table not found in source; template default assumed |
| `/Taxonomy` | any | legacy | Upgrade | mvc | TaxonomyController::Index, TaxonomyController::IndexPOST | route table not found in source; template default assumed |
| `/Taxonomy/Index/{id?}` | any | legacy | Upgrade | mvc | TaxonomyController::Index, TaxonomyController::IndexPOST | route table not found in source; template default assumed |
| `/Taxonomy/Index110/{id?}` | any | legacy | Upgrade | mvc | TaxonomyController::Index110 | route table not found in source; template default assumed |
| `/Taxonomy/MigrateTerms/{id?}` | POST | legacy | Upgrade | mvc | TaxonomyController::MigrateTerms | route table not found in source; template default assumed |
| `/Template/Get/{id?}` | any | legacy | Orchard.Layouts | mvc | TemplateController::Get | route table not found in source; template default assumed; unit also builds routes in code (IRouteProvider / new Route): these URLs may differ |
| `/TermAdmin` | any | legacy | Orchard.Taxonomies | mvc | TermAdminController::Index | route table not found in source; template default assumed |
| `/TermAdmin/Create/{id?}` | any | legacy | Orchard.Taxonomies | mvc | TermAdminController::Create, TermAdminController::CreatePost | route table not found in source; template default assumed |
| `/TermAdmin/Edit/{id?}` | any | legacy | Orchard.Taxonomies | mvc | TermAdminController::Edit, TermAdminController::EditPost | route table not found in source; template default assumed |
| `/TermAdmin/Index/{id?}` | any | legacy | Orchard.Taxonomies | mvc | TermAdminController::Index | route table not found in source; template default assumed |
| `/TermAdmin/MoveTerm/{id?}` | any | legacy | Orchard.Taxonomies | mvc | TermAdminController::MoveTerm | route table not found in source; template default assumed |
| `/TermAdmin/RenderTermSelect/{id?}` | any | legacy | Orchard.Taxonomies | mvc | TermAdminController::RenderTermSelect | route table not found in source; template default assumed |
| `/TermAdmin/SelectTerm/{id?}` | any | legacy | Orchard.Taxonomies | mvc | TermAdminController::SelectTerm | route table not found in source; template default assumed |
| `/TransliterationAdmin` | any | legacy | Orchard.Localization | mvc | TransliterationAdminController::Index | route table not found in source; template default assumed |
| `/TransliterationAdmin/Create/{id?}` | any | legacy | Orchard.Localization | mvc | TransliterationAdminController::Create, TransliterationAdminController::CreatePo | route table not found in source; template default assumed |
| `/TransliterationAdmin/Edit/{id?}` | any | legacy | Orchard.Localization | mvc | TransliterationAdminController::Edit, TransliterationAdminController::EditPost | route table not found in source; template default assumed |
| `/TransliterationAdmin/Index/{id?}` | any | legacy | Orchard.Localization | mvc | TransliterationAdminController::Index | route table not found in source; template default assumed |
| `/TransliterationAdmin/Remove/{id?}` | any | legacy | Orchard.Localization | mvc | TransliterationAdminController::Remove | route table not found in source; template default assumed |
| `/UserCultureSelector/ChangeCulture/{id?}` | any | legacy | Orchard.Localization | mvc | UserCultureSelectorController::ChangeCulture | route table not found in source; template default assumed |
| `/WebSearch` | any | legacy | Orchard.MediaLibrary.WebSearch | mvc | WebSearchController::Index | route table not found in source; template default assumed |
| `/WebSearch/Import/{id?}` | POST | legacy | Orchard.MediaLibrary.WebSearch | mvc | WebSearchController::Import | route table not found in source; template default assumed |
| `/WebSearch/Index/{id?}` | any | legacy | Orchard.MediaLibrary.WebSearch | mvc | WebSearchController::Index | route table not found in source; template default assumed |
| `/WebSearch/Replace/{id?}` | POST | legacy | Orchard.MediaLibrary.WebSearch | mvc | WebSearchController::Replace | route table not found in source; template default assumed |

Notes:

- Orchard.Core: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Core: 5 file(s) build routes in code (e.g. src/Orchard.Web/Core/Common/Routes.cs:8, src/Orchard.Web/Core/Dashboard/Routes.cs:8, src/Orchard.Web/Core/Feeds/Rss/Routes.cs:8); those URLs are not extracted and the unit's conventional routes are flagged (a person maps them)
- Orchard.Alias: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Alias: 3 file(s) build routes in code (e.g. src/Orchard.Web/Modules/Orchard.Alias/Implementation/DefaultAliasService.cs:17, src/Orchard.Web/Modules/Orchard.Alias/Implementation/Utils.cs:17, src/Orchard.Web/Modules/Orchard.Alias/Routes.cs:11); those URLs are not extracted and the unit's conventional routes are flagged (a person maps them)
- Orchard.AntiSpam: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.AuditTrail: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Blogs: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Blogs: 1 file(s) build routes in code (e.g. src/Orchard.Web/Modules/Orchard.Blogs/Routes.cs:9); those URLs are not extracted and the unit's conventional routes are flagged (a person maps them)
- Orchard.Comments: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.ContentPicker: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.ContentPreview: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.ContentTypes: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.CustomForms: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Dashboards: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Dashboards: 1 file(s) build routes in code (e.g. src/Orchard.Web/Modules/Orchard.Dashboards/Routes.cs:8); those URLs are not extracted and the unit's conventional routes are flagged (a person maps them)
- Orchard.DesignerTools: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.DynamicForms: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Email: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.ImageEditor: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.ImportExport: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Indexing: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.JobsQueue: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Layouts: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Layouts: 1 file(s) build routes in code (e.g. src/Orchard.Web/Modules/Orchard.Layouts/Routes.cs:8); those URLs are not extracted and the unit's conventional routes are flagged (a person maps them)
- Orchard.Lists: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Lists: 1 file(s) build routes in code (e.g. src/Orchard.Web/Modules/Orchard.Lists/Routes.cs:8); those URLs are not extracted and the unit's conventional routes are flagged (a person maps them)
- Orchard.Localization: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Media: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.MediaLibrary.WebSearch: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.MediaLibrary.WebSearch: no MapHttpRoute found; assumed the Web API template default api/{controller}/{id} - a person confirms
- Orchard.MediaLibrary: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.MediaPicker: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.MediaProcessing: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Modules: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.MultiTenancy: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.MultiTenancy: 1 file(s) build routes in code (e.g. src/Orchard.Web/Modules/Orchard.MultiTenancy/Routes.cs:8); those URLs are not extracted and the unit's conventional routes are flagged (a person maps them)
- Orchard.OpenId: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.OpenId: 1 file(s) build routes in code (e.g. src/Orchard.Web/Modules/Orchard.OpenId/Routes/OpenId.cs:10); those URLs are not extracted and the unit's conventional routes are flagged (a person maps them)
- Orchard.OutputCache: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.OutputCache: 1 file(s) build routes in code (e.g. src/Orchard.Web/Modules/Orchard.OutputCache/Controllers/AdminController.cs:21); those URLs are not extracted and the unit's conventional routes are flagged (a person maps them)
- Orchard.Packaging: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Projections: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Recipes: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Recipes: 1 file(s) build routes in code (e.g. src/Orchard.Web/Modules/Orchard.Recipes/Routes.cs:8); those URLs are not extracted and the unit's conventional routes are flagged (a person maps them)
- Orchard.Roles: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Rules: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Search: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Search: 1 file(s) build routes in code (e.g. src/Orchard.Web/Modules/Orchard.Search/Routes.cs:8); those URLs are not extracted and the unit's conventional routes are flagged (a person maps them)
- Orchard.Setup: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Setup: 1 file(s) build routes in code (e.g. src/Orchard.Web/Modules/Orchard.Setup/Routes.cs:8); those URLs are not extracted and the unit's conventional routes are flagged (a person maps them)
- Orchard.Tags: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Tags: 1 file(s) build routes in code (e.g. src/Orchard.Web/Modules/Orchard.Tags/Routes.cs:8); those URLs are not extracted and the unit's conventional routes are flagged (a person maps them)
- Orchard.Taxonomies: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Taxonomies: no MapHttpRoute found; assumed the Web API template default api/{controller}/{id} - a person confirms
- Orchard.Templates: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Themes: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Tokens: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Users: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Warmup: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Widgets: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Orchard.Workflows: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
- Upgrade: no MapRoute found; assumed the MVC template default {controller}/{action}/{id} (Home/Index) - a person confirms
