# Graph verification: ovl-orchard

Generated 2026-12-07T20:20:06+00:00. Command: `lma verify-graph runs/ovl/targets/ovl-orchard/manifest.yaml`.

## Compiler check: orchard (commit `5953441c0b9e`)

CALLS edges re-resolved by Roslyn with one compilation per project and real references (.NET Framework 4.8 reference assemblies, restored NuGet DLLs, project references). Same compiler as the graph build, better inputs.

| Checked | Confirmed | Contradicted | Unverifiable | Confirmed share |
|---:|---:|---:|---:|---:|
| 19303 | 18756 | 508 | 39 | 97.2% |

In-source calls the compiler finds that the graph lacks: 1239 (plus 2853 whose caller or callee has no Function node). UNRESOLVED edges: 10, of which the compiler resolves 0 (candidates only; the graph is not changed).

Edges the graph build could not bind (`ambiguous`: one edge per candidate overload, low confidence): confirmed 395, contradicted 494, unverifiable 37 (included above).

Edges the graph build could not bind (`arity`: the only overload that takes that many arguments): confirmed 1499, contradicted 14, unverifiable 0 (included above).

Not checked by a compiler (structure or SQL/route facts): CONTAINS 26721, DEPENDS_ON 2165, EXPOSES 538, READS 9, WRITES 7.

Unverifiable, by reason:

- the call does not bind: 39

Contradicted edges (508; first 30):

