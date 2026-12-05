# Triage: orchard / orchard / src/Orchard.sln

Commit `5953441c0b9e`, generated 2026-12-05T20:35:21+00:00, rule pack B1 v2. Command: `lma triage real-targets/orchard --solution src/Orchard.sln`.

Thresholds: rewrite if rewrite >= 50.0% of lines; reuse if refactor + rewrite < 5.0%; otherwise refactor. Low confidence if bind coverage < 90% or packages are missing.


## Summary

| Bucket | Projects | Share of projects |
|---|---:|---:|
| refactor | 87 | 98.9% |
| reuse | 1 | 1.1% |

| Lines | Count | Share |
|---|---:|---:|
| rewrite | 320 | 0.1% |
| refactor | 123905 | 48.2% |
| reuse | 132589 | 51.6% |

Projects needing human review: 8 of 88. Low-confidence projects: 0.

## Projects

| Project | Type | TFM | Lines | Rewrite | Refactor | Reuse | Bucket | Human review | Bind coverage | Confidence |
|---|---|---|---:|---:|---:|---:|---|---|---:|---|
| NHibernate.Linq | library | v4.8 | 4985 | 0.0% | 8.4% | 91.6% | **refactor** | no | 100.0% | high |
| Orchard.Azure.Tests | test | v4.8 | 472 | 0.0% | 99.8% | 0.2% | **refactor** | no | 100.0% | high |
| Orchard.Core.Tests | mvc | v4.8 | 1404 | 0.0% | 93.1% | 6.9% | **refactor** | binary-reference | 100.0% | high |
| Orchard.Profile | test | v4.8 | 230 | 0.0% | 100.0% | 0.0% | **refactor** | no | 100.0% | high |
| Orchard.Specs | mvc | v4.8 | 9653 | 0.4% | 96.6% | 2.9% | **refactor** | webforms | 100.0% | high |
| Orchard.Tests.Modules | mvc | v4.8 | 8746 | 0.0% | 89.8% | 10.2% | **refactor** | binary-reference | 100.0% | high |
| Orchard.Framework.Tests | mvc | v4.8 | 21252 | 0.0% | 84.0% | 16.0% | **refactor** | binary-reference | 100.0% | high |
| Orchard.WarmupStarter | library | v4.8 | 352 | 0.0% | 75.6% | 24.4% | **refactor** | no | 100.0% | high |
| Orchard.Web.Tests | test | v4.8 | 61 | 0.0% | 100.0% | 0.0% | **refactor** | no | 100.0% | high |
| Orchard.Core | mvc | v4.8 | 13646 | 0.0% | 40.9% | 59.1% | **refactor** | no | 100.0% | high |
| Lucene | mvc | v4.8 | 1224 | 0.0% | 74.4% | 25.6% | **refactor** | no | 100.0% | high |
| Markdown | mvc | v4.8 | 277 | 0.0% | 61.4% | 38.6% | **refactor** | no | 100.0% | high |
| Orchard.Alias | mvc | v4.8 | 2005 | 0.0% | 56.3% | 43.7% | **refactor** | no | 100.0% | high |
| Orchard.AntiSpam | mvc | v4.8 | 1822 | 0.0% | 40.9% | 59.1% | **refactor** | no | 100.0% | high |
| Orchard.ArchiveLater | mvc | v4.8 | 373 | 0.0% | 33.2% | 66.8% | **refactor** | no | 100.0% | high |
| Orchard.AuditTrail | mvc | v4.8 | 5081 | 0.0% | 32.3% | 67.7% | **refactor** | no | 100.0% | high |
| Orchard.Autoroute | mvc | v4.8 | 2008 | 0.0% | 29.8% | 70.2% | **refactor** | no | 100.0% | high |
| Orchard.Azure | mvc | v4.8 | 877 | 0.0% | 61.7% | 38.3% | **refactor** | no | 100.0% | high |
| Orchard.Blogs | mvc | v4.8 | 4282 | 0.0% | 49.7% | 50.3% | **refactor** | no | 100.0% | high |
| Orchard.Caching | mvc | v4.8 | 244 | 0.0% | 50.4% | 49.6% | **refactor** | no | 100.0% | high |
| Orchard.CodeGeneration | mvc | v4.8 | 774 | 0.0% | 56.1% | 43.9% | **refactor** | no | 100.0% | high |
| Orchard.Comments | mvc | v4.8 | 3049 | 0.0% | 46.8% | 53.2% | **refactor** | no | 100.0% | high |
| Orchard.Conditions | mvc | v4.8 | 216 | 0.0% | 43.5% | 56.5% | **refactor** | no | 100.0% | high |
| Orchard.ContentPermissions | mvc | v4.8 | 1362 | 0.0% | 26.0% | 74.0% | **refactor** | no | 100.0% | high |
| Orchard.ContentPicker | mvc | v4.8 | 1838 | 0.0% | 46.4% | 53.6% | **refactor** | no | 100.0% | high |
| Orchard.ContentPreview | mvc | v4.8 | 320 | 0.0% | 93.1% | 6.9% | **refactor** | no | 100.0% | high |
| Orchard.ContentTypes | mvc | v4.8 | 3023 | 0.0% | 59.1% | 40.9% | **refactor** | no | 100.0% | high |
| Orchard.CustomForms | mvc | v4.8 | 1457 | 0.0% | 59.8% | 40.2% | **refactor** | no | 100.0% | high |
| Orchard.Dashboards | mvc | v4.8 | 563 | 0.0% | 66.8% | 33.2% | **refactor** | no | 100.0% | high |
| Orchard.DesignerTools | mvc | v4.8 | 1274 | 0.0% | 41.8% | 58.2% | **refactor** | no | 100.0% | high |
| Orchard.DynamicForms | mvc | v4.8 | 6489 | 0.0% | 41.5% | 58.5% | **refactor** | no | 100.0% | high |
| Orchard.Email | mvc | v4.8 | 1324 | 0.0% | 52.6% | 47.4% | **refactor** | no | 100.0% | high |
| Orchard.Fields | mvc | v4.8 | 1988 | 0.0% | 38.6% | 61.4% | **refactor** | no | 100.0% | high |
| Orchard.Forms | mvc | v4.8 | 950 | 0.0% | 57.7% | 42.3% | **refactor** | no | 100.0% | high |
| Orchard.Glimpse | mvc | v4.8 | 1991 | 0.0% | 59.1% | 40.9% | **refactor** | no | 100.0% | high |
| Orchard.ImageEditor | mvc | v4.8 | 960 | 0.0% | 92.0% | 8.0% | **refactor** | no | 100.0% | high |
| Orchard.ImportExport | mvc | v4.8 | 1353 | 0.0% | 41.4% | 58.6% | **refactor** | no | 100.0% | high |
| Orchard.Indexing | mvc | v4.8 | 1754 | 0.0% | 19.8% | 80.2% | **refactor** | no | 100.0% | high |
| Orchard.JobsQueue | mvc | v4.8 | 614 | 0.0% | 47.1% | 52.9% | **refactor** | no | 100.0% | high |
| Orchard.Layouts | mvc | v4.8 | 8942 | 0.0% | 36.1% | 63.9% | **refactor** | no | 100.0% | high |
| Orchard.Lists | mvc | v4.8 | 1458 | 0.0% | 79.0% | 21.0% | **refactor** | no | 100.0% | high |
| Orchard.Localization | mvc | v4.8 | 2316 | 0.0% | 39.9% | 60.1% | **refactor** | no | 100.0% | high |
| Orchard.Media | mvc | v4.8 | 1613 | 0.0% | 54.7% | 45.3% | **refactor** | no | 100.0% | high |
| Orchard.MediaLibrary.WebSearch | mvc | v4.8 | 891 | 0.0% | 67.9% | 32.1% | **refactor** | no | 100.0% | high |
| Orchard.MediaLibrary | mvc | v4.8 | 6265 | 0.0% | 51.1% | 48.9% | **refactor** | no | 100.0% | high |
| Orchard.MediaPicker | mvc | v4.8 | 1355 | 0.0% | 66.6% | 33.4% | **refactor** | no | 100.0% | high |
| Orchard.MediaProcessing | mvc | v4.8 | 2285 | 0.0% | 46.9% | 53.1% | **refactor** | no | 100.0% | high |
| Orchard.MessageBus | mvc | v4.8 | 715 | 0.0% | 55.9% | 44.1% | **refactor** | no | 100.0% | high |
| Orchard.Migrations | mvc | v4.8 | 156 | 0.0% | 33.3% | 66.7% | **refactor** | no | 100.0% | high |
| Orchard.Modules | mvc | v4.8 | 1236 | 0.0% | 46.8% | 53.2% | **refactor** | no | 100.0% | high |
| Orchard.MultiTenancy | mvc | v4.8 | 1339 | 0.0% | 60.3% | 39.7% | **refactor** | no | 100.0% | high |
| Orchard.OpenId | mvc | v4.8 | 2059 | 0.0% | 57.9% | 42.1% | **refactor** | no | 100.0% | high |
| Orchard.OutputCache | mvc | v4.8 | 3028 | 0.0% | 50.7% | 49.3% | **refactor** | no | 100.0% | high |
| Orchard.Packaging | mvc | v4.8 | 4399 | 0.0% | 68.6% | 31.4% | **refactor** | no | 100.0% | high |
| Orchard.Pages | web | v4.8 | 319 | 0.0% | 21.9% | 78.1% | **refactor** | no | 100.0% | high |
| Orchard.Projections | mvc | v4.8 | 10213 | 0.0% | 38.4% | 61.6% | **refactor** | no | 100.0% | high |
| Orchard.Projections.Tests | test | v4.8 | 404 | 0.0% | 67.6% | 32.4% | **refactor** | binary-reference | 100.0% | high |
| Orchard.PublishLater | mvc | v4.8 | 687 | 0.0% | 34.6% | 65.4% | **refactor** | no | 100.0% | high |
| Orchard.Recipes | mvc | v4.8 | 2566 | 0.0% | 20.6% | 79.4% | **refactor** | no | 100.0% | high |
| Orchard.Redis | web | v4.8 | 639 | 0.0% | 67.3% | 32.7% | **refactor** | no | 100.0% | high |
| Orchard.Resources | mvc | v4.8 | 681 | 0.0% | 55.1% | 44.9% | **refactor** | no | 100.0% | high |
| Orchard.Roles | mvc | v4.8 | 3466 | 0.0% | 26.5% | 73.5% | **refactor** | no | 100.0% | high |
| Orchard.Rules | mvc | v4.8 | 2225 | 0.0% | 52.5% | 47.5% | **refactor** | no | 100.0% | high |
| Orchard.Scripting.CSharp | mvc | v4.8 | 388 | 0.0% | 42.3% | 57.7% | **refactor** | no | 100.0% | high |
| Orchard.Scripting.Dlr | web | v4.8 | 224 | 0.0% | 71.4% | 28.6% | **refactor** | no | 100.0% | high |
| Orchard.Scripting | web | v4.8 | 1570 | 0.0% | 3.3% | 96.7% | **reuse** | no | 100.0% | high |
| Orchard.Search | mvc | v4.8 | 1860 | 0.0% | 57.5% | 42.5% | **refactor** | no | 100.0% | high |
| Orchard.SecureSocketsLayer | mvc | v4.8 | 864 | 0.0% | 45.9% | 54.1% | **refactor** | no | 100.0% | high |
| Orchard.Setup | mvc | v4.8 | 1109 | 0.0% | 62.5% | 37.5% | **refactor** | no | 100.0% | high |
| Orchard.Tags | mvc | v4.8 | 1940 | 0.0% | 34.5% | 65.5% | **refactor** | no | 100.0% | high |
| Orchard.Taxonomies | mvc | v4.8 | 6236 | 0.0% | 39.0% | 61.0% | **refactor** | no | 100.0% | high |
| Orchard.Templates | mvc | v4.8 | 1132 | 0.0% | 51.8% | 48.2% | **refactor** | no | 100.0% | high |
| Orchard.Themes | mvc | v4.8 | 1504 | 0.0% | 53.8% | 46.2% | **refactor** | no | 100.0% | high |
| Orchard.Tokens | mvc | v4.8 | 2024 | 0.0% | 20.5% | 79.5% | **refactor** | no | 100.0% | high |
| Orchard.Tokens.Tests | test | v4.8 | 920 | 0.0% | 76.4% | 23.6% | **refactor** | no | 100.0% | high |
| Orchard.Users | mvc | v4.8 | 5385 | 0.0% | 50.7% | 49.3% | **refactor** | no | 100.0% | high |
| Orchard.Warmup | mvc | v4.8 | 857 | 0.0% | 52.9% | 47.1% | **refactor** | no | 100.0% | high |
| Orchard.Widgets | mvc | v4.8 | 2848 | 0.0% | 45.4% | 54.6% | **refactor** | no | 100.0% | high |
| Orchard.Workflows | mvc | v4.8 | 3824 | 0.0% | 37.7% | 62.3% | **refactor** | no | 100.0% | high |
| SysCache | web | v4.8 | 73 | 0.0% | 79.5% | 20.5% | **refactor** | no | 100.0% | high |
| TinyMce | mvc | v4.8 | 329 | 0.0% | 49.8% | 50.2% | **refactor** | no | 100.0% | high |
| Upgrade | mvc | v4.8 | 2466 | 0.0% | 92.2% | 7.8% | **refactor** | no | 100.0% | high |
| Orchard.Web | mvc | v4.8 | 301 | 0.0% | 100.0% | 0.0% | **refactor** | binary-reference | 100.0% | high |
| Themes | mvc | v4.8 | 859 | 0.0% | 100.0% | 0.0% | **refactor** | no | n/a | high |
| Orchard.Framework | mvc | v4.8 | 49087 | 0.5% | 23.7% | 75.7% | **refactor** | remoting, wcf-server, webforms | 100.0% | high |
| MSBuild.Orchard.Tasks | library | v4.8 | 366 | 0.0% | 69.9% | 30.1% | **refactor** | no | 100.0% | high |
| Orchard.Tests | test | v4.8 | 193 | 0.0% | 100.0% | 0.0% | **refactor** | no | 100.0% | high |
| Orchard | console | v4.8 | 905 | 1.3% | 17.5% | 81.2% | **refactor** | remoting | 100.0% | high |

## Why each project landed where it did

### NHibernate.Linq (refactor)

- `unmapped-api:System.Data.Services` (refactor): 417 lines in 19 units, e.g. src/Libraries/NHibernate/NHibernate.Linq/NHibernateContext.cs:L15, src/Libraries/NHibernate/NHibernate.Linq/NHibernateContext.cs:L27, src/Libraries/NHibernate/NHibernate.Linq/NHibernateContext.cs:L35.

### Orchard.Azure.Tests (refactor)

