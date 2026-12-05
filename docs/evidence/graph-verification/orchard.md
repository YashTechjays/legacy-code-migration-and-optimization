# Graph verification: orchard

Generated 2026-12-05T20:36:17+00:00. Command: `lma verify-graph real-targets/orchard`.

## Compiler check: orchard (commit `5953441c0b9e`)

CALLS edges re-resolved by Roslyn with one compilation per project and real references (.NET Framework 4.8 reference assemblies, restored NuGet DLLs, project references). Same compiler as the graph build, better inputs.

| Checked | Confirmed | Contradicted | Unverifiable | Confirmed share |
|---:|---:|---:|---:|---:|
| 17953 | 17885 | 52 | 16 | 99.6% |

In-source calls the compiler finds that the graph lacks: 1201 (plus 2853 whose caller or callee has no Function node). UNRESOLVED edges: 10, of which the compiler resolves 0 (candidates only; the graph is not changed).

Not checked by a compiler (structure or SQL/route facts): CONTAINS 25333, DEPENDS_ON 2165, EXPOSES 537, READS 9, WRITES 7.

Unverifiable, by reason:

- the call does not bind: 16

Contradicted edges (52; first 30):

| Caller | Graph callee | Call site | Compiler says |
|---|---|---|---|
| `NHibernate.Linq.Util.CriteriaUtil::Add` | `NHibernate.Linq.Util.CriteriaUtil::Add` | src/Libraries/NHibernate/NHibernate.Linq/Util/CriteriaUtil.cs:L42 | resolves to external NHibernate.ICriteria::Add |
| `NHibernate.Linq.Visitors.WhereArgumentsVisitor::VisitTypeIs` | `NHibernate.Linq.Util.CriteriaUtil::Add` | src/Libraries/NHibernate/NHibernate.Linq/Visitors/WhereArgumentsVisitor.cs:L148 | resolves to external NHibernate.ICriteria::Add |
| `Orchard.Caching.Services.DefaultCacheStorageProvider.TenantCacheClearMonitor::Dispose` | `Orchard.Caching.Services.DefaultCacheStorageProvider.TenantCacheClearMonitor::Dispose` | src/Orchard.Web/Modules/Orchard.Caching/Services/DefaultCacheStorageProvider.cs:L81 | resolves to external System.Runtime.Caching.ChangeMonitor::Dispose |
| `Orchard.Comments.Shapes::CommentSummaryLinks` | `Orchard.Mvc.Html.LinkExtensions::ActionLink` | src/Orchard.Web/Modules/Orchard.Comments/Shapes.cs:L36 | resolves to external System.Web.Mvc.Html.LinkExtensions::ActionLink |
| `Orchard.ContentManagement.DefaultContentManager::AcquireContentTypeRecord` | `Orchard.Caching.ICacheManager::Get` | src/Orchard/ContentManagement/DefaultContentManager.cs:L969 | resolves to Orchard.Caching.CacheManagerExtensions::Get |
| `Orchard.ContentManagement.DefaultContentQuery::GetContentTypeRecordId` | `Orchard.Caching.ICacheManager::Get` | src/Orchard/ContentManagement/DefaultContentQuery.cs:L101 | resolves to Orchard.Caching.CacheManagerExtensions::Get |
| `Orchard.ContentManagement.Drivers.ContentPartDriver::ImportInfoset` | `Orchard.ContentManagement.ContentPart::Store` | src/Orchard/ContentManagement/Drivers/ContentPartDriver.cs:L192 | resolves to Orchard.ContentManagement.InfosetHelper::Store |
| `Orchard.ContentManagement.InfosetHelper::Retrieve` | `Orchard.ContentManagement.ContentPart::Retrieve` | src/Orchard/ContentManagement/InfosetHelper.cs:L59 | resolves to Orchard.ContentManagement.InfosetHelper::Retrieve |
| `Orchard.ContentPermissions.Services.DynamicPermissions::GetPermissions` | `Orchard.ContentManagement.IContentManager::Query` | src/Orchard.Web/Modules/Orchard.ContentPermissions/Services/DynamicPermissions.cs:L63 | resolves to Orchard.ContentManagement.IContentQuery::List |
| `Orchard.ContentPicker.Controllers.AdminController::Index` | `Orchard.ContentManagement.IContentManager::Query` | src/Orchard.Web/Modules/Orchard.ContentPicker/Controllers/AdminController.cs:L122 | resolves to Orchard.ContentManagement.ContentQueryExtensions::Query |
| `Orchard.ContentTypes.Services.StereotypeService::GetStereotypes` | `Orchard.Caching.ICacheManager::Get` | src/Orchard.Web/Modules/Orchard.ContentTypes/Services/StereotypeService.cs:L30 | resolves to Orchard.Caching.CacheManagerExtensions::Get |
| `Orchard.Core.Contents.Controllers.AdminController::List` | `Orchard.ContentManagement.IContentManager::Query` | src/Orchard.Web/Core/Contents/Controllers/AdminController.cs:L85 | resolves to Orchard.ContentManagement.ContentQueryExtensions::Query |
| `Orchard.Core.Feeds.Services.FeedFilter::OnResultExecuting` | `Orchard.IWorkContextAccessor::GetContext` | src/Orchard.Web/Core/Feeds/Services/FeedFilter.cs:L30 | resolves to Orchard.WorkContextExtensions::GetContext |
| `Orchard.Core.Settings.Descriptor.ShellDescriptorManager::GetDescriptorRecord` | `Orchard.Caching.ICacheManager::Get` | src/Orchard.Web/Core/Settings/Descriptor/ShellDescriptorManager.cs:L87 | resolves to Orchard.Caching.CacheManagerExtensions::Get |
| `Orchard.Core.Settings.Services.SiteService::GetSiteSettings` | `Orchard.Caching.ICacheManager::Get` | src/Orchard.Web/Core/Settings/Services/SiteService.cs:L24 | resolves to Orchard.Caching.CacheManagerExtensions::Get |
| `Orchard.DisplayManagement.Descriptors.DefaultShapeTableManager::GetShapeTable` | `Orchard.Caching.ICacheManager::Get` | src/Orchard/DisplayManagement/Descriptors/DefaultShapeTableManager.cs:L55 | resolves to Orchard.Caching.CacheManagerExtensions::Get |
| `Orchard.DisplayManagement.Descriptors.ShapeAttributeStrategy.ShapeAttributeBindingStrategy::PerformInvoke` | `Orchard.Mvc.Spooling.HtmlStringWriter::Write` | src/Orchard/DisplayManagement/Descriptors/ShapeAttributeStrategy/ShapeAttributeBindingStrategy.cs:L76 | resolves to external System.IO.TextWriter::Write |
| `Orchard.DisplayManagement.Descriptors.ShapeTemplateStrategy.ShapeTemplateBindingStrategy::Discover` | `Orchard.Caching.ICacheManager::Get` | src/Orchard/DisplayManagement/Descriptors/ShapeTemplateStrategy/ShapeTemplateBindingStrategy.cs:L87 | resolves to Orchard.Caching.CacheManagerExtensions::Get |
| `Orchard.Email.Handlers.SmtpSettingsPartHandler::LazyLoadHandlers` | `Orchard.ContentManagement.ContentPart::Retrieve` | src/Orchard.Web/Modules/Orchard.Email/Handlers/SmtpSettingsPartHandler.cs:L44 | resolves to Orchard.ContentManagement.InfosetHelper::Retrieve |
| `Orchard.Email.Handlers.SmtpSettingsPartHandler::LazyLoadHandlers` | `Orchard.ContentManagement.ContentPart::Store` | src/Orchard.Web/Modules/Orchard.Email/Handlers/SmtpSettingsPartHandler.cs:L57 | resolves to Orchard.ContentManagement.InfosetHelper::Store |
| `Orchard.Environment.Extensions.ExtensionManager::AvailableExtensions` | `Orchard.Caching.ICacheManager::Get` | src/Orchard/Environment/Extensions/ExtensionManager.cs:L63 | resolves to Orchard.Caching.CacheManagerExtensions::Get |
| `Orchard.Environment.Extensions.ExtensionManager::AvailableFeatures` | `Orchard.Caching.ICacheManager::Get` | src/Orchard/Environment/Extensions/ExtensionManager.cs:L72 | resolves to Orchard.Caching.CacheManagerExtensions::Get |
| `Orchard.Environment.Extensions.ExtensionManager::LoadFeatures` | `Orchard.Caching.ICacheManager::Get` | src/Orchard/Environment/Extensions/ExtensionManager.cs:L129 | resolves to Orchard.Caching.CacheManagerExtensions::Get |
| `Orchard.Environment.OrchardFrameworkAssemblyNameResolver::Resolve` | `Orchard.Caching.ICacheManager::Get` | src/Orchard/Environment/IAssemblyNameResolver.cs:L47 | resolves to Orchard.Caching.CacheManagerExtensions::Get |
| `Orchard.FileSystems.Dependencies.DefaultExtensionDependenciesManager::LoadDescriptors` | `Orchard.Caching.ICacheManager::Get` | src/Orchard/FileSystems/Dependencies/DefaultExtensionDependenciesManager.cs:L76 | resolves to Orchard.Caching.CacheManagerExtensions::Get |
| `Orchard.Glimpse.AlternateImplementation.GlimpseDisplayManager::Execute` | `Orchard.IWorkContextAccessor::GetContext` | src/Orchard.Web/Modules/Orchard.Glimpse/AlternateImplementation/GlimpseDisplayManager.cs:L74 | resolves to Orchard.WorkContextExtensions::GetContext |
| `Orchard.Layouts.Controllers.ElementController::RenderElement` | `Orchard.DisplayManagement.IShapeDisplay::Display` | src/Orchard.Web/Modules/Orchard.Layouts/Controllers/ElementController.cs:L180 | resolves to Orchard.Layouts.Framework.Display.IElementDisplay::DisplayElement |
| `Orchard.Layouts.Services.ContentModelMap::FromElement` | `Orchard.DisplayManagement.IShapeDisplay::Display` | src/Orchard.Web/Modules/Orchard.Layouts/Services/DefaultModelMaps.cs:L149 | resolves to Orchard.Layouts.Framework.Display.IElementDisplay::DisplayElement |
| `Orchard.Layouts.Services.ElementManager::DescribeElements` | `Orchard.Caching.ICacheManager::Get` | src/Orchard.Web/Modules/Orchard.Layouts/Services/ElementManager.cs:L45 | resolves to Orchard.Caching.CacheManagerExtensions::Get |
| `Orchard.Layouts.Services.LayoutEditorFactory::RenderElement` | `Orchard.DisplayManagement.IShapeDisplay::Display` | src/Orchard.Web/Modules/Orchard.Layouts/Services/LayoutEditorFactory.cs:L105 | resolves to Orchard.Layouts.Framework.Display.IElementDisplay::DisplayElement |

