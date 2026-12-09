# Mode B run: eshop-legacy / eshop-mvc

B2 .NET -> FastAPI. Legacy runtime windows-host (Windows host). Output repo `workspaces/eshop-legacy/modeb/eshop-mvc-fastapi` at `ffeeb89883d8`. Worker claude_sdk (claude-opus-5-5), agent cost $0.57.

Verified = compiles, every recorded case (incl. hidden ones) gives the identical response and the identical database changes, guards clean.

| Endpoint | Status | Attempts | Cost | Cases passed | Detail |
|---|---|---:|---:|---:|---|
| DELETE /api/Brands | **needs-review** | 1 | $0.32 | 9/9 | slower than the legacy endpoint in the sandbox (rung 7) |
| GET /api/Brands | **needs-review** | 1 | $0.25 | 9/9 | slower than the legacy endpoint in the sandbox (rung 7) |

Legacy build: eShopLegacyMVC.csproj (None) with None: FAILED (None s); config values replaced by a stand-in: none. Rule pack b2_dotnet_python v2.
