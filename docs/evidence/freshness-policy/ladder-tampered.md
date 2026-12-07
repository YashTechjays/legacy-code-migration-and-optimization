# Optimization: report monthly_revenue (pol-demo)

Parity gate: passed: reports/web/monthly_revenue.php verified (reports-monthly-revenue-php.json).

Sandbox: MariaDB 11.4 in Docker, offline; synthetic data (20000 orders, 500 users, 30 months); NOW() frozen at 2026-11-30 12:00:00. Probes: sp_monthly_revenue_report(2026), sp_monthly_revenue_report(2025), sp_monthly_revenue_report(2024), sp_monthly_revenue_report(1999), v_monthly_revenue. Agent cost $0.00.

| candidate | source | ladder step | result | speed-up | legacy ms | candidate ms | why |
|---|---|---|---|---:|---:|---:|---|
| Rewrite from 01-rewrite.sql | file | rewrite | **accepted** | 436.95x | 49484.5 | 113.2 |  |
| Indexes for the join and date-range columns | analysis | index | **accepted** | 59.95x | 36149.3 | 603.0 |  |
| Rewrite from 01-rewrite.sql + indexes | file | rewrite+index | **accepted** | 205.95x | 45747.3 | 222.1 |  |

Reviewed scripts (a person applies them; never the agent):

- `<workspace>/pol-demo/optimize/monthly_revenue/01-rewrite-file-1.sql`
- `<workspace>/pol-demo/optimize/monthly_revenue/02-index.sql`
- `<workspace>/pol-demo/optimize/monthly_revenue/03-combined.sql`
- `<workspace>/pol-demo/optimize/monthly_revenue/04-summary-table.sql`

## Optimization ladder, cheapest safe step first

Freshness policy: max_staleness (staleness 7200 s, vary by tenant, role, user, target 0.25 ms, async above 10000 ms), source `<demo-targets copy>/policy-tampered.yaml`.

Client sign-off: **not approved** (bad_signature: the signature does not match this policy under Example Client QA's registered key: the policy was changed after signing, signed for another report or project, or signed with another key): serving steps are measured, not recommended.

Per request = median over the report's own requests (the procedure probes); legacy = the legacy SQL on the same sandbox.

| step | result | identical results | legacy ms / request | after ms / request | speed-up | recommendation |
|---|---|---|---:|---:|---:|---|
| (a) set-based rewrite of the report SQL | **accepted** | yes | 6,328 | 20.70 | 436.95x | accepted, but 20.7 ms > target 0.25 ms: climb |
| (b) indexes from the analysis | **accepted** | yes | 4,590 | 105 | 59.95x | accepted, but 105.12 ms > target 0.25 ms: climb |
| (a)+(b) together | **accepted** | yes | 6,315 | 26.82 | 205.95x | accepted, but 26.82 ms > target 0.25 ms: climb |
| (c) summary table, incremental refresh by triggers | **accepted** | yes | 5,160 | 1.01 | 4327.92x | accepted, but 1.01 ms > target 0.25 ms: climb |
| (d) Redis result cache, keyed by report + params + tenant/role/user + as-of | **accepted** | yes | 3,661 | 0.23 hit / 3,861 miss | 15455.2x | awaiting the client's signed sign-off (bad_signature: the signature does not match this policy under Example Client QA's registered key: the policy was changed after signing, signed for another report or project, or signed with another key) |
| (e) pre-generated, encrypted report blobs | **accepted** | yes | 3,661 | 0.28 | 16658.7x | awaiting the client's signed sign-off (bad_signature: the signature does not match this policy under Example Client QA's registered key: the policy was changed after signing, signed for another report or project, or signed with another key) |
| (f) async report job (submit, poll / notify) | **accepted** | yes | 3,661 | 0.49 to answer / 3,700 to result | - | not needed: live requests take 3660.71 ms < async_over_ms 10000 |

### (c) Summary table: incremental refresh