- `package-no-netcore:NUnit` (refactor): 418 lines in 37 units, e.g. src/Orchard.Azure.Tests/AzureVirtualEnvironmentTest.cs:L16, src/Orchard.Azure.Tests/Environment/Configuration/AzureShellSettingsManagerTests.cs:L9, src/Orchard.Azure.Tests/Environment/Configuration/AzureShellSettingsManagerTests.cs:L16.
- `package-no-netcore:WindowsAzure.Storage` (refactor): 75 lines in 7 units, e.g. src/Orchard.Azure.Tests/AzureVirtualEnvironmentTest.cs:L8, src/Orchard.Azure.Tests/AzureVirtualEnvironmentTest.cs:L16, src/Orchard.Azure.Tests/AzureVirtualEnvironmentTest.cs:L27.
- `system-web` (refactor): 12 lines in 1 units, e.g. src/Orchard.Azure.Tests/FileSystems/Media/AzureBlobStorageProviderTests.cs:L268. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 10 lines in 1 units, e.g. src/Orchard.Azure.Tests/App.config:L1. Replacement: appsettings.json + IConfiguration.
- `package-no-netcore:Moq` (refactor): 6 lines in 1 units, e.g. src/Orchard.Azure.Tests/Environment/Configuration/AzureShellSettingsManagerTests.cs:L16.

### Orchard.Core.Tests (refactor)

- `package-no-netcore:NUnit` (refactor): 1283 lines in 65 units, e.g. src/Orchard.Core.Tests/Body/BodyPartTests.cs:L28, src/Orchard.Core.Tests/Body/BodyPartTests.cs:L32, src/Orchard.Core.Tests/Body/BodyPartTests.cs:L57.
- `package-no-netcore:Autofac` (refactor): 846 lines in 36 units, e.g. src/Orchard.Core.Tests/Body/BodyPartTests.cs:L32, src/Orchard.Core.Tests/Body/BodyPartTests.cs:L57, src/Orchard.Core.Tests/Common/Providers/CommonPartProviderTests.cs:L51.
- `package-no-netcore:Moq` (refactor): 395 lines in 14 units, e.g. src/Orchard.Core.Tests/Body/BodyPartTests.cs:L32, src/Orchard.Core.Tests/Common/Providers/CommonPartProviderTests.cs:L43, src/Orchard.Core.Tests/Common/Providers/CommonPartProviderTests.cs:L51.
- `aspnet-mvc` (refactor): 240 lines in 10 units, e.g. src/Orchard.Core.Tests/Common/Providers/CommonPartProviderTests.cs:L194, src/Orchard.Core.Tests/Common/Providers/CommonPartProviderTests.cs:L206, src/Orchard.Core.Tests/Common/Providers/CommonPartProviderTests.cs:L242. Replacement: ASP.NET Core MVC.
- `system-web` (refactor): 112 lines in 3 units, e.g. src/Orchard.Core.Tests/Common/Providers/CommonPartProviderTests.cs:L51, src/Orchard.Core.Tests/Common/Providers/CommonPartProviderTests.cs:L221, src/Orchard.Core.Tests/Feeds/Controllers/FeedControllerTests.cs:L163. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 11 lines in 1 units, e.g. src/Orchard.Core.Tests/App.config:L1. Replacement: appsettings.json + IConfiguration.
- human review: binary-only reference System.Data.SqlServerCe (lib/sqlce/System.Data.SqlServerCe.dll)

### Orchard.Profile (refactor)

- `package-no-netcore:SpecFlow` (refactor): 208 lines in 17 units, e.g. src/Orchard.Profile/Tests/HttpClient.cs:L7, src/Orchard.Profile/Tests/HttpClient.cs:L15, src/Orchard.Profile/Tests/HttpClient.cs:L32.
- `package-no-netcore:NUnit` (refactor): 135 lines in 12 units, e.g. src/Orchard.Profile/Tests/Profiling.feature.cs:L18, src/Orchard.Profile/Tests/Profiling.feature.cs:L30, src/Orchard.Profile/Tests/Profiling.feature.cs:L39.
- `config` (refactor): 18 lines in 1 units, e.g. src/Orchard.Profile/App.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Specs (refactor)

- `webforms` (rewrite): 40 lines in 5 units, e.g. src/Orchard.Specs/Hosting/Simple.Web/Simple/Cookie-Set.aspx:L1, src/Orchard.Specs/Hosting/Simple.Web/Simple/Cookie-Show.aspx:L1, src/Orchard.Specs/Hosting/Simple.Web/Simple/Page.aspx:L1. Replacement: Razor Pages / Blazor (F2) or React (F1).
- `package-no-netcore:SpecFlow` (refactor): 8160 lines in 350 units, e.g. src/Orchard.Specs/Bindings/BindingBase.cs:L10, src/Orchard.Specs/Bindings/BindingBase.cs:L15, src/Orchard.Specs/Bindings/BindingBase.cs:L20.
- `package-no-netcore:NUnit` (refactor): 7648 lines in 324 units, e.g. src/Orchard.Specs/Bindings/ContentRights.cs:L16, src/Orchard.Specs/Bindings/ContentRights.cs:L39, src/Orchard.Specs/Bindings/SanityCheck.cs:L26.
- `package-no-netcore:Orchard.FluentPath` (refactor): 485 lines in 21 units, e.g. src/Orchard.Specs/Bindings/WebAppHosting.cs:L19, src/Orchard.Specs/Bindings/WebAppHosting.cs:L32, src/Orchard.Specs/Bindings/WebAppHosting.cs:L39.
- `system-web` (refactor): 425 lines in 31 units, e.g. src/Orchard.Specs/Bindings/WebAppHosting.cs:L224, src/Orchard.Specs/Bindings/WebAppHosting.cs:L238, src/Orchard.Specs/Bindings/WebAppHosting.cs:L257. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 355 lines in 5 units, e.g. src/Orchard.Specs/App.Config:L1, src/Orchard.Specs/Hosting/Orchard.Web/Core/Web.config:L1, src/Orchard.Specs/Hosting/Orchard.Web/Themes/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `package-no-netcore:HtmlAgilityPack` (refactor): 296 lines in 13 units, e.g. src/Orchard.Specs/Bindings/HtmlNodeExtensions.cs:L7, src/Orchard.Specs/Bindings/WebAppHosting.cs:L19, src/Orchard.Specs/Bindings/WebAppHosting.cs:L207.
- `package-no-netcore:Autofac` (refactor): 60 lines in 5 units, e.g. src/Orchard.Specs/Hosting/Orchard.Web/Global.asax.cs:L12, src/Orchard.Specs/Hosting/Orchard.Web/Global.asax.cs:L22, src/Orchard.Specs/Hosting/Orchard.Web/Global.asax.cs:L48.

### Orchard.Tests.Modules (refactor)

- `package-no-netcore:NUnit` (refactor): 7504 lines in 485 units, e.g. src/Orchard.Tests.Modules/Autoroute/DefaultSlugServiceTests.cs:L7, src/Orchard.Tests.Modules/Autoroute/DefaultSlugServiceTests.cs:L13, src/Orchard.Tests.Modules/Autoroute/DefaultSlugServiceTests.cs:L19.
- `package-no-netcore:Autofac` (refactor): 2122 lines in 96 units, e.g. src/Orchard.Tests.Modules/CodeGeneration/Commands/CodeGenerationCommandsTests.cs:L24, src/Orchard.Tests.Modules/CodeGeneration/Commands/CodeGenerationCommandsTests.cs:L32, src/Orchard.Tests.Modules/Comments/Services/CommentServiceTests.cs:L45.
- `package-no-netcore:Moq` (refactor): 1201 lines in 41 units, e.g. src/Orchard.Tests.Modules/Autoroute/DefaultSlugServiceTests.cs:L7, src/Orchard.Tests.Modules/Comments/Services/CommentServiceTests.cs:L45, src/Orchard.Tests.Modules/ImportExport/Services/ImportExportServiceTests.cs:L52.
- `system-web` (refactor): 579 lines in 16 units, e.g. src/Orchard.Tests.Modules/DesignerTools/Services/ObjectDumperTests.cs:L546, src/Orchard.Tests.Modules/DesignerTools/Services/ObjectDumperTests.cs:L574, src/Orchard.Tests.Modules/DesignerTools/Services/ObjectDumperTests.cs:L605. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `aspnet-mvc` (refactor): 379 lines in 27 units, e.g. src/Orchard.Tests.Modules/DynamicForms/ValidationRules/EmailValidationTests.cs:L11, src/Orchard.Tests.Modules/DynamicForms/ValidationRules/EmailValidationTests.cs:L21, src/Orchard.Tests.Modules/DynamicForms/ValidationRules/EmailValidationTests.cs:L31. Replacement: ASP.NET Core MVC.
- `package-no-netcore:Orchard.FluentPath` (refactor): 148 lines in 8 units, e.g. src/Orchard.Tests.Modules/Migrations/SchemaCommandGeneratorTests.cs:L41, src/Orchard.Tests.Modules/Migrations/SchemaCommandGeneratorTests.cs:L52, src/Orchard.Tests.Modules/Migrations/SchemaCommandGeneratorTests.cs:L119.
- `package-no-netcore:Orchard.NuGet.Core` (refactor): 140 lines in 6 units, e.g. src/Orchard.Tests.Modules/Packaging/Services/FileBasedProjectSystemTests.cs:L90, src/Orchard.Tests.Modules/Packaging/Services/PackageInstallerTests.cs:L90, src/Orchard.Tests.Modules/Packaging/Services/PackageInstallerTests.cs:L121.
- `config` (refactor): 23 lines in 1 units, e.g. src/Orchard.Tests.Modules/App.config:L1. Replacement: appsettings.json + IConfiguration.
- human review: binary-only reference System.Data.SqlServerCe (lib/sqlce/System.Data.SqlServerCe.dll)

### Orchard.Framework.Tests (refactor)

- `package-no-netcore:NUnit` (refactor): 17032 lines in 1078 units, e.g. src/Orchard.Tests/Caching/CacheScopeTests.cs:L11, src/Orchard.Tests/Caching/CacheScopeTests.cs:L16, src/Orchard.Tests/Caching/CacheScopeTests.cs:L36.
- `package-no-netcore:Autofac` (refactor): 6213 lines in 310 units, e.g. src/Orchard.Tests/Caching/CacheScopeTests.cs:L11, src/Orchard.Tests/Caching/CacheScopeTests.cs:L16, src/Orchard.Tests/Caching/CacheScopeTests.cs:L36.
- `package-no-netcore:Moq` (refactor): 1846 lines in 88 units, e.g. src/Orchard.Tests/ContentManagement/ContentQueryTests.cs:L49, src/Orchard.Tests/ContentManagement/ContentQueryTests.cs:L141, src/Orchard.Tests/ContentManagement/DefaultContentManagerImportTests.cs:L47.
- `system-web` (refactor): 1590 lines in 103 units, e.g. src/Orchard.Tests/DisplayManagement/ArgsUtility.cs:L15, src/Orchard.Tests/DisplayManagement/DefaultDisplayManagerTests.cs:L82, src/Orchard.Tests/DisplayManagement/DefaultDisplayManagerTests.cs:L87. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `aspnet-mvc` (refactor): 950 lines in 73 units, e.g. src/Orchard.Tests/DisplayManagement/DefaultDisplayManagerTests.cs:L155, src/Orchard.Tests/DisplayManagement/SubsystemTests.cs:L84, src/Orchard.Tests/Environment/DefaultCompositionStrategyTests.cs:L220. Replacement: ASP.NET Core MVC.
- `package-no-netcore:Autofac.Web` (refactor): 88 lines in 6 units, e.g. src/Orchard.Tests/DisplayManagement/DefaultDisplayManagerTests.cs:L103, src/Orchard.Tests/DisplayManagement/DefaultDisplayManagerTests.cs:L108, src/Orchard.Tests/Environment/DefaultOrchardHostTests.cs:L41.
- `package-no-netcore:Castle.Core` (refactor): 39 lines in 5 units, e.g. src/Orchard.Tests/Environment/AutofacUtil/DynamicProxy2/DynamicProxyTests.cs:L144, src/Orchard.Tests/Environment/AutofacUtil/DynamicProxy2/DynamicProxyTests.cs:L146, src/Orchard.Tests/Environment/ShellBuilders/DefaultShellContainerFactoryTests.cs:L336.
- `sqlclient` (refactor): 37 lines in 2 units, e.g. src/Orchard.Tests/Data/ProviderUtilities.cs:L66, src/Orchard.Tests/Data/ProviderUtilities.cs:L90. Replacement: Microsoft.Data.SqlClient.
- human review: binary-only reference System.Data.SqlServerCe (lib/sqlce/System.Data.SqlServerCe.dll)

### Orchard.WarmupStarter (refactor)

- `system-web` (refactor): 266 lines in 17 units, e.g. src/Orchard.WarmupStarter/Starter.cs:L7, src/Orchard.WarmupStarter/Starter.cs:L31, src/Orchard.WarmupStarter/Starter.cs:L38. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.

### Orchard.Web.Tests (refactor)

- `system-web` (refactor): 53 lines in 6 units, e.g. src/Orchard.Web.Tests/Routes/RouteTests.cs:L10, src/Orchard.Web.Tests/Routes/RouteTests.cs:L26, src/Orchard.Web.Tests/Stubs/StubContext.cs:L5. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `package-no-netcore:NUnit` (refactor): 34 lines in 3 units, e.g. src/Orchard.Web.Tests/Routes/RouteTests.cs:L7, src/Orchard.Web.Tests/Routes/RouteTests.cs:L10, src/Orchard.Web.Tests/Routes/RouteTests.cs:L26.
- `config` (refactor): 3 lines in 1 units, e.g. src/Orchard.Web.Tests/app.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Core (refactor)

- `aspnet-mvc` (refactor): 2632 lines in 135 units, e.g. src/Orchard.Web/Core/Common/Controllers/ErrorController.cs:L6, src/Orchard.Web/Core/Common/Controllers/ErrorController.cs:L10, src/Orchard.Web/Core/Common/Drivers/BodyPartDriver.cs:L120. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 1882 lines in 101 units, e.g. src/Orchard.Web/Core/Common/Views/Body-Large.Editor.cshtml:L1, src/Orchard.Web/Core/Common/Views/Body-Small.Editor.cshtml:L1, src/Orchard.Web/Core/Common/Views/Body-Textarea.Editor.cshtml:L1.
- `system-web` (refactor): 1630 lines in 64 units, e.g. src/Orchard.Web/Core/Common/Drivers/BodyPartDriver.cs:L15, src/Orchard.Web/Core/Common/Drivers/BodyPartDriver.cs:L22, src/Orchard.Web/Core/Common/Drivers/BodyPartDriver.cs:L33. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 182 lines in 11 units, e.g. src/Orchard.Web/Core/Common/Styles/Web.config:L1, src/Orchard.Web/Core/Containers/Styles/Web.config:L1, src/Orchard.Web/Core/Contents/Styles/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Lucene (refactor)

- `package-no-netcore:Lucene.Net` (refactor): 802 lines in 57 units, e.g. src/Orchard.Web/Modules/Lucene/Models/LuceneDocumentIndex.cs:L12, src/Orchard.Web/Modules/Lucene/Models/LuceneDocumentIndex.cs:L28, src/Orchard.Web/Modules/Lucene/Models/LuceneDocumentIndex.cs:L52.
- `config` (refactor): 61 lines in 1 units, e.g. src/Orchard.Web/Modules/Lucene/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `razor` (refactor): 26 lines in 1 units, e.g. src/Orchard.Web/Modules/Lucene/Views/EditorTemplates/Parts.LuceneSettings.cshtml:L1.
- `aspnet-mvc` (refactor): 22 lines in 2 units, e.g. src/Orchard.Web/Modules/Lucene/Drivers/LuceneSettingsPartDriver.cs:L31, src/Orchard.Web/Modules/Lucene/ViewModels/LuceneSettingsPartEditViewModel.cs:L7. Replacement: ASP.NET Core MVC.