Missing edges (first 30):

- `NHibernate.Linq.Util.DetachedCriteriaAdapter::Add` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L53
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::AddOrder` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L58
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::CreateAlias` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L73
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::CreateCriteria` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L88
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::GetCriteriaByAlias` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L113
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::GetCriteriaByPath` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L118
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::SetCacheMode` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L138
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::SetFetchMode` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L159
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::SetFirstResult` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L169
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::SetMaxResults` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L189
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::SetProjection` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L194
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::SetResultTransformer` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L208
- `Orchard.Caching.DefaultParallelCacheContext::RunInParallel` -> `Orchard.Caching.ITask::Execute` at src/Orchard/Caching/DefaultParallelCacheContext.cs:L36
- `Orchard.Caching.DefaultParallelCacheContext::RunInParallel` -> `Orchard.Caching.ITask::Finish` at src/Orchard/Caching/DefaultParallelCacheContext.cs:L42
- `Orchard.Commands.CommandHostAgent::RunCommand` -> `Orchard.Environment.State.IProcessingEngine::AreTasksPending` at src/Orchard/Commands/CommandHostAgent.cs:L103
- `Orchard.Commands.CommandHostAgent::RunCommand` -> `Orchard.Environment.State.IProcessingEngine::ExecuteNextTask` at src/Orchard/Commands/CommandHostAgent.cs:L104
- `Orchard.Commands.CommandHostAgent::CreateHostContainer` -> `Orchard.Environment.IOrchardHost::Initialize` at src/Orchard/Commands/CommandHostAgent.cs:L227
- `Orchard.Commands.CommandHostAgent::CreateStandaloneEnvironment` -> `Orchard.Environment.Configuration.IShellSettingsManager::LoadSettings` at src/Orchard/Commands/CommandHostAgent.cs:L237
- `Orchard.Commands.CommandHostAgent::CreateStandaloneEnvironment` -> `Orchard.Environment.IOrchardHost::CreateStandaloneEnvironment` at src/Orchard/Commands/CommandHostAgent.cs:L246
- `Orchard.Commands.DefaultCommandManager::Execute` -> `Orchard.Commands.ICommandHandler::Execute` at src/Orchard/Commands/DefaultCommandManager.cs:L32
- `Orchard.ContentManagement.ContentExtensions::AsPart` -> `Orchard.ContentManagement.ContentExtensions::Is` at src/Orchard/ContentManagement/ContentExtensions.cs:L256
- `Orchard.ContentManagement.ContentExtensions::AsPart` -> `Orchard.ContentManagement.ContentExtensions::As` at src/Orchard/ContentManagement/ContentExtensions.cs:L256
- `Orchard.ContentManagement.DefaultContentManager::GetMany` -> `Orchard.ContentManagement.ContentExtensions::AsPart` at src/Orchard/ContentManagement/DefaultContentManager.cs:L359
- `Orchard.ContentManagement.DefaultContentManager::ResolveIdentity` -> `Orchard.ContentManagement.IIdentityResolverSelector::GetResolver` at src/Orchard/ContentManagement/DefaultContentManager.cs:L733
- `Orchard.ContentManagement.DefaultContentManager::Query` -> `Orchard.ContentManagement.IContentQuery::ForPart` at src/Orchard/ContentManagement/DefaultContentManager.cs:L833
- `Orchard.ContentManagement.DefaultContentManager::AcquireContentTypeRecord` -> `Orchard.Caching.CacheManagerExtensions::Get` at src/Orchard/ContentManagement/DefaultContentManager.cs:L969
- `Orchard.ContentManagement.DefaultContentQuery::GetContentTypeRecordId` -> `Orchard.Caching.CacheManagerExtensions::Get` at src/Orchard/ContentManagement/DefaultContentQuery.cs:L101
- `Orchard.ContentManagement.DefaultContentQuery::Slice` -> `Orchard.Utility.Extensions.ReadOnlyCollectionExtensions::ToReadOnlyCollection` at src/Orchard/ContentManagement/DefaultContentQuery.cs:L234
- `Orchard.ContentManagement.Drivers.ContentFieldDriver::UpdateEditorShape` -> `Orchard.ContentManagement.Drivers.ContentShapeResult::WasDisplayed` at src/Orchard/ContentManagement/Drivers/ContentFieldDriver.cs:L63
- `Orchard.ContentManagement.Drivers.ContentFieldDriver::Process` -> `Orchard.InvokeExtensions::Invoke` at src/Orchard/ContentManagement/Drivers/ContentFieldDriver.cs:L143

## build A (seed 11) vs build B (seed 29)

Nodes 22202 / 22202, edges 46016 / 46016. Differences: **0**.


## IR vs Neo4j

Nodes 22202 / 22202, edges 46016 / 46016. Differences: **0**.


