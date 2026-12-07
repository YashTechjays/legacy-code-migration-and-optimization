# Mode B run: mbx-demo / account-web

B3 PHP -> FastAPI. Legacy runtime lma-php:5.6 (runs with stand-ins). Output repo `workspaces/mbx-demo/modeb/account-web-fastapi` at `fdd67bacb05a`. Worker claude_sdk (claude-opus-5-5), agent cost $0.60.

Verified = compiles, every recorded case (incl. hidden ones) gives the identical response and the identical database changes, guards clean.

| Endpoint | Status | Attempts | Cost | Cases passed | Detail |
|---|---|---:|---:|---:|---|
| /login.php | **verified** | 1 | $0.22 | 15/15 | rung 1 passed, rung 3 passed, rung 4 passed, rung 7 passed |
| /payout.php | **verified** | 1 | $0.38 | 21/21 | rung 1 passed, rung 3 passed, rung 4 passed, rung 7 passed |

PHPStan did not run: switched off (--no-phpstan)
