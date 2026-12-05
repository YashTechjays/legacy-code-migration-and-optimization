# Mode B run: demo / billing-api

B3 PHP -> FastAPI. Legacy runtime lma-php:5.6 (runs with stand-ins). Output repo `workspaces/demo/modeb/billing-api-fastapi` at `c63f2f04246d`. Worker claude_sdk (claude-opus-5-5), agent cost $0.19.

Verified = compiles, every recorded case (incl. hidden ones) gives the identical response and the identical database changes, guards clean.

| Endpoint | Status | Attempts | Cost | Cases passed | Detail |
|---|---|---:|---:|---:|---|
| /api/invoice | **verified** | 1 | $0.19 | 9/9 | rung 1 passed, rung 3 passed, rung 4 passed, rung 7 passed |
