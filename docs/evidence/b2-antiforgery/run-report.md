# Mode B run: eshop-legacy / eshop-mvc

B2 .NET -> FastAPI. Legacy runtime windows-host (Windows host). Output repo `workspaces/eshop-legacy/modeb/eshop-mvc-fastapi` at `2353a4076c63`. Worker claude_sdk (claude-opus-5-5), agent cost $0.35.

Verified = compiles, every recorded case (incl. hidden ones) gives the identical response and the identical database changes, guards clean.

| Endpoint | Status | Attempts | Cost | Cases passed | Detail |
|---|---|---:|---:|---:|---|
| POST /Catalog/Delete | **verified** | 1 | $0.35 | 11/11 | rung 1 passed, rung 3 passed, rung 4 passed |

Legacy build: eShopLegacyMVC.csproj (eShopLegacyMVC.sln) with MSBuild on gcp:lma-windows-host/us-central1-a e2-standard-4. Database: sqlserver on the host. Rule pack b2_dotnet_python v2.