### Markdown (refactor)

- `config` (refactor): 114 lines in 4 units, e.g. src/Orchard.Web/Modules/Markdown/Content/Web.config:L1, src/Orchard.Web/Modules/Markdown/Scripts/Web.config:L1, src/Orchard.Web/Modules/Markdown/Styles/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `razor` (refactor): 56 lines in 2 units, e.g. src/Orchard.Web/Modules/Markdown/Views/Body-Markdown.Editor.cshtml:L1, src/Orchard.Web/Modules/Markdown/Views/EditorTemplates/Parts/Markdown.MarkdownSiteSettings.cshtml:L1.

### Orchard.Alias (refactor)

- `system-web` (refactor): 542 lines in 35 units, e.g. src/Orchard.Web/Modules/Orchard.Alias/Controllers/AdminController.cs:L213, src/Orchard.Web/Modules/Orchard.Alias/Controllers/AdminController.cs:L311, src/Orchard.Web/Modules/Orchard.Alias/Controllers/AdminController.cs:L321. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `aspnet-mvc` (refactor): 425 lines in 17 units, e.g. src/Orchard.Web/Modules/Orchard.Alias/Controllers/AdminController.cs:L18, src/Orchard.Web/Modules/Orchard.Alias/Controllers/AdminController.cs:L25, src/Orchard.Web/Modules/Orchard.Alias/Controllers/AdminController.cs:L41. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 235 lines in 5 units, e.g. src/Orchard.Web/Modules/Orchard.Alias/Views/Admin/Add.cshtml:L1, src/Orchard.Web/Modules/Orchard.Alias/Views/Admin/Delete.cshtml:L1, src/Orchard.Web/Modules/Orchard.Alias/Views/Admin/Edit.cshtml:L1.
- `config` (refactor): 62 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Alias/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.AntiSpam (refactor)

- `razor` (refactor): 289 lines in 10 units, e.g. src/Orchard.Web/Modules/Orchard.AntiSpam/Views/Admin/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.AntiSpam/Views/DefinitionTemplates/SpamFilterPartSettings.cshtml:L1, src/Orchard.Web/Modules/Orchard.AntiSpam/Views/DefinitionTemplates/SubmissionLimitPartSettings.cshtml:L1.
- `system-web` (refactor): 253 lines in 9 units, e.g. src/Orchard.Web/Modules/Orchard.AntiSpam/Controllers/AdminController.cs:L44, src/Orchard.Web/Modules/Orchard.AntiSpam/Drivers/ReCaptchaPartDriver.cs:L39, src/Orchard.Web/Modules/Orchard.AntiSpam/Drivers/ReCaptchaPartDriver.cs:L69. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `aspnet-mvc` (refactor): 179 lines in 7 units, e.g. src/Orchard.Web/Modules/Orchard.AntiSpam/Controllers/AdminController.cs:L20, src/Orchard.Web/Modules/Orchard.AntiSpam/Controllers/AdminController.cs:L26, src/Orchard.Web/Modules/Orchard.AntiSpam/Controllers/AdminController.cs:L44. Replacement: ASP.NET Core MVC.
- `config` (refactor): 98 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.AntiSpam/Content/Web.config:L1, src/Orchard.Web/Modules/Orchard.AntiSpam/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.AntiSpam/Styles/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.ArchiveLater (refactor)

- `config` (refactor): 74 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.ArchiveLater/Content/Web.config:L1, src/Orchard.Web/Modules/Orchard.ArchiveLater/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `razor` (refactor): 50 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.ArchiveLater/Views/EditorTemplates/Parts/ArchiveLater.cshtml:L1, src/Orchard.Web/Modules/Orchard.ArchiveLater/Views/Parts/ArchiveLater.Metadata.SummaryAdmin.cshtml:L1.

### Orchard.AuditTrail (refactor)

- `razor` (refactor): 1224 lines in 61 units, e.g. src/Orchard.Web/Modules/Orchard.AuditTrail/Views/Admin/Detail.cshtml:L1, src/Orchard.Web/Modules/Orchard.AuditTrail/Views/Admin/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.AuditTrail/Views/AuditTrailEvent-AuditTrailSettings-EventsChanged.SummaryAdmin.cshtml:L1.
- `aspnet-mvc` (refactor): 303 lines in 22 units, e.g. src/Orchard.Web/Modules/Orchard.AuditTrail/Controllers/AdminController.cs:L15, src/Orchard.Web/Modules/Orchard.AuditTrail/Controllers/AdminController.cs:L22, src/Orchard.Web/Modules/Orchard.AuditTrail/Controllers/AdminController.cs:L33. Replacement: ASP.NET Core MVC.
- `config` (refactor): 88 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.AuditTrail/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.AuditTrail/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.AuditTrail/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `system-web` (refactor): 66 lines in 5 units, e.g. src/Orchard.Web/Modules/Orchard.AuditTrail/Controllers/AdminController.cs:L33, src/Orchard.Web/Modules/Orchard.AuditTrail/Helpers/HtmlExtensions.cs:L9, src/Orchard.Web/Modules/Orchard.AuditTrail/Helpers/HtmlExtensions.cs:L14. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `package-no-netcore:XMLDiffPatch` (refactor): 17 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.AuditTrail/Services/DiffGramAnalyzer.cs:L12.

### Orchard.Autoroute (refactor)

- `system-web` (refactor): 354 lines in 15 units, e.g. src/Orchard.Web/Modules/Orchard.Autoroute/Drivers/AutoroutePartDriver.cs:L59, src/Orchard.Web/Modules/Orchard.Autoroute/Recipes/Builders/HomeAliasStep.cs:L28, src/Orchard.Web/Modules/Orchard.Autoroute/Recipes/Executors/HomeAliasStep.cs:L23. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `razor` (refactor): 160 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Autoroute/Views/DefinitionTemplates/AutorouteSettings.cshtml:L1, src/Orchard.Web/Modules/Orchard.Autoroute/Views/EditorTemplates/Parts.Autoroute.Edit.cshtml:L1.
- `config` (refactor): 85 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Autoroute/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Autoroute/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Autoroute/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Azure (refactor)

- `package-no-netcore:WindowsAzure.Storage` (refactor): 458 lines in 32 units, e.g. src/Orchard.Web/Modules/Orchard.Azure/Services/Environment/Configuration/AzureBlobShellSettingsManager.cs:L24, src/Orchard.Web/Modules/Orchard.Azure/Services/FileSystems/AzureFileSystem.cs:L12, src/Orchard.Web/Modules/Orchard.Azure/Services/FileSystems/AzureFileSystem.cs:L77.
- `config` (refactor): 71 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Azure/Services/Environment/Configuration/DefaultPlatformConfigurationAccessor.cs:L22, src/Orchard.Web/Modules/Orchard.Azure/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `package-no-netcore:Microsoft.WindowsAzure.ConfigurationManager` (refactor): 33 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Azure/Services/Environment/Configuration/AzureBlobShellSettingsManager.cs:L24, src/Orchard.Web/Modules/Orchard.Azure/Services/Environment/Configuration/DefaultPlatformConfigurationAccessor.cs:L22.
- `system-web` (refactor): 12 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Azure/Services/FileSystems/Media/AzureBlobStorageProvider.cs:L77. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.

### Orchard.Blogs (refactor)

- `aspnet-mvc` (refactor): 1217 lines in 67 units, e.g. src/Orchard.Web/Modules/Orchard.Blogs/Controllers/BlogAdminController.cs:L20, src/Orchard.Web/Modules/Orchard.Blogs/Controllers/BlogAdminController.cs:L30, src/Orchard.Web/Modules/Orchard.Blogs/Controllers/BlogAdminController.cs:L55. Replacement: ASP.NET Core MVC.
- `system-web` (refactor): 768 lines in 23 units, e.g. src/Orchard.Web/Modules/Orchard.Blogs/BlogPostLocalNavigationProvider.cs:L30, src/Orchard.Web/Modules/Orchard.Blogs/BlogsLocalizationExtensions/Handlers/BlogPostPartHandler.cs:L28, src/Orchard.Web/Modules/Orchard.Blogs/Controllers/BlogAdminController.cs:L180. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `razor` (refactor): 381 lines in 23 units, e.g. src/Orchard.Web/Modules/Orchard.Blogs/Views/Blog/List.cshtml:L1, src/Orchard.Web/Modules/Orchard.Blogs/Views/BlogAdmin/Create.cshtml:L1, src/Orchard.Web/Modules/Orchard.Blogs/Views/BlogAdmin/Edit.cshtml:L1.
- `config` (refactor): 98 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.Blogs/Content/Web.config:L1, src/Orchard.Web/Modules/Orchard.Blogs/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Blogs/Styles/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Caching (refactor)

- `unmapped-api:System.Runtime.Caching` (refactor): 71 lines in 10 units, e.g. src/Orchard.Web/Modules/Orchard.Caching/Services/DefaultCacheStorageProvider.cs:L10, src/Orchard.Web/Modules/Orchard.Caching/Services/DefaultCacheStorageProvider.cs:L23, src/Orchard.Web/Modules/Orchard.Caching/Services/DefaultCacheStorageProvider.cs:L29.
- `config` (refactor): 52 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Caching/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.CodeGeneration (refactor)

- `system-web` (refactor): 382 lines in 7 units, e.g. src/Orchard.Web/Modules/Orchard.CodeGeneration/Commands/CodeGenerationCommands.cs:L17, src/Orchard.Web/Modules/Orchard.CodeGeneration/Commands/CodeGenerationCommands.cs:L60, src/Orchard.Web/Modules/Orchard.CodeGeneration/Commands/CodeGenerationCommands.cs:L144. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 52 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.CodeGeneration/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Comments (refactor)

- `aspnet-mvc` (refactor): 682 lines in 31 units, e.g. src/Orchard.Web/Modules/Orchard.Comments/Controllers/AdminController.cs:L20, src/Orchard.Web/Modules/Orchard.Comments/Controllers/AdminController.cs:L28, src/Orchard.Web/Modules/Orchard.Comments/Controllers/AdminController.cs:L47. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 561 lines in 20 units, e.g. src/Orchard.Web/Modules/Orchard.Comments/Views/Admin/Details.cshtml:L1, src/Orchard.Web/Modules/Orchard.Comments/Views/Admin/Edit.cshtml:L1, src/Orchard.Web/Modules/Orchard.Comments/Views/Admin/Index.cshtml:L1.
- `system-web` (refactor): 153 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.Comments/Drivers/CommentPartDriver.cs:L53, src/Orchard.Web/Modules/Orchard.Comments/Drivers/CommentPartDriver.cs:L68, src/Orchard.Web/Modules/Orchard.Comments/Services/CommentService.cs:L295. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 86 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Comments/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Comments/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Comments/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Conditions (refactor)

- `config` (refactor): 55 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Conditions/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `system-web` (refactor): 39 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Conditions/Providers/UrlCondition.cs:L19. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.

### Orchard.ContentPermissions (refactor)

- `razor` (refactor): 280 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.ContentPermissions/Views/DefinitionTemplates/ContentPermissionsPartViewModel.cshtml:L1, src/Orchard.Web/Modules/Orchard.ContentPermissions/Views/DefinitionTemplates/SecurableContentItemsSettingsViewModel.cshtml:L1, src/Orchard.Web/Modules/Orchard.ContentPermissions/Views/EditorTemplates/Parts.ContentPermissions.cshtml:L1.
- `config` (refactor): 74 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.ContentPermissions/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.ContentPermissions/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.ContentPicker (refactor)

- `razor` (refactor): 542 lines in 13 units, e.g. src/Orchard.Web/Modules/Orchard.ContentPicker/Views/ContentPicker.Edit.cshtml:L1, src/Orchard.Web/Modules/Orchard.ContentPicker/Views/ContentPicker.SummaryAdmin.cshtml:L1, src/Orchard.Web/Modules/Orchard.ContentPicker/Views/ContentPicker.cshtml:L1.
- `system-web` (refactor): 189 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.ContentPicker/Controllers/AdminController.cs:L52, src/Orchard.Web/Modules/Orchard.ContentPicker/Services/ContentPickerNavigationProvider.cs:L27, src/Orchard.Web/Modules/Orchard.ContentPicker/Services/ContentPickerShapes.cs:L42. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `aspnet-mvc` (refactor): 169 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.ContentPicker/Controllers/AdminController.cs:L23, src/Orchard.Web/Modules/Orchard.ContentPicker/Controllers/AdminController.cs:L31, src/Orchard.Web/Modules/Orchard.ContentPicker/Controllers/AdminController.cs:L52. Replacement: ASP.NET Core MVC.
- `config` (refactor): 86 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.ContentPicker/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.ContentPicker/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.ContentPicker/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.ContentPreview (refactor)

- `razor` (refactor): 154 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.ContentPreview/Views/ContentPreview.Button.cshtml:L1, src/Orchard.Web/Modules/Orchard.ContentPreview/Views/Preview/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.ContentPreview/Views/Preview/Render.cshtml:L1.
- `config` (refactor): 74 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.ContentPreview/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.ContentPreview/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `aspnet-mvc` (refactor): 70 lines in 6 units, e.g. src/Orchard.Web/Modules/Orchard.ContentPreview/Controllers/PreviewController.cs:L14, src/Orchard.Web/Modules/Orchard.ContentPreview/Controllers/PreviewController.cs:L23, src/Orchard.Web/Modules/Orchard.ContentPreview/Controllers/PreviewController.cs:L41. Replacement: ASP.NET Core MVC.
- `system-web` (refactor): 34 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.ContentPreview/Controllers/PreviewController.cs:L43. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.

### Orchard.ContentTypes (refactor)

- `aspnet-mvc` (refactor): 799 lines in 34 units, e.g. src/Orchard.Web/Modules/Orchard.ContentTypes/Controllers/AdminController.cs:L22, src/Orchard.Web/Modules/Orchard.ContentTypes/Controllers/AdminController.cs:L31, src/Orchard.Web/Modules/Orchard.ContentTypes/Controllers/AdminController.cs:L52. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 670 lines in 25 units, e.g. src/Orchard.Web/Modules/Orchard.ContentTypes/Views/Admin/AddFieldTo.cshtml:L1, src/Orchard.Web/Modules/Orchard.ContentTypes/Views/Admin/AddPartsTo.cshtml:L1, src/Orchard.Web/Modules/Orchard.ContentTypes/Views/Admin/Create.cshtml:L1.
- `system-web` (refactor): 231 lines in 8 units, e.g. src/Orchard.Web/Modules/Orchard.ContentTypes/Extensions/MetadataExtensions.cs:L20, src/Orchard.Web/Modules/Orchard.ContentTypes/Extensions/MetadataExtensions.cs:L59, src/Orchard.Web/Modules/Orchard.ContentTypes/Extensions/MetadataExtensions.cs:L86. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 86 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.ContentTypes/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.ContentTypes/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.ContentTypes/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.CustomForms (refactor)

