# Delivery: demo / reports (B3 PHP -> FastAPI)

Nothing here is pushed or merged: a person opens the pull requests, in order.

## Pull request bundles

| # | bundle | status | draft | files | +/- | merge after |
|---:|---|---|---|---:|---|---|
| 1 | New FastAPI service: skeleton and shared modules (B3) | n/a | no | 6 | +29/-0 |  |
| 2 | Route /monthly_revenue.php to the new service (B3, strangler) | verified | no | 1 | +108/-0 | service |

Series check: applied in order on `empty repo` the bundles reproduce the migrated tree exactly; reverted in reverse order they give the base back.

## Routing (strangler)

| route | status | goes to |
|---|---|---|
| /monthly_revenue.php | verified | migrated |

## Strangler check (generated nginx config, run in Docker)

| route | expected | result | detail |
|---|---|---|---|
| /monthly_revenue.php | migrated | ok | 6/6 recorded cases identical through the proxy, served by migrated |
