# Delivery: demo / shop-web (B3 PHP -> FastAPI)

Nothing here is pushed or merged: a person opens the pull requests, in order.

## Pull request bundles

| # | bundle | status | draft | files | +/- | merge after |
|---:|---|---|---|---:|---|---|
| 1 | New FastAPI service: skeleton and shared modules (B3) | n/a | no | 6 | +29/-0 |  |

Series check: applied in order on `empty repo` the bundles reproduce the migrated tree exactly; reverted in reverse order they give the base back.

## Not delivered

| unit | status | why |
|---|---|---|
| /checkout.php | gated: reads $_SESSION: needs session priming (not recorded yet); calls another service over HTTP: needs a recorded stub | not verified |

## Routing (strangler)

| route | status | goes to |
|---|---|---|
| /checkout.php | gated: reads $_SESSION: needs session priming (not recorded yet); calls another service over HTTP: needs a recorded stub | legacy |

## Strangler check (generated nginx config, run in Docker)

| route | expected | result | detail |
|---|---|---|---|
| /checkout.php | legacy | ok | probe GET /checkout.php: HTTP 200 via legacy |
