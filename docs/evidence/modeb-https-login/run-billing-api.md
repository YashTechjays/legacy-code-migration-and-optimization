# Mode B run: mbx-demo / billing-api

B3 PHP -> FastAPI. Legacy runtime lma-php:5.6 (runs with stand-ins). Output repo `workspaces/mbx-demo/modeb/billing-api-fastapi` at `ea4af32d22d4`. Worker None (None), agent cost $0.00.

Verified = compiles, every recorded case (incl. hidden ones) gives the identical response and the identical database changes, guards clean.

| Endpoint | Status | Attempts | Cost | Cases passed | Detail |
|---|---|---:|---:|---:|---|
| /api/invoice | **verified** | 0 | $0.00 | 9/9 | rung 1 passed, rung 3 passed, rung 4 passed, rung 7 passed |

PHPStan did not run: switched off (--no-phpstan)