- `aspnet-mvc` (refactor): 412 lines in 14 units, e.g. src/Orchard.Web/Modules/Orchard.CustomForms/Activities/SelectCustomForm.cs:L24, src/Orchard.Web/Modules/Orchard.CustomForms/Controllers/AdminController.cs:L17, src/Orchard.Web/Modules/Orchard.CustomForms/Controllers/AdminController.cs:L22. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 312 lines in 7 units, e.g. src/Orchard.Web/Modules/Orchard.CustomForms/Views/Admin/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.CustomForms/Views/Admin/Item.cshtml:L1, src/Orchard.Web/Modules/Orchard.CustomForms/Views/EditorTemplates/Parts.CustomForm.Fields.cshtml:L1.
- `system-web` (refactor): 263 lines in 5 units, e.g. src/Orchard.Web/Modules/Orchard.CustomForms/Controllers/AdminController.cs:L38, src/Orchard.Web/Modules/Orchard.CustomForms/Controllers/ItemController.cs:L64, src/Orchard.Web/Modules/Orchard.CustomForms/Controllers/ItemController.cs:L155. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 86 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.CustomForms/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.CustomForms/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.CustomForms/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Dashboards (refactor)

- `razor` (refactor): 154 lines in 7 units, e.g. src/Orchard.Web/Modules/Orchard.Dashboards/Views/Content.Dashboard.cshtml:L1, src/Orchard.Web/Modules/Orchard.Dashboards/Views/Dashboard/Edit.cshtml:L1, src/Orchard.Web/Modules/Orchard.Dashboards/Views/Dashboard/List.cshtml:L1.
- `aspnet-mvc` (refactor): 147 lines in 10 units, e.g. src/Orchard.Web/Modules/Orchard.Dashboards/Controllers/DashboardController.cs:L14, src/Orchard.Web/Modules/Orchard.Dashboards/Controllers/DashboardController.cs:L21, src/Orchard.Web/Modules/Orchard.Dashboards/Controllers/DashboardController.cs:L30. Replacement: ASP.NET Core MVC.
- `config` (refactor): 75 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Dashboards/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Dashboards/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `system-web` (refactor): 53 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Dashboards/Routes.cs:L10. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.

### Orchard.DesignerTools (refactor)

- `razor` (refactor): 262 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.DesignerTools/Views/EditorTemplates/Parts/ShapeTracing.ShapeTracingSiteSettings.cshtml:L1, src/Orchard.Web/Modules/Orchard.DesignerTools/Views/ShapeTracingMeta.cshtml:L1, src/Orchard.Web/Modules/Orchard.DesignerTools/Views/ShapeTracingTemplates.cshtml:L1.
- `aspnet-mvc` (refactor): 122 lines in 12 units, e.g. src/Orchard.Web/Modules/Orchard.DesignerTools/Controllers/AlternateController.cs:L11, src/Orchard.Web/Modules/Orchard.DesignerTools/Controllers/AlternateController.cs:L17, src/Orchard.Web/Modules/Orchard.DesignerTools/Controllers/AlternateController.cs:L27. Replacement: ASP.NET Core MVC.
- `system-web` (refactor): 102 lines in 5 units, e.g. src/Orchard.Web/Modules/Orchard.DesignerTools/Controllers/AlternateController.cs:L27, src/Orchard.Web/Modules/Orchard.DesignerTools/Services/ObjectDumper.cs:L408, src/Orchard.Web/Modules/Orchard.DesignerTools/Services/ShapeTracingFactory.cs:L39. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 87 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.DesignerTools/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.DesignerTools/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.DesignerTools/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.DynamicForms (refactor)

- `razor` (refactor): 1438 lines in 67 units, e.g. src/Orchard.Web/Modules/Orchard.DynamicForms/Views/Activity-DynamicFormSubmitted.cshtml:L1, src/Orchard.Web/Modules/Orchard.DynamicForms/Views/Admin/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.DynamicForms/Views/AutoLabelScript.cshtml:L1.
- `aspnet-mvc` (refactor): 1165 lines in 61 units, e.g. src/Orchard.Web/Modules/Orchard.DynamicForms/Activities/DynamicFormValidatingActivity.cs:L31, src/Orchard.Web/Modules/Orchard.DynamicForms/Controllers/AdminController.cs:L9, src/Orchard.Web/Modules/Orchard.DynamicForms/Controllers/AdminController.cs:L12. Replacement: ASP.NET Core MVC.
- `system-web` (refactor): 152 lines in 6 units, e.g. src/Orchard.Web/Modules/Orchard.DynamicForms/Controllers/FormController.cs:L44, src/Orchard.Web/Modules/Orchard.DynamicForms/Controllers/SubmissionAdminController.cs:L59, src/Orchard.Web/Modules/Orchard.DynamicForms/Controllers/SubmissionAdminController.cs:L71. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 89 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.DynamicForms/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.DynamicForms/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.DynamicForms/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Email (refactor)

- `aspnet-mvc` (refactor): 330 lines in 8 units, e.g. src/Orchard.Web/Modules/Orchard.Email/Controllers/EmailAdminController.cs:L13, src/Orchard.Web/Modules/Orchard.Email/Controllers/EmailAdminController.cs:L19, src/Orchard.Web/Modules/Orchard.Email/Controllers/EmailAdminController.cs:L28. Replacement: ASP.NET Core MVC.
- `config` (refactor): 313 lines in 6 units, e.g. src/Orchard.Web/Modules/Orchard.Email/Handlers/SmtpSettingsPartHandler.cs:L38, src/Orchard.Web/Modules/Orchard.Email/Models/SmtpSettingsPart.cs:L96, src/Orchard.Web/Modules/Orchard.Email/Services/SmtpMessageChannel.cs:L50. Replacement: appsettings.json + IConfiguration.
- `unmapped-api:System.Net.Configuration` (refactor): 190 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Email/Models/SmtpSettingsPart.cs:L96, src/Orchard.Web/Modules/Orchard.Email/Services/SmtpMessageChannel.cs:L50, src/Orchard.Web/Modules/Orchard.Email/Services/SmtpMessageChannel.cs:L160.
- `razor` (refactor): 162 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Email/Views/Activity-SendEmail.cshtml:L1, src/Orchard.Web/Modules/Orchard.Email/Views/EditorTemplates/Parts/SmtpSettings.cshtml:L1, src/Orchard.Web/Modules/Orchard.Email/Views/Template.Smtp.Wrapper.cshtml:L1.
- `system-web` (refactor): 12 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Email/Services/MissingSettingsBanner.cs:L23. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.

### Orchard.Fields (refactor)

- `razor` (refactor): 693 lines in 18 units, e.g. src/Orchard.Web/Modules/Orchard.Fields/Views/DefinitionTemplates/BooleanFieldSettings.cshtml:L1, src/Orchard.Web/Modules/Orchard.Fields/Views/DefinitionTemplates/DateTimeFieldSettings.cshtml:L1, src/Orchard.Web/Modules/Orchard.Fields/Views/DefinitionTemplates/EnumerationFieldSettings.cshtml:L1.
- `config` (refactor): 74 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Fields/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Fields/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Forms (refactor)

- `aspnet-mvc` (refactor): 407 lines in 18 units, e.g. src/Orchard.Web/Modules/Orchard.Forms/Services/DefaultFormManager.cs:L51, src/Orchard.Web/Modules/Orchard.Forms/Services/DefaultFormManager.cs:L101, src/Orchard.Web/Modules/Orchard.Forms/Services/FormParametersHelper.cs:L104. Replacement: ASP.NET Core MVC.
- `system-web` (refactor): 223 lines in 14 units, e.g. src/Orchard.Web/Modules/Orchard.Forms/Shapes/EditorShapes.cs:L85, src/Orchard.Web/Modules/Orchard.Forms/Shapes/EditorShapes.cs:L188, src/Orchard.Web/Modules/Orchard.Forms/Shapes/EditorShapes.cs:L205. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 78 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Forms/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Forms/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Forms/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Glimpse (refactor)

- `package-no-netcore:Glimpse` (refactor): 939 lines in 90 units, e.g. src/Orchard.Web/Modules/Orchard.Glimpse/AlternateImplementation/GlimpseAuthorizerDecorator.cs:L23, src/Orchard.Web/Modules/Orchard.Glimpse/AlternateImplementation/GlimpseAuthorizerDecorator.cs:L34, src/Orchard.Web/Modules/Orchard.Glimpse/AlternateImplementation/GlimpseAuthorizerDecorator.cs:L46.
- `system-web` (refactor): 204 lines in 8 units, e.g. src/Orchard.Web/Modules/Orchard.Glimpse/ADO/GlimpseConnectionProvider.cs:L7, src/Orchard.Web/Modules/Orchard.Glimpse/AlternateImplementation/GlimpseDisplayManager.cs:L55, src/Orchard.Web/Modules/Orchard.Glimpse/AlternateImplementation/GlimpseDisplayManager.cs:L212. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `aspnet-mvc` (refactor): 102 lines in 5 units, e.g. src/Orchard.Web/Modules/Orchard.Glimpse/AlternateImplementation/GlimpseLayerEvaluationService.cs:L18, src/Orchard.Web/Modules/Orchard.Glimpse/AlternateImplementation/GlimpseLayerEvaluationService.cs:L29, src/Orchard.Web/Modules/Orchard.Glimpse/AlternateImplementation/GlimpseWidgetContentManagerDecorator.cs:L15. Replacement: ASP.NET Core MVC.
- `config` (refactor): 100 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Glimpse/GlimpseExtensions/WhitelistedIpAddressesSecurityPolicy.cs:L11, src/Orchard.Web/Modules/Orchard.Glimpse/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `package-no-netcore:Glimpse.Ado` (refactor): 8 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Glimpse/ADO/GlimpseDriver.cs:L27, src/Orchard.Web/Modules/Orchard.Glimpse/ADO/GlimpseDriver.cs:L32.

### Orchard.ImageEditor (refactor)

- `razor` (refactor): 650 lines in 13 units, e.g. src/Orchard.Web/Modules/Orchard.ImageEditor/Views/Admin/Edit.cshtml:L1, src/Orchard.Web/Modules/Orchard.ImageEditor/Views/Content-ImageEditor.cshtml:L1, src/Orchard.Web/Modules/Orchard.ImageEditor/Views/Parts/Image.Editor.Crop.cshtml:L1.
- `aspnet-mvc` (refactor): 146 lines in 6 units, e.g. src/Orchard.Web/Modules/Orchard.ImageEditor/Controllers/AdminController.cs:L18, src/Orchard.Web/Modules/Orchard.ImageEditor/Controllers/AdminController.cs:L23, src/Orchard.Web/Modules/Orchard.ImageEditor/Controllers/AdminController.cs:L31. Replacement: ASP.NET Core MVC.
- `config` (refactor): 87 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.ImageEditor/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.ImageEditor/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.ImageEditor/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.ImportExport (refactor)

- `razor` (refactor): 190 lines in 5 units, e.g. src/Orchard.Web/Modules/Orchard.ImportExport/Views/Admin/Export.cshtml:L1, src/Orchard.Web/Modules/Orchard.ImportExport/Views/Admin/Import.cshtml:L1, src/Orchard.Web/Modules/Orchard.ImportExport/Views/Admin/ImportResult.cshtml:L1.
- `system-web` (refactor): 163 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.ImportExport/Providers/ExportActions/BuildRecipeAction.cs:L41, src/Orchard.Web/Modules/Orchard.ImportExport/Providers/ImportActions/ExecuteRecipeAction.cs:L73, src/Orchard.Web/Modules/Orchard.ImportExport/Providers/ImportActions/ExecuteRecipeAction.cs:L165. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `aspnet-mvc` (refactor): 133 lines in 9 units, e.g. src/Orchard.Web/Modules/Orchard.ImportExport/Controllers/AdminController.cs:L13, src/Orchard.Web/Modules/Orchard.ImportExport/Controllers/AdminController.cs:L21, src/Orchard.Web/Modules/Orchard.ImportExport/Controllers/AdminController.cs:L42. Replacement: ASP.NET Core MVC.
- `config` (refactor): 74 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.ImportExport/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.ImportExport/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Indexing (refactor)

- `aspnet-mvc` (refactor): 148 lines in 8 units, e.g. src/Orchard.Web/Modules/Orchard.Indexing/Controllers/AdminController.cs:L14, src/Orchard.Web/Modules/Orchard.Indexing/Controllers/AdminController.cs:L19, src/Orchard.Web/Modules/Orchard.Indexing/Controllers/AdminController.cs:L35. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 137 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.Indexing/Views/Admin/Create.cshtml:L1, src/Orchard.Web/Modules/Orchard.Indexing/Views/Admin/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.Indexing/Views/DefinitionTemplates/FieldIndexing.cshtml:L1.
- `config` (refactor): 62 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Indexing/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.JobsQueue (refactor)

- `razor` (refactor): 108 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.JobsQueue/Views/Admin/Details.cshtml:L1, src/Orchard.Web/Modules/Orchard.JobsQueue/Views/Admin/List.cshtml:L1, src/Orchard.Web/Modules/Orchard.JobsQueue/Views/EditorTemplates/Parts/JobsQueueSettings.cshtml:L1.
- `aspnet-mvc` (refactor): 94 lines in 8 units, e.g. src/Orchard.Web/Modules/Orchard.JobsQueue/Controllers/AdminController.cs:L16, src/Orchard.Web/Modules/Orchard.JobsQueue/Controllers/AdminController.cs:L24, src/Orchard.Web/Modules/Orchard.JobsQueue/Controllers/AdminController.cs:L39. Replacement: ASP.NET Core MVC.
- `config` (refactor): 87 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.JobsQueue/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.JobsQueue/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.JobsQueue/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Layouts (refactor)

- `razor` (refactor): 1464 lines in 95 units, e.g. src/Orchard.Web/Modules/Orchard.Layouts/Views/BlueprintAdmin/Browse.cshtml:L1, src/Orchard.Web/Modules/Orchard.Layouts/Views/BlueprintAdmin/Create.cshtml:L1, src/Orchard.Web/Modules/Orchard.Layouts/Views/BlueprintAdmin/Edit.cshtml:L1.
- `aspnet-mvc` (refactor): 1102 lines in 56 units, e.g. src/Orchard.Web/Modules/Orchard.Layouts/Controllers/BlueprintAdminController.cs:L20, src/Orchard.Web/Modules/Orchard.Layouts/Controllers/BlueprintAdminController.cs:L31, src/Orchard.Web/Modules/Orchard.Layouts/Controllers/BlueprintAdminController.cs:L57. Replacement: ASP.NET Core MVC.
- `system-web` (refactor): 822 lines in 35 units, e.g. src/Orchard.Web/Modules/Orchard.Layouts/Controllers/BlueprintAdminController.cs:L166, src/Orchard.Web/Modules/Orchard.Layouts/Controllers/BlueprintAdminController.cs:L257, src/Orchard.Web/Modules/Orchard.Layouts/Controllers/BlueprintAdminController.cs:L275. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 126 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.Layouts/Images/Web.config:L1, src/Orchard.Web/Modules/Orchard.Layouts/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Layouts/Styles/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Lists (refactor)

- `aspnet-mvc` (refactor): 676 lines in 25 units, e.g. src/Orchard.Web/Modules/Orchard.Lists/Controllers/AdminController.cs:L30, src/Orchard.Web/Modules/Orchard.Lists/Controllers/AdminController.cs:L39, src/Orchard.Web/Modules/Orchard.Lists/Controllers/AdminController.cs:L63. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 375 lines in 17 units, e.g. src/Orchard.Web/Modules/Orchard.Lists/Views/Admin/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.Lists/Views/Admin/List.cshtml:L1, src/Orchard.Web/Modules/Orchard.Lists/Views/Admin/SelectType.cshtml:L1.
- `system-web` (refactor): 132 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.Lists/Controllers/AdminController.cs:L110, src/Orchard.Web/Modules/Orchard.Lists/Controllers/AdminController.cs:L283, src/Orchard.Web/Modules/Orchard.Lists/Handlers/ContainerPartHandler.cs:L10. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 86 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Lists/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Lists/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Lists/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Localization (refactor)

