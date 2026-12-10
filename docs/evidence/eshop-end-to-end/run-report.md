# Mode B run: eshop-legacy / eshop-mvc

B2 .NET -> FastAPI. Legacy runtime windows-host (Windows host). Output repo `/Users/mainadmin/Desktop/Legacy code migration/workspaces/eshop-legacy/modeb/eshop-mvc-fastapi` at `acfbe7586794`. Worker claude_sdk (claude-opus-5-5), agent cost $0.00.

Verified = compiles, every recorded case (incl. hidden ones) gives the identical response and the identical database changes, guards clean.

| Endpoint | Status | Attempts | Cost | Cases passed | Detail |
|---|---|---:|---:|---:|---|
| /api/Brands | **gated** | 0 | $0.00 | - | gated: not in a .NET Framework web project of this repo: not part of the legacy app served on the Windows host |
| DELETE /api/Brands/{id} | **gated** | 0 | $0.00 | - | gated: not in a .NET Framework web project of this repo: not part of the legacy app served on the Windows host |
| /api/Files | **gated** | 0 | $0.00 | - | gated: not in a .NET Framework web project of this repo: not part of the legacy app served on the Windows host; answers with a BinaryFormatter payload (.NET's own binary format, no |
| GET /api/Files | **gated** | 0 | $0.00 | - | answers with a BinaryFormatter payload (.NET's own binary format, no Python equivalent): needs a person |
| GET /items/{catalogItemId}/pic | **gated** | 0 | $0.00 | - | reads files from the web root (Server.MapPath): static files for the migrated app are not built yet |
| DELETE /api/Brands | **verified** | 0 | $0.00 | 9/9 | rung 1 passed, rung 3 passed, rung 4 passed |
| GET /api/Brands | **verified** | 0 | $0.00 | 9/9 | rung 1 passed, rung 3 passed, rung 4 passed |
| /Catalog/Create | **verified** | 0 | $0.00 | 2/2 | rung 1 passed, rung 3 passed, rung 4 passed |
| POST /Catalog/Create | **verified** | 0 | $0.00 | 75/75 | rung 1 passed, rung 3 passed, rung 4 passed |
| /Catalog/Delete | **verified** | 0 | $0.00 | 9/9 | rung 1 passed, rung 3 passed, rung 4 passed |
| POST /Catalog/Delete | **verified** | 0 | $0.00 | 11/11 | rung 1 passed, rung 3 passed, rung 4 passed |
| /Catalog/Details | **verified** | 0 | $0.00 | 9/9 | rung 1 passed, rung 3 passed, rung 4 passed |
| /Catalog/Edit | **verified** | 0 | $0.00 | 9/9 | rung 1 passed, rung 3 passed, rung 4 passed |
| POST /Catalog/Edit | **verified** | 0 | $0.00 | 75/75 | rung 1 passed, rung 3 passed, rung 4 passed |
| /Catalog/Index | **verified** | 0 | $0.00 | 16/16 | rung 1 passed, rung 3 passed, rung 4 passed |

Legacy build: eShopLegacyMVC.csproj (eShopLegacyMVC.sln) with MSBuild on gcp:lma-windows-host/us-central1-a e2-standard-4. Database: sqlserver on the host. Rule pack b2_dotnet_python v2.
