# Mode B run: coreapi / orders-api

B2 .NET -> FastAPI. Legacy runtime mcr.microsoft.com/dotnet/aspnet:8.0@sha256:dccacae9e0e103b5d3ba5fbe442dd8d3316b990cd8f2ec9be0a0ec9db0c0e520 (fully runs). Output repo `workspaces/coreapi/modeb/orders-api-fastapi` at `b4853d81992f`. Worker claude_sdk (claude-opus-5-5), agent cost $3.62.

Verified = compiles, every recorded case (incl. hidden ones) gives the identical response and the identical database changes, guards clean.

| Endpoint | Status | Attempts | Cost | Cases passed | Detail |
|---|---|---:|---:|---:|---|
| GET /api/customers/{id}/stats | **verified** | 1 | $0.32 | 11/11 | rung 1 passed, rung 3 passed, rung 4 passed, rung 7 passed |
| POST /api/orders | **verified** | 1 | $1.41 | 31/31 | rung 1 passed, rung 3 passed, rung 4 passed, rung 7 passed |
| GET /api/orders/{id} | **verified** | 1 | $0.25 | 7/7 | rung 1 passed, rung 3 passed, rung 4 passed, rung 7 passed |
| GET /api/Quote | **verified** | 1 | $0.49 | 41/41 | rung 1 passed, rung 3 passed, rung 4 passed, rung 7 passed |
| GET /api/reports/sales | **verified** | 2 | $1.14 | 15/15 | rung 1 passed, rung 3 passed, rung 4 passed, rung 7 passed |

Legacy build: OrdersApi.csproj (net8.0) with mcr.microsoft.com/dotnet/sdk:8.0@sha256:1b955f179b02df4f0eb5fadedaa898cbe44d620a64aab52eec72c8e91d1355b5: ok (cached); config values replaced by a stand-in: ConnectionStrings:Shop. Rule pack b2_dotnet_python v1.
