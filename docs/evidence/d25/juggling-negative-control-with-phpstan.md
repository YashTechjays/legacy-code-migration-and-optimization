# Mode B run: juggling-demo / billing-api

B3 PHP -> FastAPI. Legacy runtime lma-php:5.6 (runs with stand-ins). Output repo `workspaces/juggling-demo/modeb/billing-api-fastapi` at `6dd636313dc1`. Worker None (None), agent cost $0.00.

Verified = compiles, every recorded case (incl. hidden ones) gives the identical response and the identical database changes, guards clean.

| Endpoint | Status | Attempts | Cost | Cases passed | Detail |
|---|---|---:|---:|---:|---|
| /api/invoice | **failed** | 0 | $0.00 | 15/16 | no worker configured |

PHPStan (level 3, strict rules, 2.4 s): loose-comparison 1.
