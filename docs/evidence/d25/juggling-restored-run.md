# Mode B run: juggling-demo / billing-api

B3 PHP -> FastAPI. Legacy runtime lma-php:5.6 (runs with stand-ins). Output repo `workspaces/juggling-demo/modeb/billing-api-fastapi` at `6dd636313dc1`. Worker None (None), agent cost $0.00.

Verified = compiles, every recorded case (incl. hidden ones) gives the identical response and the identical database changes, guards clean.

| Endpoint | Status | Attempts | Cost | Cases passed | Detail |
|---|---|---:|---:|---:|---|
| /api/invoice | **verified** | 0 | $0.00 | 16/16 | rung 1 passed, rung 3 passed, rung 4 passed, rung 7 passed |

PHPStan (level 3, strict rules, 2.3 s): loose-comparison 1.
