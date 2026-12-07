# Optimization: report monthly_revenue (demo)

Parity gate: passed: reports/web/monthly_revenue.php verified (reports-monthly-revenue-php.json).

Sandbox: MariaDB 11.4 in Docker, offline; synthetic data (20000 orders, 500 users, 30 months); NOW() frozen at 2026-11-30 12:00:00. Probes: sp_monthly_revenue_report(2026), sp_monthly_revenue_report(2025), sp_monthly_revenue_report(2024), sp_monthly_revenue_report(1999), v_monthly_revenue. Agent cost $0.00.

| candidate | source | ladder step | result | speed-up | legacy ms | candidate ms | why |
|---|---|---|---|---:|---:|---:|---|
| Rewrite from 01-rewrite.sql | file | rewrite | **accepted** | 389.12x | 27052.0 | 69.5 |  |
| Indexes for the join and date-range columns | analysis | index | **accepted** | 31.91x | 26070.5 | 817.1 |  |
| Rewrite from 01-rewrite.sql + indexes | file | rewrite+index | **accepted** | 442.02x | 24337.5 | 55.1 |  |

Reviewed scripts (a person applies them; never the agent):

- `<workspace>/demo/optimize/monthly_revenue/01-rewrite-file-1.sql`
- `<workspace>/demo/optimize/monthly_revenue/02-index.sql`
- `<workspace>/demo/optimize/monthly_revenue/03-combined.sql`
- `<workspace>/demo/optimize/monthly_revenue/04-summary-table.sql`

## Optimization ladder, cheapest safe step first

Freshness policy: max_staleness (staleness 300 s, vary by tenant, role, user, target 1000 ms, async above 10000 ms), source `demo-targets/optimization-policy.yaml`. Signed off: **no** (approved_by is empty): serving steps are measured, not recommended.

Per request = median over the report's own requests (the procedure probes); legacy = the legacy SQL on the same sandbox.

| step | result | identical results | legacy ms / request | after ms / request | speed-up | recommendation |
|---|---|---|---:|---:|---:|---|
| (a) set-based rewrite of the report SQL | **accepted** | yes | 3,875 | 12.57 | 389.12x | recommended: cheapest accepted step meeting 1000 ms |
| (b) indexes from the analysis | **accepted** | yes | 2,686 | 137 | 31.91x | not needed: a cheaper step already meets the target |
| (a)+(b) together | **accepted** | yes | 3,730 | 8.47 | 442.02x | not needed: a cheaper step already meets the target |
| (c) summary table, incremental refresh by triggers | **accepted** | yes | 2,567 | 0.47 | 6648.04x | not needed: a cheaper step already meets the target |
| (d) Redis result cache, keyed by report + params + tenant/role/user + as-of | **accepted** | yes | 1,893 | 0.08 hit / 2,042 miss | 26501.9x | awaiting the client's sign-off (approved_by is empty) |
| (e) pre-generated, encrypted report blobs | **accepted** | yes | 1,893 | 0.08 | 23549.4x | not allowed by the freshness policy: staleness 300 s is too short for scheduled pre-generation (needs >= 1 h) |
| (f) async report job (submit, poll / notify) | **accepted** | yes | 1,893 | 0.14 to answer / 2,155 to result | - | not needed: live requests take 1893.05 ms < async_over_ms 10000 |

### (c) Summary table: incremental refresh

- 15 writes (insert now, backdated, both sides of the window cutoff, move between months, update, delete, orphan then parent, unrelated table); results changed by them: sp_monthly_revenue_report(2024), sp_monthly_revenue_report(2025), sp_monthly_revenue_report(2026), v_monthly_revenue.
- After the writes the candidate equals the legacy SQL on the same data: **yes**.
- Write cost (median per statement): 5.25 ms with the refresh triggers vs 0.63 ms without (same workload shape, different rows; indexes present in both runs).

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
| insert into users (unrelated table) | none | none | 0 / 9 | yes |
| insert into invoices (table the report reads) | daily_revenue, monthly_revenue | daily_revenue, monthly_revenue | 9 / 0 | yes |
| insert into orders (table the report reads) | daily_revenue, monthly_revenue | daily_revenue, monthly_revenue | 9 / 0 | yes |

### (e) Pre-generated blobs: checks

- pass: blob bytes contain no result text
- pass: blob names are opaque (no report, params or tenant)
- pass: another key cannot decrypt a blob
- pass: A's blob copied to B's name fails authentication
- pass: a tampered blob is refused
- pass: a later as-of bucket does not find this blob

### (f) Async job: checks

- pass: another tenant cannot see the job

### Time-dependent SQL

results change with the clock: every served result is computed at a pinned as-of instant (start of the policy's staleness bucket), carries that as_of, and is keyed by it; blobs expire with their bucket.
- NOW() in v_monthly_revenue (reports/sql/v_monthly_revenue.sql:L15): pinned per session with SET timestamp = as_of; as_of in key and payload
- Measured drift (same request, clock moved, no data change): sp_monthly_revenue_report(2026): +1 day same, +31 days same, sp_monthly_revenue_report(2025): +1 day same, +31 days same, sp_monthly_revenue_report(2024): +1 day changed, +31 days changed, sp_monthly_revenue_report(1999): +1 day same, +31 days same. Closed periods immutable: **no**.

Writers to hook or cover by the outbox triggers (graph WRITES edges):

- invoices: Function:billing-api:create_invoice [billing-api/api/invoice.php:L9-L9]
- orders: Function:shop-web:place_order [shop-web/checkout.php:L12-L12]

Reviewed scripts and generated code (a person applies them):

- `<workspace>/demo/optimize/monthly_revenue/04-summary-table.sql`
- `<workspace>/demo/optimize/monthly_revenue/serving/report_cache.py`
- `<workspace>/demo/optimize/monthly_revenue/serving/05-cache-outbox.sql`