- `razor` (refactor): 407 lines in 11 units, e.g. src/Orchard.Web/Modules/Orchard.Localization/Views/AdminCultureSelector.cshtml:L1, src/Orchard.Web/Modules/Orchard.Localization/Views/DefinitionTemplates/LocalizationCultureNeutralitySettings.cshtml:L1, src/Orchard.Web/Modules/Orchard.Localization/Views/EditorTemplates/Parts/Localization.ContentTranslations.Edit.cshtml:L1.
- `system-web` (refactor): 272 lines in 13 units, e.g. src/Orchard.Web/Modules/Orchard.Localization/Controllers/AdminController.cs:L39, src/Orchard.Web/Modules/Orchard.Localization/Controllers/UserCultureSelectorController.cs:L29, src/Orchard.Web/Modules/Orchard.Localization/Selectors/BrowserCultureSelector.cs:L21. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `aspnet-mvc` (refactor): 262 lines in 18 units, e.g. src/Orchard.Web/Modules/Orchard.Localization/Controllers/AdminController.cs:L13, src/Orchard.Web/Modules/Orchard.Localization/Controllers/AdminController.cs:L20, src/Orchard.Web/Modules/Orchard.Localization/Controllers/AdminController.cs:L39. Replacement: ASP.NET Core MVC.
- `config` (refactor): 74 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Localization/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Localization/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `package-no-netcore:Orchard.MSTranslitTools` (refactor): 24 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Localization/Services/TransliterationService.cs:L24, src/Orchard.Web/Modules/Orchard.Localization/Services/TransliterationService.cs:L76.

### Orchard.Media (refactor)

- `aspnet-mvc` (refactor): 408 lines in 20 units, e.g. src/Orchard.Web/Modules/Orchard.Media/Controllers/AdminController.cs:L15, src/Orchard.Web/Modules/Orchard.Media/Controllers/AdminController.cs:L20, src/Orchard.Web/Modules/Orchard.Media/Controllers/AdminController.cs:L33. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 345 lines in 7 units, e.g. src/Orchard.Web/Modules/Orchard.Media/Views/Admin/Add.cshtml:L1, src/Orchard.Web/Modules/Orchard.Media/Views/Admin/Create.cshtml:L1, src/Orchard.Web/Modules/Orchard.Media/Views/Admin/Edit.cshtml:L1.
- `system-web` (refactor): 111 lines in 8 units, e.g. src/Orchard.Web/Modules/Orchard.Media/Controllers/AdminController.cs:L228, src/Orchard.Web/Modules/Orchard.Media/Controllers/AdminController.cs:L263, src/Orchard.Web/Modules/Orchard.Media/Services/IMediaService.cs:L92. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 86 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Media/Content/Web.config:L1, src/Orchard.Web/Modules/Orchard.Media/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Media/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.MediaLibrary.WebSearch (refactor)

- `razor` (refactor): 327 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Views/EditorTemplates/Parts/WebSearch.BingWebSearchSettings.cshtml:L1, src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Views/EditorTemplates/Parts/WebSearch.GoogleWebSearchSettings.cshtml:L1, src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Views/EditorTemplates/Parts/WebSearch.PixabayWebSearchSettings.cshtml:L1.
- `aspnet-mvc` (refactor): 148 lines in 5 units, e.g. src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Controllers/WebSearchController.cs:L17, src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Controllers/WebSearchController.cs:L25, src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Controllers/WebSearchController.cs:L41. Replacement: ASP.NET Core MVC.
- `config` (refactor): 102 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `aspnet-webapi` (refactor): 28 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Controllers/Api/WebSearchApiController.cs:L10, src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Controllers/Api/WebSearchApiController.cs:L15, src/Orchard.Web/Modules/Orchard.MediaLibrary.WebSearch/Controllers/Api/WebSearchApiController.cs:L21. Replacement: ASP.NET Core controllers.

### Orchard.MediaLibrary (refactor)

- `razor` (refactor): 1535 lines in 68 units, e.g. src/Orchard.Web/Modules/Orchard.MediaLibrary/Views/Admin/ChildFolders.cshtml:L1, src/Orchard.Web/Modules/Orchard.MediaLibrary/Views/Admin/Import.cshtml:L1, src/Orchard.Web/Modules/Orchard.MediaLibrary/Views/Admin/Index.cshtml:L1.
- `aspnet-mvc` (refactor): 1344 lines in 41 units, e.g. src/Orchard.Web/Modules/Orchard.MediaLibrary/Controllers/AdminController.cs:L22, src/Orchard.Web/Modules/Orchard.MediaLibrary/Controllers/AdminController.cs:L30, src/Orchard.Web/Modules/Orchard.MediaLibrary/Controllers/AdminController.cs:L51. Replacement: ASP.NET Core MVC.
- `system-web` (refactor): 390 lines in 9 units, e.g. src/Orchard.Web/Modules/Orchard.MediaLibrary/Controllers/AdminController.cs:L195, src/Orchard.Web/Modules/Orchard.MediaLibrary/Controllers/ClientStorageController.cs:L75, src/Orchard.Web/Modules/Orchard.MediaLibrary/Controllers/ClientStorageController.cs:L154. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `system-drawing` (refactor): 143 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.MediaLibrary/Factories/ImageFactory.cs:L22, src/Orchard.Web/Modules/Orchard.MediaLibrary/Handlers/MediaPartHandler.cs:L22. Replacement: System.Drawing.Common (Windows only) or ImageSharp/SkiaSharp.
- `config` (refactor): 87 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.MediaLibrary/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.MediaLibrary/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.MediaLibrary/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.MediaPicker (refactor)

- `razor` (refactor): 737 lines in 10 units, e.g. src/Orchard.Web/Modules/Orchard.MediaPicker/Views/Admin/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.MediaPicker/Views/Admin/Tab_Gallery.cshtml:L1, src/Orchard.Web/Modules/Orchard.MediaPicker/Views/Admin/Tab_Url.cshtml:L1.
- `config` (refactor): 98 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.MediaPicker/Content/Web.config:L1, src/Orchard.Web/Modules/Orchard.MediaPicker/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.MediaPicker/Styles/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `aspnet-mvc` (refactor): 67 lines in 8 units, e.g. src/Orchard.Web/Modules/Orchard.MediaPicker/AdminFilter.cs:L7, src/Orchard.Web/Modules/Orchard.MediaPicker/AdminFilter.cs:L11, src/Orchard.Web/Modules/Orchard.MediaPicker/AdminFilter.cs:L16. Replacement: ASP.NET Core MVC.
- `system-web` (refactor): 18 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.MediaPicker/Controllers/AdminController.cs:L38. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.

### Orchard.MediaProcessing (refactor)

- `aspnet-mvc` (refactor): 477 lines in 20 units, e.g. src/Orchard.Web/Modules/Orchard.MediaProcessing/Controllers/AdminController.cs:L22, src/Orchard.Web/Modules/Orchard.MediaProcessing/Controllers/AdminController.cs:L29, src/Orchard.Web/Modules/Orchard.MediaProcessing/Controllers/AdminController.cs:L49. Replacement: ASP.NET Core MVC.
- `system-web` (refactor): 246 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.MediaProcessing/Controllers/AdminController.cs:L49, src/Orchard.Web/Modules/Orchard.MediaProcessing/Services/ImageProfileManager.cs:L71, src/Orchard.Web/Modules/Orchard.MediaProcessing/Services/ImageProfileManager.cs:L242. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `razor` (refactor): 213 lines in 8 units, e.g. src/Orchard.Web/Modules/Orchard.MediaProcessing/Views/Admin/Edit.cshtml:L1, src/Orchard.Web/Modules/Orchard.MediaProcessing/Views/Admin/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.MediaProcessing/Views/Admin/Preview.cshtml:L1.
- `package-no-netcore:ImageResizer` (refactor): 90 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.MediaProcessing/Providers/Filters/FormatFilter.cs:L32, src/Orchard.Web/Modules/Orchard.MediaProcessing/Providers/Filters/ResizeFilter.cs:L33.
- `config` (refactor): 86 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.MediaProcessing/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.MediaProcessing/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.MediaProcessing/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `system-drawing` (refactor): 68 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.MediaProcessing/Providers/Filters/ResizeFilter.cs:L33. Replacement: System.Drawing.Common (Windows only) or ImageSharp/SkiaSharp.

### Orchard.MessageBus (refactor)

- `system-web` (refactor): 234 lines in 13 units, e.g. src/Orchard.Web/Modules/Orchard.MessageBus/Brokers/SqlServer/Worker.cs:L21, src/Orchard.Web/Modules/Orchard.MessageBus/Brokers/SqlServer/Worker.cs:L36, src/Orchard.Web/Modules/Orchard.MessageBus/Brokers/SqlServer/Worker.cs:L54. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `sqlclient` (refactor): 167 lines in 8 units, e.g. src/Orchard.Web/Modules/Orchard.MessageBus/Brokers/SqlServer/SqlServerBroker.cs:L51, src/Orchard.Web/Modules/Orchard.MessageBus/Brokers/SqlServer/SqlServerBroker.cs:L127, src/Orchard.Web/Modules/Orchard.MessageBus/Brokers/SqlServer/Worker.cs:L21. Replacement: Microsoft.Data.SqlClient.
- `config` (refactor): 76 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.MessageBus/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.MessageBus/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.MessageBus/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `aspnet-mvc` (refactor): 73 lines in 13 units, e.g. src/Orchard.Web/Modules/Orchard.MessageBus/Services/SqlServerServiceBrokerFeatureGuard.cs:L23, src/Orchard.Web/Modules/Orchard.MessageBus/Services/SqlServerServiceBrokerFeatureGuard.cs:L34, src/Orchard.Web/Modules/Orchard.MessageBus/Services/SqlServerServiceBrokerFeatureGuard.cs:L46. Replacement: ASP.NET Core MVC.

### Orchard.Migrations (refactor)

- `config` (refactor): 52 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Migrations/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Modules (refactor)

- `razor` (refactor): 264 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.Modules/Views/Admin/Features.cshtml:L1, src/Orchard.Web/Modules/Orchard.Modules/Views/Admin/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.Modules/Views/EditorTemplates/BuilderSteps/Feature.cshtml:L1.
- `aspnet-mvc` (refactor): 216 lines in 8 units, e.g. src/Orchard.Web/Modules/Orchard.Modules/Controllers/AdminController.cs:L26, src/Orchard.Web/Modules/Orchard.Modules/Controllers/AdminController.cs:L36, src/Orchard.Web/Modules/Orchard.Modules/Controllers/AdminController.cs:L66. Replacement: ASP.NET Core MVC.
- `config` (refactor): 97 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.Modules/Content/Web.config:L1, src/Orchard.Web/Modules/Orchard.Modules/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Modules/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `system-web` (refactor): 19 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Modules/Data/Migration/DataMigrationNotificationProvider.cs:L35, src/Orchard.Web/Modules/Orchard.Modules/Events/IExtensionDisplayEventHandler.cs:L13. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.

### Orchard.MultiTenancy (refactor)

- `aspnet-mvc` (refactor): 346 lines in 14 units, e.g. src/Orchard.Web/Modules/Orchard.MultiTenancy/Controllers/AdminController.cs:L15, src/Orchard.Web/Modules/Orchard.MultiTenancy/Controllers/AdminController.cs:L21, src/Orchard.Web/Modules/Orchard.MultiTenancy/Controllers/AdminController.cs:L35. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 335 lines in 8 units, e.g. src/Orchard.Web/Modules/Orchard.MultiTenancy/Views/Admin/Add.cshtml:L1, src/Orchard.Web/Modules/Orchard.MultiTenancy/Views/Admin/DisplayTemplates/ActionsForDisabled.cshtml:L1, src/Orchard.Web/Modules/Orchard.MultiTenancy/Views/Admin/DisplayTemplates/ActionsForInvalid.cshtml:L1.
- `config` (refactor): 97 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.MultiTenancy/Content/Web.config:L1, src/Orchard.Web/Modules/Orchard.MultiTenancy/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.MultiTenancy/Styles/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `system-web` (refactor): 47 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.MultiTenancy/Extensions/UrlHelperExtensions.cs:L10, src/Orchard.Web/Modules/Orchard.MultiTenancy/Routes.cs:L10. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `sqlclient` (refactor): 18 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.MultiTenancy/Annotations/SqlDatabaseConnectionStringAttribute.cs:L8. Replacement: Microsoft.Data.SqlClient.
- `package-no-netcore:Autofac` (refactor): 11 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.MultiTenancy/Services/TenantService.cs:L114.

### Orchard.OpenId (refactor)

- `aspnet-mvc` (refactor): 510 lines in 29 units, e.g. src/Orchard.Web/Modules/Orchard.OpenId/Controllers/AccountController.cs:L20, src/Orchard.Web/Modules/Orchard.OpenId/Controllers/AccountController.cs:L31, src/Orchard.Web/Modules/Orchard.OpenId/Controllers/AccountController.cs:L52. Replacement: ASP.NET Core MVC.
- `owin` (refactor): 357 lines in 16 units, e.g. src/Orchard.Web/Modules/Orchard.OpenId/Controllers/AccountController.cs:L94, src/Orchard.Web/Modules/Orchard.OpenId/Controllers/AccountController.cs:L118, src/Orchard.Web/Modules/Orchard.OpenId/OwinMiddlewares/ActiveDirectoryFederationServices.cs:L23. Replacement: ASP.NET Core middleware.
- `system-web` (refactor): 312 lines in 11 units, e.g. src/Orchard.Web/Modules/Orchard.OpenId/Controllers/AccountController.cs:L52, src/Orchard.Web/Modules/Orchard.OpenId/Controllers/AccountController.cs:L94, src/Orchard.Web/Modules/Orchard.OpenId/Controllers/AccountController.cs:L118. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `razor` (refactor): 243 lines in 9 units, e.g. src/Orchard.Web/Modules/Orchard.OpenId/Views/Account/AccessDenied.cshtml:L1, src/Orchard.Web/Modules/Orchard.OpenId/Views/Account/Error.cshtml:L1, src/Orchard.Web/Modules/Orchard.OpenId/Views/Account/Logon.cshtml:L1.
- `package-no-netcore:Microsoft.IdentityModel.Clients.ActiveDirectory` (refactor): 208 lines in 11 units, e.g. src/Orchard.Web/Modules/Orchard.OpenId/OwinMiddlewares/AzureActiveDirectory.cs:L51, src/Orchard.Web/Modules/Orchard.OpenId/OwinMiddlewares/AzureActiveDirectory.cs:L162, src/Orchard.Web/Modules/Orchard.OpenId/OwinMiddlewares/AzureActiveDirectory.cs:L171.
- `config` (refactor): 124 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.OpenId/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.OpenId/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.OpenId/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `package-no-netcore:Microsoft.Azure.ActiveDirectory.GraphClient` (refactor): 10 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.OpenId/Services/AzureActiveDirectory/AzureActiveDirectoryService.cs:L25, src/Orchard.Web/Modules/Orchard.OpenId/Services/AzureActiveDirectory/IAzureActiveDirectoryService.cs:L13.