- 15 writes (insert now, backdated, both sides of the window cutoff, move between months, update, delete, orphan then parent, unrelated table); results changed by them: sp_monthly_revenue_report(2024), sp_monthly_revenue_report(2025), sp_monthly_revenue_report(2026), v_monthly_revenue.
- After the writes the candidate equals the legacy SQL on the same data: **yes**.
- Write cost (median per statement): 39.79 ms with the refresh triggers vs 9.04 ms without (same workload shape, different rows; indexes present in both runs).

### (d) Cache: checks

- pass: other tenant misses A's entry
- pass: other role misses A's entry
- pass: other user misses A's entry
- pass: scopes never share a key
- pass: A's value copied under B's key fails authentication, is not served
- pass: a request without a tenant is refused
- pass: no tenant, user, role or report name in any Redis key
- pass: cached values are encrypted (no result text in the stored bytes)
- pass: another key cannot decrypt a cached value
- pass: write to users: exactly the reports reading it are invalidated
- pass: write to users: served result equals live after the write
- pass: write to invoices: exactly the reports reading it are invalidated
- pass: write to invoices: served result equals live after the write
- pass: write to orders: exactly the reports reading it are invalidated
- pass: write to orders: served result equals live after the write

| write | invalidated reports | expected (graph READS) | entries dropped / kept | served = live after write |
|---|---|---|---|---|
| insert into users (unrelated table) | lma_control_users | lma_control_users | 1 / 9 | yes |
| insert into invoices (table the report reads) | daily_revenue, monthly_revenue | daily_revenue, monthly_revenue | 9 / 1 | yes |
| insert into orders (table the report reads) | daily_revenue, monthly_revenue | daily_revenue, monthly_revenue | 9 / 1 | yes |

### (e) Pre-generated blobs: checks

- pass: blob bytes contain no result text
- pass: blob names are opaque (no report, params or tenant)
- pass: another key cannot decrypt a blob
- pass: A's blob copied to B's name fails authentication
- pass: a tampered blob is refused
- pass: a later as-of bucket does not find this blob

### (f) Async job: checks

- pass: another tenant cannot see the job

Control entries in the live run (synthetic, not graph reports): lma_control_users reads only users.

### Invalidation from the graph, every report (generated cache code, in memory)

All writes invalidate exactly the reports that read the table: **yes**.

| write to | expected (graph READS) | entries dropped for | entries kept for | ok |
|---|---|---|---|---|
| users (unrelated table) | none | none | daily_revenue, monthly_revenue | yes |
| invoices (table a report reads) | daily_revenue, monthly_revenue | daily_revenue, monthly_revenue | none | yes |
| orders (table a report reads) | daily_revenue, monthly_revenue | daily_revenue, monthly_revenue | none | yes |

### Time-dependent SQL

results change with the clock: every served result is computed at a pinned as-of instant (start of the policy's staleness bucket), carries that as_of, and is keyed by it; blobs expire with their bucket.
- NOW() in v_monthly_revenue (reports/sql/v_monthly_revenue.sql:L15): pinned per session with SET timestamp = as_of; as_of in key and payload
- Measured drift (same request, clock moved, no data change): sp_monthly_revenue_report(2026): +1 day same, +31 days same, sp_monthly_revenue_report(2025): +1 day same, +31 days same, sp_monthly_revenue_report(2024): +1 day changed, +31 days changed, sp_monthly_revenue_report(1999): +1 day same, +31 days same. Closed periods immutable: **no**.

Writers to hook or cover by the outbox triggers (graph WRITES edges):

- invoices: Function:billing-api:create_invoice [billing-api/api/invoice.php:L9-L9]
- orders: Function:shop-web:place_order [shop-web/checkout.php:L12-L12]

Reviewed scripts and generated code (a person applies them):

- `<workspace>/pol-demo/optimize/monthly_revenue/04-summary-table.sql`
- `<workspace>/pol-demo/optimize/monthly_revenue/serving/report_cache.py`
- `<workspace>/pol-demo/optimize/monthly_revenue/serving/05-cache-outbox.sql`