| Caller | Graph callee | Call site | Compiler says |
|---|---|---|---|
| `Lucene.Drivers.LuceneSettingsPartDriver::Editor(LuceneSettingsPart,dynamic)` | `Orchard.ContentManagement.Drivers.ContentPartDriver::ContentShape(string,Func<dynamic,dynamic>)` | src/Orchard.Web/Modules/Lucene/Drivers/LuceneSettingsPartDriver.cs:L33 | resolves to Orchard.ContentManagement.Drivers.ContentPartDriver::ContentShape(string,Func<dynamic>) (another overload of the same method); graph binding: ambiguous |
| `Lucene.Models.LuceneDocumentIndex::Add(string,DateTime)` | `Lucene.Models.LuceneDocumentIndex::Add(string,DateTime)` | src/Orchard.Web/Modules/Lucene/Models/LuceneDocumentIndex.cs:L54 | resolves to Lucene.Models.LuceneDocumentIndex::Add(string,string) (another overload of the same method); graph binding: ambiguous |
| `Lucene.Models.LuceneDocumentIndex::Add(string,DateTime)` | `Lucene.Models.LuceneDocumentIndex::Add(string,bool)` | src/Orchard.Web/Modules/Lucene/Models/LuceneDocumentIndex.cs:L54 | resolves to Lucene.Models.LuceneDocumentIndex::Add(string,string) (another overload of the same method); graph binding: ambiguous |
| `Lucene.Models.LuceneDocumentIndex::Add(string,DateTime)` | `Lucene.Models.LuceneDocumentIndex::Add(string,double)` | src/Orchard.Web/Modules/Lucene/Models/LuceneDocumentIndex.cs:L54 | resolves to Lucene.Models.LuceneDocumentIndex::Add(string,string) (another overload of the same method); graph binding: ambiguous |
| `Lucene.Models.LuceneDocumentIndex::Add(string,DateTime)` | `Lucene.Models.LuceneDocumentIndex::Add(string,int)` | src/Orchard.Web/Modules/Lucene/Models/LuceneDocumentIndex.cs:L54 | resolves to Lucene.Models.LuceneDocumentIndex::Add(string,string) (another overload of the same method); graph binding: ambiguous |
| `Lucene.Models.LuceneDocumentIndex::Add(string,DateTime)` | `Lucene.Models.LuceneDocumentIndex::Add(string,object)` | src/Orchard.Web/Modules/Lucene/Models/LuceneDocumentIndex.cs:L54 | resolves to Lucene.Models.LuceneDocumentIndex::Add(string,string) (another overload of the same method); graph binding: ambiguous |
| `Lucene.Services.LuceneIndexProvider::Store(string,IEnumerable<IDocumentIndex>)` | `Lucene.Services.LuceneIndexProvider::Store(string,IDocumentIndex)` | src/Orchard.Web/Modules/Lucene/Services/LuceneIndexProvider.cs:L138 | resolves to Lucene.Services.LuceneIndexProvider::Store(string,IEnumerable<LuceneDocumentIndex>) (another overload of the same method); graph binding: ambiguous |
| `Lucene.Services.LuceneIndexProvider::Store(string,IEnumerable<IDocumentIndex>)` | `Lucene.Services.LuceneIndexProvider::Store(string,IEnumerable<IDocumentIndex>)` | src/Orchard.Web/Modules/Lucene/Services/LuceneIndexProvider.cs:L138 | resolves to Lucene.Services.LuceneIndexProvider::Store(string,IEnumerable<LuceneDocumentIndex>) (another overload of the same method); graph binding: ambiguous |
| `Lucene.Services.LuceneIndexProvider::Store(string,IEnumerable<LuceneDocumentIndex>)` | `Lucene.Services.LuceneIndexProvider::Delete(string,int)` | src/Orchard.Web/Modules/Lucene/Services/LuceneIndexProvider.cs:L151 | resolves to Lucene.Services.LuceneIndexProvider::Delete(string,IEnumerable<int>) (another overload of the same method); graph binding: ambiguous |
| `Lucene.Services.LuceneSearchBuilder::CreateQuery()` | `Orchard.Logging.LoggingExtensions::Debug(ILogger,Exception,string)` | src/Orchard.Web/Modules/Lucene/Services/LuceneSearchBuilder.cs:L415 | resolves to Orchard.Logging.LoggingExtensions::Debug(ILogger,string,object[]) (another overload of the same method); graph binding: ambiguous |
| `Lucene.Services.LuceneSearchBuilder::CreateQuery()` | `Orchard.Logging.LoggingExtensions::Debug(ILogger,Exception,string,object[])` | src/Orchard.Web/Modules/Lucene/Services/LuceneSearchBuilder.cs:L415 | resolves to Orchard.Logging.LoggingExtensions::Debug(ILogger,string,object[]) (another overload of the same method); graph binding: ambiguous |
| `Lucene.Services.LuceneSearchBuilder::Search()` | `Orchard.Logging.LoggingExtensions::Debug(ILogger,Exception,string)` | src/Orchard.Web/Modules/Lucene/Services/LuceneSearchBuilder.cs:L449 | resolves to Orchard.Logging.LoggingExtensions::Debug(ILogger,string,object[]) (another overload of the same method); graph binding: ambiguous |
| `Lucene.Services.LuceneSearchBuilder::Search()` | `Orchard.Logging.LoggingExtensions::Debug(ILogger,Exception,string,object[])` | src/Orchard.Web/Modules/Lucene/Services/LuceneSearchBuilder.cs:L449 | resolves to Orchard.Logging.LoggingExtensions::Debug(ILogger,string,object[]) (another overload of the same method); graph binding: ambiguous |
| `NHibernate.Linq.Util.CriteriaUtil::Add(ICriteria,IEnumerable<ICriterion>)` | `NHibernate.Linq.Util.CriteriaUtil::Add(ICriteria,IEnumerable<ICriterion>)` | src/Libraries/NHibernate/NHibernate.Linq/Util/CriteriaUtil.cs:L42 | resolves to external NHibernate.ICriteria::Add; graph binding: arity |
| `NHibernate.Linq.Visitors.WhereArgumentsVisitor::VisitTypeIs(TypeBinaryExpression)` | `NHibernate.Linq.Util.CriteriaUtil::Add(ICriteria,IEnumerable<ICriterion>)` | src/Libraries/NHibernate/NHibernate.Linq/Visitors/WhereArgumentsVisitor.cs:L148 | resolves to external NHibernate.ICriteria::Add; graph binding: arity |
| `Orchard.Alias.Implementation.DefaultAliasService::Set(string,RouteValueDictionary,string,bool)` | `Orchard.Alias.Implementation.DefaultAliasService::ToDictionary(string)` | src/Orchard.Web/Modules/Orchard.Alias/Implementation/DefaultAliasService.cs:L42 | resolves to Orchard.Alias.Implementation.DefaultAliasService::ToDictionary(IEnumerable<KeyValuePair<string,object>>) (another overload of the same method); graph binding: ambiguous |
| `Orchard.Alias.Implementation.Storage.AliasStorage::List(string)` | `Orchard.Alias.Implementation.Storage.AliasStorage::List(string)` | src/Orchard.Web/Modules/Orchard.Alias/Implementation/Storage/AliasStorage.cs:L172 | resolves to Orchard.Alias.Implementation.Storage.AliasStorage::List(Expression<Func<AliasRecord,bool>>) (another overload of the same method); graph binding: ambiguous |
| `Orchard.Alias.Implementation.Storage.AliasStorage::Remove(string)` | `Orchard.Alias.Implementation.Storage.AliasStorage::Remove(string)` | src/Orchard.Web/Modules/Orchard.Alias/Implementation/Storage/AliasStorage.cs:L126 | resolves to Orchard.Alias.Implementation.Storage.AliasStorage::Remove(Expression<Func<AliasRecord,bool>>) (another overload of the same method); graph binding: ambiguous |
| `Orchard.Alias.Implementation.Storage.AliasStorage::Remove(string,string)` | `Orchard.Alias.Implementation.Storage.AliasStorage::Remove(string)` | src/Orchard.Web/Modules/Orchard.Alias/Implementation/Storage/AliasStorage.cs:L131 | resolves to Orchard.Alias.Implementation.Storage.AliasStorage::Remove(Expression<Func<AliasRecord,bool>>) (another overload of the same method); graph binding: ambiguous |
| `Orchard.Alias.Implementation.Storage.AliasStorage::RemoveBySource(string)` | `Orchard.Alias.Implementation.Storage.AliasStorage::Remove(string)` | src/Orchard.Web/Modules/Orchard.Alias/Implementation/Storage/AliasStorage.cs:L136 | resolves to Orchard.Alias.Implementation.Storage.AliasStorage::Remove(Expression<Func<AliasRecord,bool>>) (another overload of the same method); graph binding: ambiguous |
| `Orchard.Alias.Implementation.Updater.AliasHolderUpdater::Refresh()` | `Orchard.Alias.Implementation.Storage.IAliasStorage::List(string)` | src/Orchard.Web/Modules/Orchard.Alias/Implementation/Updater/AliasHolderUpdater.cs:L36 | resolves to external System.Linq.Enumerable::ToArray; graph binding: ambiguous |
| `Orchard.Alias.Recipes.Executors.AliasStep::Execute(RecipeExecutionContext)` | `Orchard.Alias.IAliasService::Set(string,string,string,bool)` | src/Orchard.Web/Modules/Orchard.Alias/Recipes/Executors/AliasStep.cs:L56 | resolves to Orchard.Alias.IAliasService::Set(string,RouteValueDictionary,string,bool) (another overload of the same method); graph binding: ambiguous |
| `Orchard.AntiSpam.Controllers.AdminController::Index(SpamIndexOptions,PagerParameters)` | `Orchard.ContentManagement.IContentQuery::OrderByDescending<TRecord>(Expression<Func<TRecord,object>>)` | src/Orchard.Web/Modules/Orchard.AntiSpam/Controllers/AdminController.cs:L76 | resolves to Orchard.ContentManagement.IContentQuery::OrderByDescending<TKey>(Expression<Func<TRecord,TKey>>) (another overload of the same method); graph binding: ambiguous |
| `Orchard.AntiSpam.Drivers.ReCaptchaPartDriver::Editor(ReCaptchaPart,IUpdateModel,dynamic)` | `Orchard.UI.Admin.AdminFilter::IsApplied(HttpContextBase)` | src/Orchard.Web/Modules/Orchard.AntiSpam/Drivers/ReCaptchaPartDriver.cs:L75 | resolves to Orchard.UI.Admin.AdminFilter::IsApplied(RequestContext) (another overload of the same method); graph binding: ambiguous |
| `Orchard.AntiSpam.Drivers.ReCaptchaPartDriver::Editor(ReCaptchaPart,dynamic)` | `Orchard.UI.Admin.AdminFilter::IsApplied(HttpContextBase)` | src/Orchard.Web/Modules/Orchard.AntiSpam/Drivers/ReCaptchaPartDriver.cs:L48 | resolves to Orchard.UI.Admin.AdminFilter::IsApplied(RequestContext) (another overload of the same method); graph binding: ambiguous |
| `Orchard.AntiSpam.Drivers.SubmissionLimitPartDriver::Editor(SubmissionLimitPart,IUpdateModel,dynamic)` | `Orchard.ContentManagement.IContentQuery::Where<TRecord>(Expression<Func<TRecord,bool>>)` | src/Orchard.Web/Modules/Orchard.AntiSpam/Drivers/SubmissionLimitPartDriver.cs:L67 | resolves to Orchard.ContentManagement.IContentQuery::Where(Expression<Func<TRecord,bool>>) (another overload of the same method); graph binding: ambiguous |
| `Orchard.AuditTrail.Drivers.AuditTrailPartDriver::Editor(AuditTrailPart,IUpdateModel,dynamic)` | `Orchard.ContentManagement.Drivers.ContentPartDriver::ContentShape(string,Func<dynamic,dynamic>)` | src/Orchard.Web/Modules/Orchard.AuditTrail/Drivers/AuditTrailPartDriver.cs:L67 | resolves to external System.Collections.Generic.List`1::Add; graph binding: ambiguous |
| `Orchard.AuditTrail.Drivers.AuditTrailSettingsPartDriver::Editor(AuditTrailSettingsPart,IUpdateModel,dynamic)` | `Orchard.ContentManagement.Drivers.ContentPartDriver::ContentShape(string,Func<dynamic,dynamic>)` | src/Orchard.Web/Modules/Orchard.AuditTrail/Drivers/AuditTrailSettingsPartDriver.cs:L34 | resolves to Orchard.ContentManagement.Drivers.ContentShapeResult::OnGroup(string); graph binding: ambiguous |
| `Orchard.AuditTrail.Providers.AuditTrail.AuditTrailManagerExtensions::ToEventData(IAuditTrailManager,string)` | `Orchard.AuditTrail.Services.IAuditTrailManager::DescribeEvent(AuditTrailEventRecord)` | src/Orchard.Web/Modules/Orchard.AuditTrail/Providers/AuditTrail/AuditTrailManagerExtensions.cs:L18 | resolves to Orchard.AuditTrail.Services.IAuditTrailManager::DescribeEvent(string) (another overload of the same method); graph binding: ambiguous |
| `Orchard.AuditTrail.Providers.AuditTrail.AuditTrailManagerExtensions::ToEventData(IAuditTrailManager,string)` | `Orchard.AuditTrail.Services.IAuditTrailManager::DescribeEvent<T>(string)` | src/Orchard.Web/Modules/Orchard.AuditTrail/Providers/AuditTrail/AuditTrailManagerExtensions.cs:L18 | resolves to Orchard.AuditTrail.Services.IAuditTrailManager::DescribeEvent(string) (another overload of the same method); graph binding: ambiguous |

Missing edges (first 30):

- `NHibernate.Linq.Util.DetachedCriteriaAdapter::Add(ICriterion)` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L53
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::AddOrder(Order)` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L58
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::CreateAlias(string,string,JoinType)` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L73
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::CreateAlias(string,string)` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L78
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::CreateCriteria(string,string,JoinType)` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L88
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::CreateCriteria(string,string)` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L93
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::CreateCriteria(string,JoinType)` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L98
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::CreateCriteria(string)` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L108
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::GetCriteriaByAlias(string)` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L113
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::GetCriteriaByPath(string)` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L118
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::SetCacheMode(CacheMode)` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L138
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::SetFetchMode(string,FetchMode)` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L159
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::SetFirstResult(int)` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L169
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::SetMaxResults(int)` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L189
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::SetProjection(IProjection)` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L194
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::SetProjection(IProjection[])` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L203
- `NHibernate.Linq.Util.DetachedCriteriaAdapter::SetResultTransformer(IResultTransformer)` -> `NHibernate.Linq.Util.DetachedCriteriaExtensions::Adapt(DetachedCriteria,ISession)` at src/Libraries/NHibernate/NHibernate.Linq/Util/DetachedCriteriaAdapter.cs:L208
- `Orchard.Caching.DefaultParallelCacheContext::RunInParallel<T,TResult>(IEnumerable<T>,Func<T,TResult>)` -> `Orchard.Caching.ITask::Execute()` at src/Orchard/Caching/DefaultParallelCacheContext.cs:L36
- `Orchard.Caching.DefaultParallelCacheContext::RunInParallel<T,TResult>(IEnumerable<T>,Func<T,TResult>)` -> `Orchard.Caching.ITask::Finish()` at src/Orchard/Caching/DefaultParallelCacheContext.cs:L42
- `Orchard.Commands.CommandHostAgent::RunCommand(TextReader,TextWriter,string,string[],Dictionary<string,string>)` -> `Orchard.Environment.State.IProcessingEngine::AreTasksPending()` at src/Orchard/Commands/CommandHostAgent.cs:L103
- `Orchard.Commands.CommandHostAgent::RunCommand(TextReader,TextWriter,string,string[],Dictionary<string,string>)` -> `Orchard.Environment.State.IProcessingEngine::ExecuteNextTask()` at src/Orchard/Commands/CommandHostAgent.cs:L104
- `Orchard.Commands.CommandHostAgent::CreateHostContainer()` -> `Orchard.Environment.IOrchardHost::Initialize()` at src/Orchard/Commands/CommandHostAgent.cs:L227
- `Orchard.Commands.CommandHostAgent::CreateStandaloneEnvironment(string)` -> `Orchard.Environment.Configuration.IShellSettingsManager::LoadSettings()` at src/Orchard/Commands/CommandHostAgent.cs:L237
- `Orchard.Commands.CommandHostAgent::CreateStandaloneEnvironment(string)` -> `Orchard.Environment.IOrchardHost::CreateStandaloneEnvironment(ShellSettings)` at src/Orchard/Commands/CommandHostAgent.cs:L246
- `Orchard.Commands.DefaultCommandManager::Execute(CommandParameters)` -> `Orchard.Commands.ICommandHandler::Execute(CommandContext)` at src/Orchard/Commands/DefaultCommandManager.cs:L32
- `Orchard.ContentManagement.ContentExtensions::AsPart<T>(IEnumerable<ContentItem>)` -> `Orchard.ContentManagement.ContentExtensions::Is<T>(IContent)` at src/Orchard/ContentManagement/ContentExtensions.cs:L256
- `Orchard.ContentManagement.ContentExtensions::AsPart<T>(IEnumerable<ContentItem>)` -> `Orchard.ContentManagement.ContentExtensions::As<T>(IContent)` at src/Orchard/ContentManagement/ContentExtensions.cs:L256
- `Orchard.ContentManagement.DefaultContentManager::GetMany<T>(IEnumerable<int>,VersionOptions,QueryHints)` -> `Orchard.ContentManagement.ContentExtensions::AsPart<T>(IEnumerable<ContentItem>)` at src/Orchard/ContentManagement/DefaultContentManager.cs:L359
- `Orchard.ContentManagement.DefaultContentManager::ResolveIdentity(ContentIdentity)` -> `Orchard.ContentManagement.IIdentityResolverSelector::GetResolver(ContentIdentity)` at src/Orchard/ContentManagement/DefaultContentManager.cs:L733
- `Orchard.ContentManagement.DefaultContentManager::Query()` -> `Orchard.ContentManagement.IContentQuery::ForPart<TPart>()` at src/Orchard/ContentManagement/DefaultContentManager.cs:L833

## build A (seed 11) vs build B (seed 29)

Nodes 23590 / 23590, edges 48755 / 48755. Differences: **0**.


## IR vs Neo4j

Nodes 23590 / 23590, edges 48755 / 48755. Differences: **0**.


