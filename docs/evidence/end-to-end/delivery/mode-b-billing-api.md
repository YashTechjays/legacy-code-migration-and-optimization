# Delivery: modeb-catchup / billing-api (B3 PHP -> FastAPI)

Nothing here is pushed or merged: a person opens the pull requests, in order.

## Pull request bundles

| # | bundle | status | draft | files | +/- | merge after |
|---:|---|---|---|---:|---|---|
| 1 | New FastAPI service: skeleton and shared modules (B3) | n/a | no | 6 | +29/-0 |  |
| 2 | Route /api/invoice to the new service (B3, strangler) | verified | no | 1 | +144/-0 | service |

Series check: applied in order on `empty repo` the bundles reproduce the migrated tree exactly; reverted in reverse order they give the base back.

## Routing (strangler)

| route | status | goes to |
|---|---|---|
| /api/invoice | verified | migrated |

## Strangler check (generated nginx config, run in Docker)

| route | expected | result | detail |
|---|---|---|---|
| /api/invoice | migrated | ok | 11/11 recorded cases identical through the proxy, served by migrated |