### Orchard.OutputCache (refactor)

- `aspnet-mvc` (refactor): 1136 lines in 37 units, e.g. src/Orchard.Web/Modules/Orchard.OutputCache/Controllers/AdminController.cs:L18, src/Orchard.Web/Modules/Orchard.OutputCache/Controllers/AdminController.cs:L25, src/Orchard.Web/Modules/Orchard.OutputCache/Controllers/AdminController.cs:L40. Replacement: ASP.NET Core MVC.
- `system-web` (refactor): 804 lines in 25 units, e.g. src/Orchard.Web/Modules/Orchard.OutputCache/Controllers/AdminController.cs:L40, src/Orchard.Web/Modules/Orchard.OutputCache/Filters/OutputCacheFilter.cs:L86, src/Orchard.Web/Modules/Orchard.OutputCache/Filters/OutputCacheFilter.cs:L195. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `razor` (refactor): 169 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.OutputCache/Views/Admin/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.OutputCache/Views/Statistics/Index.cshtml:L1.
- `package-no-netcore:Autofac` (refactor): 97 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.OutputCache/Controllers/AdminController.cs:L18, src/Orchard.Web/Modules/Orchard.OutputCache/Controllers/AdminController.cs:L25, src/Orchard.Web/Modules/Orchard.OutputCache/Controllers/AdminController.cs:L40.
- `config` (refactor): 86 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.OutputCache/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.OutputCache/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.OutputCache/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `binaryformatter` (refactor): 24 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.OutputCache/Services/FileSystemOutputCacheProvider.cs:L237, src/Orchard.Web/Modules/Orchard.OutputCache/Services/FileSystemOutputCacheProvider.cs:L256. Replacement: System.Text.Json or a safe serializer (BinaryFormatter is removed).

### Orchard.Packaging (refactor)

- `unmapped-api:System.Data.Services.Common` (refactor): 855 lines in 78 units, e.g. src/Orchard.Web/Modules/Orchard.Packaging/Service References/GalleryServer/Reference.cs:L119, src/Orchard.Web/Modules/Orchard.Packaging/Service References/GalleryServer/Reference.cs:L140, src/Orchard.Web/Modules/Orchard.Packaging/Service References/GalleryServer/Reference.cs:L180.
- `package-no-netcore:Orchard.NuGet.Core` (refactor): 720 lines in 56 units, e.g. src/Orchard.Web/Modules/Orchard.Packaging/Controllers/PackagingServicesController.cs:L130, src/Orchard.Web/Modules/Orchard.Packaging/Controllers/PackagingServicesController.cs:L174, src/Orchard.Web/Modules/Orchard.Packaging/Extensions/PackageExtensions.cs:L13.
- `aspnet-mvc` (refactor): 680 lines in 29 units, e.g. src/Orchard.Web/Modules/Orchard.Packaging/Controllers/GalleryController.cs:L28, src/Orchard.Web/Modules/Orchard.Packaging/Controllers/GalleryController.cs:L37, src/Orchard.Web/Modules/Orchard.Packaging/Controllers/GalleryController.cs:L59. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 564 lines in 10 units, e.g. src/Orchard.Web/Modules/Orchard.Packaging/Views/Gallery/AddSource.cshtml:L1, src/Orchard.Web/Modules/Orchard.Packaging/Views/Gallery/Modules.cshtml:L1, src/Orchard.Web/Modules/Orchard.Packaging/Views/Gallery/Sources.cshtml:L1.
- `system-web` (refactor): 258 lines in 7 units, e.g. src/Orchard.Web/Modules/Orchard.Packaging/Commands/PackagingCommands.cs:L12, src/Orchard.Web/Modules/Orchard.Packaging/Commands/PackagingCommands.cs:L69, src/Orchard.Web/Modules/Orchard.Packaging/Commands/PackagingCommands.cs:L95. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `unmapped-api:System.Data.Services.Client` (refactor): 135 lines in 9 units, e.g. src/Orchard.Web/Modules/Orchard.Packaging/Service References/GalleryServer/Reference.cs:L19, src/Orchard.Web/Modules/Orchard.Packaging/Service References/GalleryServer/Reference.cs:L24, src/Orchard.Web/Modules/Orchard.Packaging/Service References/GalleryServer/Reference.cs:L32.
- `config` (refactor): 87 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Packaging/Content/Web.config:L1, src/Orchard.Web/Modules/Orchard.Packaging/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Packaging/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Pages (refactor)

- `config` (refactor): 66 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Pages/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Pages/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `system-web` (refactor): 4 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Pages/Commands/PageCommands.cs:L228. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.

### Orchard.Projections (refactor)

- `aspnet-mvc` (refactor): 2439 lines in 72 units, e.g. src/Orchard.Web/Modules/Orchard.Projections/Controllers/AdminController.cs:L24, src/Orchard.Web/Modules/Orchard.Projections/Controllers/AdminController.cs:L32, src/Orchard.Web/Modules/Orchard.Projections/Controllers/AdminController.cs:L53. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 1333 lines in 19 units, e.g. src/Orchard.Web/Modules/Orchard.Projections/Views/Admin/Edit.cshtml:L1, src/Orchard.Web/Modules/Orchard.Projections/Views/Admin/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.Projections/Views/Admin/Preview.cshtml:L1.
- `system-web` (refactor): 367 lines in 5 units, e.g. src/Orchard.Web/Modules/Orchard.Projections/Controllers/AdminController.cs:L53, src/Orchard.Web/Modules/Orchard.Projections/Controllers/BindingController.cs:L43, src/Orchard.Web/Modules/Orchard.Projections/Drivers/ProjectionPartDriver.cs:L63. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 86 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Projections/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Projections/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Projections/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Projections.Tests (refactor)

- `package-no-netcore:NUnit` (refactor): 224 lines in 17 units, e.g. src/Orchard.Web/Modules/Orchard.Projections/Tests/Services/FieldIndexServiceTests.cs:L27, src/Orchard.Web/Modules/Orchard.Projections/Tests/Services/FieldIndexServiceTests.cs:L33, src/Orchard.Web/Modules/Orchard.Projections/Tests/Services/FieldIndexServiceTests.cs:L57.
- `package-no-netcore:Autofac` (refactor): 68 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.Projections/Tests/Services/FieldIndexServiceTests.cs:L33, src/Orchard.Web/Modules/Orchard.Projections/Tests/Services/FieldIndexServiceTests.cs:L57, src/Orchard.Web/Modules/Orchard.Projections/Tests/Services/FieldIndexStorageTests.cs:L41.
- `package-no-netcore:Moq` (refactor): 47 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Projections/Tests/Services/FieldIndexServiceTests.cs:L33, src/Orchard.Web/Modules/Orchard.Projections/Tests/Services/FieldIndexStorageTests.cs:L41.
- `config` (refactor): 11 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Projections/Tests/app.config:L1. Replacement: appsettings.json + IConfiguration.
- human review: binary-only reference System.Data.SqlServerCe (lib/sqlce/System.Data.SqlServerCe.dll)

### Orchard.PublishLater (refactor)

- `razor` (refactor): 121 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.PublishLater/Views/EditorTemplates/Parts/PublishLater.cshtml:L1, src/Orchard.Web/Modules/Orchard.PublishLater/Views/Parts/PublishLater.Metadata.Summary.cshtml:L1, src/Orchard.Web/Modules/Orchard.PublishLater/Views/Parts/PublishLater.Metadata.SummaryAdmin.cshtml:L1.
- `config` (refactor): 74 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.PublishLater/Content/Web.config:L1, src/Orchard.Web/Modules/Orchard.PublishLater/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `system-web` (refactor): 43 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.PublishLater/Drivers/PublishLaterPartDriver.cs:L91. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.

### Orchard.Recipes (refactor)

- `razor` (refactor): 183 lines in 5 units, e.g. src/Orchard.Web/Modules/Orchard.Recipes/Views/Admin/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.Recipes/Views/Admin/RecipeResult.cshtml:L1, src/Orchard.Web/Modules/Orchard.Recipes/Views/EditorTemplates/BuilderSteps/Content.cshtml:L1.
- `aspnet-mvc` (refactor): 142 lines in 7 units, e.g. src/Orchard.Web/Modules/Orchard.Recipes/Controllers/AdminController.cs:L17, src/Orchard.Web/Modules/Orchard.Recipes/Controllers/AdminController.cs:L26, src/Orchard.Web/Modules/Orchard.Recipes/Controllers/AdminController.cs:L50. Replacement: ASP.NET Core MVC.
- `system-web` (refactor): 140 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Recipes/Providers/Executors/ModuleStep.cs:L36, src/Orchard.Web/Modules/Orchard.Recipes/Routes.cs:L10, src/Orchard.Web/Modules/Orchard.Recipes/Services/RecipeManager.cs:L54. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 84 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Recipes/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Recipes/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Recipes/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Redis (refactor)

- `package-no-netcore:StackExchange.Redis` (refactor): 349 lines in 23 units, e.g. src/Orchard.Web/Modules/Orchard.Redis/Caching/RedisCacheStorageProvider.cs:L13, src/Orchard.Web/Modules/Orchard.Redis/Caching/RedisCacheStorageProvider.cs:L36, src/Orchard.Web/Modules/Orchard.Redis/Caching/RedisCacheStorageProvider.cs:L46.
- `config` (refactor): 67 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Redis/Configuration/RedisConnectionProvider.cs:L28, src/Orchard.Web/Modules/Orchard.Redis/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `binaryformatter` (refactor): 14 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Redis/OutputCache/RedisOutputCacheStorageProvider.cs:L192, src/Orchard.Web/Modules/Orchard.Redis/OutputCache/RedisOutputCacheStorageProvider.cs:L201. Replacement: System.Text.Json or a safe serializer (BinaryFormatter is removed).

### Orchard.Resources (refactor)

- `razor` (refactor): 288 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Resources/Views/CalendarsPickerLocalization.cshtml:L1, src/Orchard.Web/Modules/Orchard.Resources/Views/EditorTemplates/DateTimeEditor.cshtml:L1, src/Orchard.Web/Modules/Orchard.Resources/Views/TimeEntryLocalization.cshtml:L1.
- `config` (refactor): 87 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Resources/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Resources/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Resources/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Roles (refactor)

- `aspnet-mvc` (refactor): 446 lines in 16 units, e.g. src/Orchard.Web/Modules/Orchard.Roles/Controllers/AdminController.cs:L21, src/Orchard.Web/Modules/Orchard.Roles/Controllers/AdminController.cs:L32, src/Orchard.Web/Modules/Orchard.Roles/Controllers/AdminController.cs:L63. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 360 lines in 11 units, e.g. src/Orchard.Web/Modules/Orchard.Roles/Views/Activity-AssignRole.cshtml:L1, src/Orchard.Web/Modules/Orchard.Roles/Views/Activity-IsInRole.cshtml:L1, src/Orchard.Web/Modules/Orchard.Roles/Views/Activity-UnassignRole.cshtml:L1.
- `system-web` (refactor): 154 lines in 5 units, e.g. src/Orchard.Web/Modules/Orchard.Roles/Controllers/AdminController.cs:L82, src/Orchard.Web/Modules/Orchard.Roles/Controllers/AdminController.cs:L108, src/Orchard.Web/Modules/Orchard.Roles/Controllers/AdminController.cs:L177. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 87 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Roles/Content/Web.config:L1, src/Orchard.Web/Modules/Orchard.Roles/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Roles/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Rules (refactor)

- `aspnet-mvc` (refactor): 775 lines in 35 units, e.g. src/Orchard.Web/Modules/Orchard.Rules/Controllers/ActionController.cs:L17, src/Orchard.Web/Modules/Orchard.Rules/Controllers/ActionController.cs:L20, src/Orchard.Web/Modules/Orchard.Rules/Controllers/ActionController.cs:L41. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 293 lines in 7 units, e.g. src/Orchard.Web/Modules/Orchard.Rules/Views/Action/Add.cshtml:L1, src/Orchard.Web/Modules/Orchard.Rules/Views/Action/Edit.cshtml:L1, src/Orchard.Web/Modules/Orchard.Rules/Views/Admin/Create.cshtml:L1.
- `system-web` (refactor): 153 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.Rules/Controllers/ActionController.cs:L62, src/Orchard.Web/Modules/Orchard.Rules/Controllers/ActionController.cs:L168, src/Orchard.Web/Modules/Orchard.Rules/Controllers/AdminController.cs:L50. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 101 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.Rules/Content/Web.config:L1, src/Orchard.Web/Modules/Orchard.Rules/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Rules/Styles/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Scripting.CSharp (refactor)

- `config` (refactor): 74 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Scripting.CSharp/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Scripting.CSharp/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `package-no-netcore:Mono.CSharp` (refactor): 61 lines in 6 units, e.g. src/Orchard.Web/Modules/Orchard.Scripting.CSharp/Services/CSharpService.cs:L7, src/Orchard.Web/Modules/Orchard.Scripting.CSharp/Services/CSharpService.cs:L13, src/Orchard.Web/Modules/Orchard.Scripting.CSharp/Services/CSharpService.cs:L21.
- `razor` (refactor): 19 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Scripting.CSharp/Views/Activity-Decision.cshtml:L1, src/Orchard.Web/Modules/Orchard.Scripting.CSharp/Views/DefinitionTemplates/ScriptValidationPartSettings.cshtml:L1.
- `aspnet-mvc` (refactor): 10 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Scripting.CSharp/Forms/DecisionForms.cs:L54. Replacement: ASP.NET Core MVC.

### Orchard.Scripting.Dlr (refactor)

- `package-no-netcore:IronRuby` (refactor): 108 lines in 17 units, e.g. src/Orchard.Web/Modules/Orchard.Scripting.Dlr/Services/IScriptingManager.cs:L12, src/Orchard.Web/Modules/Orchard.Scripting.Dlr/Services/IScriptingRuntime.cs:L7, src/Orchard.Web/Modules/Orchard.Scripting.Dlr/Services/IScriptingRuntime.cs:L8.
- `config` (refactor): 52 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Scripting.Dlr/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Scripting (reuse)

- `config` (refactor): 52 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Scripting/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Search (refactor)

- `aspnet-mvc` (refactor): 632 lines in 16 units, e.g. src/Orchard.Web/Modules/Orchard.Search/Controllers/AdminController.cs:L26, src/Orchard.Web/Modules/Orchard.Search/Controllers/AdminController.cs:L37, src/Orchard.Web/Modules/Orchard.Search/Controllers/AdminController.cs:L65. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 304 lines in 14 units, e.g. src/Orchard.Web/Modules/Orchard.Search/Views/Admin/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.Search/Views/BlogSearch/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.Search/Views/ContentPicker/NoIndex.cshtml:L1.
- `system-web` (refactor): 300 lines in 5 units, e.g. src/Orchard.Web/Modules/Orchard.Search/BlogPostsLocalNavigationProvider.cs:L32, src/Orchard.Web/Modules/Orchard.Search/ContentPickerNavigationProvider.cs:L30, src/Orchard.Web/Modules/Orchard.Search/Controllers/BlogSearchController.cs:L70. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 86 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Search/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Search/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Search/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.SecureSocketsLayer (refactor)

