# Delivery: catchup-demo / shop (B1 .NET Framework -> .NET 10)

Nothing here is pushed or merged: a person opens the pull requests, in order.

## Pull request bundles

| # | bundle | status | draft | files | +/- | merge after |
|---:|---|---|---|---:|---|---|
| 1 | Migrate Shop.Core to .NET 10 (B1) | verified | no | 1 | +9/-15 |  |
| 2 | Migrate Shop.Data to .NET 10 (B1) | compiles | yes | 2 | +12/-20 | Shop.Core |
| 3 | Migrate Shop.Export to .NET 10 (B1) | verified | no | 2 | +135/-19 | Shop.Core |
| 4 | Migrate Shop.Core.Tests to .NET 10 (B1) | verified | no | 1 | +13/-24 | Shop.Core, Shop.Export |

Series check: applied in order on `60f981ffdce4` the bundles reproduce the migrated tree exactly; reverted in reverse order they give the base back.

## Not delivered

| unit | status | why |
|---|---|---|
| db/002_add_tax.sql | schema change | waits for a person (lma catchup --accept-schema after review); never delivered by the agent |

Routing: YARP config with a legacy fallback only: per-route extraction for migrated web projects is not built yet; no web project is verified in this run.
