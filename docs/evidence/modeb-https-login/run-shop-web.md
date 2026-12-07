# Mode B run: mbx-demo / shop-web

B3 PHP -> FastAPI. Legacy runtime lma-php:5.6 (runs with stand-ins). Output repo `workspaces/mbx-demo/modeb/shop-web-fastapi` at `27e984665427`. Worker None (None), agent cost $0.00.

Verified = compiles, every recorded case (incl. hidden ones) gives the identical response and the identical database changes, guards clean.

| Endpoint | Status | Attempts | Cost | Cases passed | Detail |
|---|---|---:|---:|---:|---|
| /checkout.php | **verified** | 0 | $0.00 | 11/11 | rung 1 passed, rung 3 passed, rung 4 passed, rung 7 passed |

PHPStan did not run: switched off (--no-phpstan)