- `system-web` (refactor): 201 lines in 15 units, e.g. src/Orchard.Web/Modules/Orchard.SecureSocketsLayer/Filters/SecureSocketsLayersFilter.cs:L23, src/Orchard.Web/Modules/Orchard.SecureSocketsLayer/Services/ISecureSocketsLayerService.cs:L9, src/Orchard.Web/Modules/Orchard.SecureSocketsLayer/Services/ISecureSocketsLayerService.cs:L10. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `aspnet-mvc` (refactor): 188 lines in 11 units, e.g. src/Orchard.Web/Modules/Orchard.SecureSocketsLayer/Filters/SecureSocketsLayersFilter.cs:L9, src/Orchard.Web/Modules/Orchard.SecureSocketsLayer/Filters/SecureSocketsLayersFilter.cs:L13, src/Orchard.Web/Modules/Orchard.SecureSocketsLayer/Filters/SecureSocketsLayersFilter.cs:L19. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 77 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.SecureSocketsLayer/Views/EditorTemplates/Parts/SecureSocketsLayer.Settings.cshtml:L1.
- `config` (refactor): 62 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.SecureSocketsLayer/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `owin` (refactor): 32 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.SecureSocketsLayer/Services/StrictTransportSecurityMiddlewareProvider.cs:L32. Replacement: ASP.NET Core middleware.

### Orchard.Setup (refactor)

- `aspnet-mvc` (refactor): 206 lines in 6 units, e.g. src/Orchard.Web/Modules/Orchard.Setup/Controllers/SetupController.cs:L16, src/Orchard.Web/Modules/Orchard.Setup/Controllers/SetupController.cs:L25, src/Orchard.Web/Modules/Orchard.Setup/Controllers/SetupController.cs:L46. Replacement: ASP.NET Core MVC.
- `package-no-netcore:Autofac` (refactor): 191 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Setup/Services/SetupService.cs:L91, src/Orchard.Web/Modules/Orchard.Setup/SetupMode.cs:L41, src/Orchard.Web/Modules/Orchard.Setup/SetupMode.cs:L45.
- `system-web` (refactor): 190 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.Setup/Controllers/SetupController.cs:L81, src/Orchard.Web/Modules/Orchard.Setup/Routes.cs:L10, src/Orchard.Web/Modules/Orchard.Setup/Services/SetupService.cs:L213. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `razor` (refactor): 142 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Setup/Views/Document.cshtml:L1, src/Orchard.Web/Modules/Orchard.Setup/Views/Setup/Index.cshtml:L1.
- `config` (refactor): 86 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Setup/Content/Web.config:L1, src/Orchard.Web/Modules/Orchard.Setup/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Setup/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `sqlclient` (refactor): 18 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Setup/Annotations/SqlDatabaseConnectionStringAttribute.cs:L8. Replacement: Microsoft.Data.SqlClient.

### Orchard.Tags (refactor)

- `aspnet-mvc` (refactor): 368 lines in 18 units, e.g. src/Orchard.Web/Modules/Orchard.Tags/Controllers/AdminController.cs:L17, src/Orchard.Web/Modules/Orchard.Tags/Controllers/AdminController.cs:L22, src/Orchard.Web/Modules/Orchard.Tags/Controllers/AdminController.cs:L33. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 215 lines in 9 units, e.g. src/Orchard.Web/Modules/Orchard.Tags/Views/Admin/Edit.cshtml:L1, src/Orchard.Web/Modules/Orchard.Tags/Views/Admin/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.Tags/Views/EditorTemplates/Parts/CreateTag.cshtml:L1.
- `config` (refactor): 86 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Tags/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Tags/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Tags/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `system-web` (refactor): 83 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Tags/Feeds/TagFeedQuery.cs:L45, src/Orchard.Web/Modules/Orchard.Tags/Routes.cs:L10. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.

### Orchard.Taxonomies (refactor)

- `aspnet-mvc` (refactor): 1071 lines in 45 units, e.g. src/Orchard.Web/Modules/Orchard.Taxonomies/Controllers/AdminController.cs:L28, src/Orchard.Web/Modules/Orchard.Taxonomies/Controllers/AdminController.cs:L37, src/Orchard.Web/Modules/Orchard.Taxonomies/Controllers/AdminController.cs:L62. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 974 lines in 28 units, e.g. src/Orchard.Web/Modules/Orchard.Taxonomies/Views/Admin/Create.cshtml:L1, src/Orchard.Web/Modules/Orchard.Taxonomies/Views/Admin/Edit.cshtml:L1, src/Orchard.Web/Modules/Orchard.Taxonomies/Views/Admin/Import.cshtml:L1.
- `system-web` (refactor): 290 lines in 8 units, e.g. src/Orchard.Web/Modules/Orchard.Taxonomies/Controllers/AdminController.cs:L153, src/Orchard.Web/Modules/Orchard.Taxonomies/Controllers/AdminController.cs:L223, src/Orchard.Web/Modules/Orchard.Taxonomies/Controllers/AdminLocalizedTaxonomyController.cs:L11. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 112 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Taxonomies/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Taxonomies/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Taxonomies/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `aspnet-webapi` (refactor): 56 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.Taxonomies/Controllers/TagsController.cs:L17, src/Orchard.Web/Modules/Orchard.Taxonomies/Controllers/TagsController.cs:L25, src/Orchard.Web/Modules/Orchard.Taxonomies/Controllers/TagsController.cs:L37. Replacement: ASP.NET Core controllers.

### Orchard.Templates (refactor)

- `aspnet-mvc` (refactor): 279 lines in 16 units, e.g. src/Orchard.Web/Modules/Orchard.Templates/Controllers/AdminController.cs:L21, src/Orchard.Web/Modules/Orchard.Templates/Controllers/AdminController.cs:L28, src/Orchard.Web/Modules/Orchard.Templates/Controllers/AdminController.cs:L49. Replacement: ASP.NET Core MVC.
- `system-web` (refactor): 187 lines in 8 units, e.g. src/Orchard.Web/Modules/Orchard.Templates/Controllers/AdminController.cs:L104, src/Orchard.Web/Modules/Orchard.Templates/Services/Razor/RazorCompiler.cs:L73, src/Orchard.Web/Modules/Orchard.Templates/Services/RazorTemplateProcessor.cs:L15. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `razor` (refactor): 110 lines in 8 units, e.g. src/Orchard.Web/Modules/Orchard.Templates/Views/Admin/CreatableTypeList.cshtml:L1, src/Orchard.Web/Modules/Orchard.Templates/Views/Admin/List.cshtml:L1, src/Orchard.Web/Modules/Orchard.Templates/Views/DefinitionTemplates/Parts.Shape.cshtml:L1.
- `config` (refactor): 86 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Templates/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Templates/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Templates/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Themes (refactor)

- `aspnet-mvc` (refactor): 342 lines in 18 units, e.g. src/Orchard.Web/Modules/Orchard.Themes/Controllers/AdminController.cs:L27, src/Orchard.Web/Modules/Orchard.Themes/Controllers/AdminController.cs:L42, src/Orchard.Web/Modules/Orchard.Themes/Controllers/AdminController.cs:L74. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 206 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.Themes/Views/Admin/Index.cshtml:L1, src/Orchard.Web/Modules/Orchard.Themes/Views/ThemeEntry.Current.cshtml:L1, src/Orchard.Web/Modules/Orchard.Themes/Views/ThemeEntry.cshtml:L1.
- `system-web` (refactor): 180 lines in 12 units, e.g. src/Orchard.Web/Modules/Orchard.Themes/Controllers/AdminController.cs:L308, src/Orchard.Web/Modules/Orchard.Themes/Drivers/DisableThemePartDriver.cs:L8, src/Orchard.Web/Modules/Orchard.Themes/Drivers/DisableThemePartDriver.cs:L12. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 86 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Themes/Content/Web.config:L1, src/Orchard.Web/Modules/Orchard.Themes/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Themes/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Tokens (refactor)

- `system-web` (refactor): 181 lines in 11 units, e.g. src/Orchard.Web/Modules/Orchard.Tokens/Implementation/Tokenizer.cs:L17, src/Orchard.Web/Modules/Orchard.Tokens/Implementation/Tokenizer.cs:L42, src/Orchard.Web/Modules/Orchard.Tokens/Providers/ContentTokens.cs:L186. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `aspnet-mvc` (refactor): 106 lines in 10 units, e.g. src/Orchard.Web/Modules/Orchard.Tokens/Controllers/AdminController.cs:L8, src/Orchard.Web/Modules/Orchard.Tokens/Controllers/AdminController.cs:L12, src/Orchard.Web/Modules/Orchard.Tokens/Controllers/AdminController.cs:L17. Replacement: ASP.NET Core MVC.
- `config` (refactor): 86 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Tokens/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Tokens/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Tokens/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `razor` (refactor): 59 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Tokens/Views/DefinitionTemplates/RssPartSettings.cshtml:L1, src/Orchard.Web/Modules/Orchard.Tokens/Views/TokenHint.cshtml:L1.

### Orchard.Tokens.Tests (refactor)

- `package-no-netcore:NUnit` (refactor): 590 lines in 71 units, e.g. src/Orchard.Web/Modules/Orchard.Tokens/Tests/DateTokenTests.cs:L12, src/Orchard.Web/Modules/Orchard.Tokens/Tests/DateTokenTests.cs:L22, src/Orchard.Web/Modules/Orchard.Tokens/Tests/DateTokenTests.cs:L46.
- `package-no-netcore:Autofac` (refactor): 286 lines in 22 units, e.g. src/Orchard.Web/Modules/Orchard.Tokens/Tests/DateTokenTests.cs:L12, src/Orchard.Web/Modules/Orchard.Tokens/Tests/DateTokenTests.cs:L22, src/Orchard.Web/Modules/Orchard.Tokens/Tests/ListTokenTests.cs:L10.
- `system-web` (refactor): 15 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Tokens/Tests/StubWorkContextAccessor.cs:L167, src/Orchard.Web/Modules/Orchard.Tokens/Tests/StubWorkContextAccessor.cs:L172, src/Orchard.Web/Modules/Orchard.Tokens/Tests/TextTokenTests.cs:L121. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 3 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Tokens/Tests/app.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Users (refactor)

- `aspnet-mvc` (refactor): 1377 lines in 58 units, e.g. src/Orchard.Web/Modules/Orchard.Users/Controllers/AccountController.cs:L22, src/Orchard.Web/Modules/Orchard.Users/Controllers/AccountController.cs:L33, src/Orchard.Web/Modules/Orchard.Users/Controllers/AccountController.cs:L58. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 807 lines in 32 units, e.g. src/Orchard.Web/Modules/Orchard.Users/Views/Account/AccessDenied.cshtml:L1, src/Orchard.Web/Modules/Orchard.Users/Views/Account/ChallengeEmailFail.cshtml:L1, src/Orchard.Web/Modules/Orchard.Users/Views/Account/ChallengeEmailSent.cshtml:L1.
- `system-web` (refactor): 807 lines in 22 units, e.g. src/Orchard.Web/Modules/Orchard.Users/Controllers/AccountController.cs:L58, src/Orchard.Web/Modules/Orchard.Users/Controllers/AccountController.cs:L156, src/Orchard.Web/Modules/Orchard.Users/Controllers/AccountController.cs:L229. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 88 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Users/Content/Web.config:L1, src/Orchard.Web/Modules/Orchard.Users/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Users/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Warmup (refactor)

- `system-web` (refactor): 171 lines in 2 units, e.g. src/Orchard.Web/Modules/Orchard.Warmup/Services/SettingsBanner.cs:L23, src/Orchard.Web/Modules/Orchard.Warmup/Services/WarmupUpdater.cs:L56. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `aspnet-mvc` (refactor): 117 lines in 8 units, e.g. src/Orchard.Web/Modules/Orchard.Warmup/Controllers/AdminController.cs:L16, src/Orchard.Web/Modules/Orchard.Warmup/Controllers/AdminController.cs:L22, src/Orchard.Web/Modules/Orchard.Warmup/Controllers/AdminController.cs:L37. Replacement: ASP.NET Core MVC.
- `config` (refactor): 98 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.Warmup/Content/Web.config:L1, src/Orchard.Web/Modules/Orchard.Warmup/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Warmup/Styles/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `razor` (refactor): 76 lines in 1 units, e.g. src/Orchard.Web/Modules/Orchard.Warmup/Views/Admin/Index.cshtml:L1.

### Orchard.Widgets (refactor)

- `aspnet-mvc` (refactor): 671 lines in 29 units, e.g. src/Orchard.Web/Modules/Orchard.Widgets/Controllers/AdminController.cs:L26, src/Orchard.Web/Modules/Orchard.Widgets/Controllers/AdminController.cs:L35, src/Orchard.Web/Modules/Orchard.Widgets/Controllers/AdminController.cs:L60. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 482 lines in 21 units, e.g. src/Orchard.Web/Modules/Orchard.Widgets/Views/Admin/AddLayer.cshtml:L1, src/Orchard.Web/Modules/Orchard.Widgets/Views/Admin/AddWidget.cshtml:L1, src/Orchard.Web/Modules/Orchard.Widgets/Views/Admin/ChooseWidget.cshtml:L1.
- `config` (refactor): 98 lines in 4 units, e.g. src/Orchard.Web/Modules/Orchard.Widgets/Content/Web.config:L1, src/Orchard.Web/Modules/Orchard.Widgets/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Widgets/Styles/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `system-web` (refactor): 43 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Widgets/Handlers/LayerHintHandler.cs:L17, src/Orchard.Web/Modules/Orchard.Widgets/Handlers/LayerHintHandler.cs:L20, src/Orchard.Web/Modules/Orchard.Widgets/Handlers/WidgetPartHandler.cs:L18. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.

### Orchard.Workflows (refactor)

- `aspnet-mvc` (refactor): 851 lines in 31 units, e.g. src/Orchard.Web/Modules/Orchard.Workflows/Controllers/AdminController.cs:L27, src/Orchard.Web/Modules/Orchard.Workflows/Controllers/AdminController.cs:L36, src/Orchard.Web/Modules/Orchard.Workflows/Controllers/AdminController.cs:L61. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 479 lines in 17 units, e.g. src/Orchard.Web/Modules/Orchard.Workflows/Views/Activity-Branch.cshtml:L1, src/Orchard.Web/Modules/Orchard.Workflows/Views/Activity-Delete.cshtml:L1, src/Orchard.Web/Modules/Orchard.Workflows/Views/Activity-ExclusiveBranch.cshtml:L1.
- `system-web` (refactor): 200 lines in 6 units, e.g. src/Orchard.Web/Modules/Orchard.Workflows/Activities/RedirectActivity.cs:L34, src/Orchard.Web/Modules/Orchard.Workflows/Controllers/AdminController.cs:L61, src/Orchard.Web/Modules/Orchard.Workflows/Controllers/AdminController.cs:L522. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 87 lines in 3 units, e.g. src/Orchard.Web/Modules/Orchard.Workflows/Scripts/Web.config:L1, src/Orchard.Web/Modules/Orchard.Workflows/Styles/Web.config:L1, src/Orchard.Web/Modules/Orchard.Workflows/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### SysCache (refactor)

- `config` (refactor): 52 lines in 1 units, e.g. src/Orchard.Web/Modules/SysCache/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `package-no-netcore:NHibernate.Caches.SysCache2` (refactor): 6 lines in 1 units, e.g. src/Orchard.Web/Modules/SysCache/Services/SysCacheDatabaseCacheConfiguration.cs:L18.

### TinyMce (refactor)

- `config` (refactor): 85 lines in 3 units, e.g. src/Orchard.Web/Modules/TinyMce/Scripts/Web.config:L1, src/Orchard.Web/Modules/TinyMce/Styles/Web.config:L1, src/Orchard.Web/Modules/TinyMce/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `razor` (refactor): 79 lines in 3 units, e.g. src/Orchard.Web/Modules/TinyMce/Views/Body-Html.Editor.cshtml:L1, src/Orchard.Web/Modules/TinyMce/Views/DefinitionTemplates/ContentLinksSettings.cshtml:L1, src/Orchard.Web/Modules/TinyMce/Views/EditorTemplates/Parts.TinyMce.TinyMceSettings.cshtml:L1.

### Upgrade (refactor)

- `aspnet-mvc` (refactor): 1708 lines in 55 units, e.g. src/Orchard.Web/Modules/Upgrade/Controllers/ContentPickerController.cs:L15, src/Orchard.Web/Modules/Upgrade/Controllers/ContentPickerController.cs:L22, src/Orchard.Web/Modules/Upgrade/Controllers/ContentPickerController.cs:L35. Replacement: ASP.NET Core MVC.
- `razor` (refactor): 454 lines in 10 units, e.g. src/Orchard.Web/Modules/Upgrade/Views/ContentPicker/Index.cshtml:L1, src/Orchard.Web/Modules/Upgrade/Views/Field/Index.cshtml:L1, src/Orchard.Web/Modules/Upgrade/Views/Infoset/Index.cshtml:L1.
- `config` (refactor): 111 lines in 2 units, e.g. src/Orchard.Web/Modules/Upgrade/Styles/Web.config:L1, src/Orchard.Web/Modules/Upgrade/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Web (refactor)

- `config` (refactor): 240 lines in 1 units, e.g. src/Orchard.Web/Web.config:L1. Replacement: appsettings.json + IConfiguration.
- `system-web` (refactor): 61 lines in 10 units, e.g. src/Orchard.Web/Global.asax.cs:L13, src/Orchard.Web/Global.asax.cs:L17, src/Orchard.Web/Global.asax.cs:L21. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `aspnet-mvc` (refactor): 10 lines in 2 units, e.g. src/Orchard.Web/Global.asax.cs:L21, src/Orchard.Web/Global.asax.cs:L67. Replacement: ASP.NET Core MVC.
- `package-no-netcore:Autofac` (refactor): 6 lines in 1 units, e.g. src/Orchard.Web/Global.asax.cs:L67.
- human review: binary-only reference System.Data.SqlServerCe (lib/sqlce/System.Data.SqlServerCe.dll)

### Themes (refactor)

- `razor` (refactor): 714 lines in 17 units, e.g. src/Orchard.Web/Themes/SafeMode/Views/Layout.cshtml:L1, src/Orchard.Web/Themes/TheAdmin/Views/AdminCultureSelector.cshtml:L1, src/Orchard.Web/Themes/TheAdmin/Views/ErrorPage.cshtml:L1.
- `config` (refactor): 145 lines in 6 units, e.g. src/Orchard.Web/Themes/SafeMode/Content/Web.config:L1, src/Orchard.Web/Themes/SafeMode/Styles/Web.config:L1, src/Orchard.Web/Themes/TheAdmin/Scripts/Web.config:L1. Replacement: appsettings.json + IConfiguration.

### Orchard.Framework (refactor)

- `webforms` (rewrite): 90 lines in 6 units, e.g. src/Orchard/Mvc/Html/FileRegistrationContext.cs:L9, src/Orchard/Mvc/Html/FileRegistrationContext.cs:L21, src/Orchard/Mvc/Html/FileRegistrationContext.cs:L61. Replacement: Razor Pages / Blazor (F2) or React (F1).
- `remoting` (rewrite): 89 lines in 5 units, e.g. src/Orchard/Data/Providers/SqlCeDataServicesProvider.cs:L55, src/Orchard/Environment/State/ContextState.cs:L29, src/Orchard/Environment/State/ContextState.cs:L60. Replacement: gRPC / REST; no .NET 10 remoting.
- `wcf-server` (rewrite): 89 lines in 5 units, e.g. src/Orchard/Wcf/OrchardServiceHostFactory.cs:L13, src/Orchard/Wcf/OrchardServiceHostFactory.cs:L15, src/Orchard/Wcf/OrchardServiceHostFactory.cs:L22. Replacement: CoreWCF, gRPC or REST.
- `system-web` (refactor): 6203 lines in 452 units, e.g. src/Orchard/Commands/CommandHostAgent.cs:L283, src/Orchard/ContentManagement/ContentItemMetadata.cs:L7, src/Orchard/ContentManagement/DefaultContentDisplay.cs:L16. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `aspnet-mvc` (refactor): 4637 lines in 405 units, e.g. src/Orchard/Commands/CommandHostAgent.cs:L283, src/Orchard/ContentManagement/ContentPart.cs:L14, src/Orchard/ContentManagement/Drivers/ContentItemTemplateResult.cs:L24. Replacement: ASP.NET Core MVC.
- `package-no-netcore:Autofac` (refactor): 2523 lines in 166 units, e.g. src/Orchard/Caching/CacheModule.cs:L7, src/Orchard/Caching/CacheModule.cs:L9, src/Orchard/Caching/CacheModule.cs:L16.
- `package-no-netcore:Castle.Core` (refactor): 1035 lines in 76 units, e.g. src/Orchard/DisplayManagement/Shapes/Composite.cs:L16, src/Orchard/DisplayManagement/Shapes/Composite.cs:L153, src/Orchard/DisplayManagement/Shapes/Composite.cs:L174.
- `aspnet-webapi` (refactor): 851 lines in 39 units, e.g. src/Orchard/Data/TransactionManager.cs:L33, src/Orchard/Data/TransactionManager.cs:L37, src/Orchard/Data/TransactionManager.cs:L42. Replacement: ASP.NET Core controllers.

### MSBuild.Orchard.Tasks (refactor)

- `unmapped-api:Microsoft.Build.Utilities` (refactor): 201 lines in 11 units, e.g. src/Tools/MSBuild.Orchard.Tasks/FileUpdateLines.cs:L10, src/Tools/MSBuild.Orchard.Tasks/FileUpdateLines.cs:L32, src/Tools/MSBuild.Orchard.Tasks/FileUpdateLines.cs:L38.
- `unmapped-api:Microsoft.Build.Framework` (refactor): 190 lines in 12 units, e.g. src/Tools/MSBuild.Orchard.Tasks/FileUpdateLines.cs:L10, src/Tools/MSBuild.Orchard.Tasks/FileUpdateLines.cs:L38, src/Tools/MSBuild.Orchard.Tasks/FilterModuleBinaries.cs:L10.

### Orchard.Tests (refactor)

- `package-no-netcore:NUnit` (refactor): 193 lines in 14 units, e.g. src/Tools/Orchard.Tests/CommandLineParserTests.cs:L7, src/Tools/Orchard.Tests/CommandLineParserTests.cs:L10, src/Tools/Orchard.Tests/CommandLineParserTests.cs:L25.

### Orchard (refactor)

- `remoting` (rewrite): 12 lines in 2 units, e.g. src/Tools/Orchard/Host/CommandHost.cs:L55, src/Tools/Orchard/Host/CommandHost.cs:L147. Replacement: gRPC / REST; no .NET 10 remoting.
- `system-web` (refactor): 164 lines in 16 units, e.g. src/Tools/Orchard/Host/CommandHost.cs:L30, src/Tools/Orchard/Host/CommandHost.cs:L34, src/Tools/Orchard/Host/CommandHost.cs:L39. Replacement: ASP.NET Core (HttpContext, middleware); System.Web adapters for a strangler.
- `config` (refactor): 6 lines in 1 units, e.g. src/Tools/Orchard/app.config:L1. Replacement: appsettings.json + IConfiguration.

## Coupling hotspots

Unit: class. Metrics: fan_in, fan_out, scc_size, churn_commits. Score = mean percentile rank (0-1). Top 10% marked for human review. Churn: 11679 commits, all history.

| # | Class | Project | Fan-in | Fan-out | Cycle size | Churn commits | Churn lines | Score | Review |
|---:|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | `Orchard.ContentManagement.ContentExtensions` (src/Orchard/ContentManagement/ContentExtensions.cs:L207) | Orchard.Framework | 266 | 3 | 2 | 22 | 1046 | 0.938 | yes |
| 2 | `Orchard.ContentManagement.ContentGetExtensions` (src/Orchard/ContentManagement/ContentExtensions.cs:L169) | Orchard.Framework | 46 | 2 | 2 | 22 | 1046 | 0.919 | yes |
| 3 | `Orchard.ContentManagement.ContentPart` (src/Orchard/ContentManagement/ContentPart.cs:L14) | Orchard.Framework | 10 | 1 | 3 | 25 | 586 | 0.892 | yes |
| 4 | `Orchard.ContentManagement.InfosetHelper` (src/Orchard/ContentManagement/InfosetHelper.cs:L11) | Orchard.Framework | 6 | 4 | 3 | 8 | 319 | 0.886 | yes |
| 5 | `Orchard.UI.Navigation.NavigationItemBuilder` (src/Orchard/UI/Navigation/NavigationItemBuilder.cs:L10) | Orchard.Framework | 57 | 1 | 2 | 17 | 417 | 0.883 | yes |
| 6 | `Orchard.ContentManagement.XmlHelper` (src/Orchard/ContentManagement/XmlHelper.cs:L11) | Orchard.Framework | 23 | 2 | 3 | 9 | 582 | 0.871 | yes |
| 7 | `Orchard.UI.Navigation.NavigationBuilder` (src/Orchard/UI/Navigation/NavigationBuilder.cs:L8) | Orchard.Framework | 59 | 1 | 2 | 13 | 437 | 0.870 | yes |
| 8 | `Orchard.ContentManagement.Drivers.ContentPartDriver` (src/Orchard/ContentManagement/Drivers/ContentPartDriver.cs:L14) | Orchard.Framework | 90 | 5 | 1 | 47 | 1459 | 0.848 | yes |
| 9 | `Orchard.Environment.Extensions.ExtensionManager` (src/Orchard/Environment/Extensions/ExtensionManager.cs:L18) | Orchard.Framework | 2 | 10 | 1 | 49 | 1562 | 0.842 | yes |
| 10 | `Orchard.Environment.DefaultOrchardHost` (src/Orchard/Environment/DefaultOrchardHost.cs:L23) | Orchard.Framework | 1 | 17 | 1 | 108 | 2936 | 0.835 | yes |
| 11 | `Orchard.Core.Shapes.CoreShapes` (src/Orchard.Web/Core/Shapes/CoreShapes.cs:L27) | Orchard.Core | 1 | 10 | 1 | 79 | 4049 | 0.830 | yes |
| 12 | `Orchard.UI.Resources.ResourceManager` (src/Orchard/UI/Resources/ResourceManager.cs:L18) | Orchard.Framework | 2 | 6 | 1 | 45 | 2099 | 0.829 | yes |
| 13 | `Orchard.Environment.Extensions.Loaders.DynamicExtensionLoader` (src/Orchard/Environment/Extensions/Loaders/DynamicExtensionLoader.cs:L17) | Orchard.Framework | 1 | 10 | 1 | 55 | 1732 | 0.828 | yes |
| 14 | `Orchard.Taxonomies.Services.TaxonomyService` (src/Orchard.Web/Modules/Orchard.Taxonomies/Services/TaxonomyService.cs:L23) | Orchard.Taxonomies | 1 | 15 | 1 | 34 | 2240 | 0.828 | yes |
| 15 | `Orchard.ContentManagement.DefaultContentQuery` (src/Orchard/ContentManagement/DefaultContentQuery.cs:L18) | Orchard.Framework | 1 | 10 | 1 | 44 | 2971 | 0.827 | yes |
| 16 | `Orchard.Users.Controllers.AccountController` (src/Orchard.Web/Modules/Orchard.Users/Controllers/AccountController.cs:L22) | Orchard.Users | 1 | 8 | 1 | 88 | 3021 | 0.826 | yes |
| 17 | `Orchard.Specs.Bindings.WebAppHosting` (src/Orchard.Specs/Bindings/WebAppHosting.cs:L19) | Orchard.Specs | 2 | 5 | 1 | 55 | 1955 | 0.824 | yes |
| 18 | `Orchard.Packaging.Services.PackageBuilder` (src/Orchard.Web/Modules/Orchard.Packaging/Services/PackageBuilder.cs:L19) | Orchard.Packaging | 6 | 5 | 1 | 22 | 1026 | 0.823 | yes |
| 19 | `Orchard.ContentManagement.Drivers.ContentFieldDriver` (src/Orchard/ContentManagement/Drivers/ContentFieldDriver.cs:L12) | Orchard.Framework | 14 | 3 | 1 | 40 | 1488 | 0.820 | yes |
| 20 | `Orchard.FileSystems.Media.FileSystemStorageProvider` (src/Orchard/FileSystems/Media/FileSystemStorageProvider.cs:L14) | Orchard.Framework | 3 | 4 | 1 | 36 | 2172 | 0.819 | yes |
| 21 | `Orchard.Mvc.ViewEngines.Razor.WebViewPage` (src/Orchard/Mvc/ViewEngines/Razor/WebViewPage.cs:L20) | Orchard.Framework | 1 | 7 | 1 | 44 | 1294 | 0.819 | yes |
| 22 | `Orchard.Mvc.Html.ContentItemExtensions` (src/Orchard/Mvc/Html/ContentItemExtensions.cs:L9) | Orchard.Framework | 5 | 3 | 1 | 36 | 803 | 0.813 | yes |
| 23 | `Orchard.ContentManagement.ContentQueryExtensions` (src/Orchard/ContentManagement/ContentExtensions.cs:L77) | Orchard.Framework | 70 | 3 | 1 | 22 | 1046 | 0.812 | yes |
| 24 | `Orchard.Mvc.Html.HtmlHelperExtensions` (src/Orchard/Mvc/Html/HtmlHelperExtensions.cs:L16) | Orchard.Framework | 3 | 3 | 1 | 77 | 2474 | 0.811 | yes |
| 25 | `Orchard.Media.Services.MediaService` (src/Orchard.Web/Modules/Orchard.Media/Services/MediaService.cs:L22) | Orchard.Media | 2 | 4 | 1 | 32 | 1936 | 0.810 | yes |

Dependency cycles between classes: 4.

- 3 classes: `NHibernate.Linq.Visitors.BinaryCriterionVisitor`, `NHibernate.Linq.Visitors.SelectArgumentsVisitor`, `NHibernate.Linq.Visitors.WhereArgumentsVisitor`
- 3 classes: `Orchard.ContentManagement.ContentPart`, `Orchard.ContentManagement.InfosetHelper`, `Orchard.ContentManagement.XmlHelper`
- 2 classes: `Orchard.ContentManagement.ContentExtensions`, `Orchard.ContentManagement.ContentGetExtensions`
- 2 classes: `Orchard.UI.Navigation.NavigationBuilder`, `Orchard.UI.Navigation.NavigationItemBuilder`
