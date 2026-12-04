# Expected answers (demo slice; seed for the Week 3 eval set)

Synthetic code written by us for the demo. Three PHP repos share one MySQL database
(`db/schema.sql`: `users`, `orders`, `invoices`). Line numbers are 1-based.

## Q1. What touches the `orders` table, across all repos?

| repo | code | access | evidence |
|---|---|---|---|
| shop-web | `place_order()` | WRITE (INSERT) | shop-web/checkout.php:12 |
| billing-api | `create_invoice()` | READ (SELECT) | billing-api/api/invoice.php:6 |
| reports | top level of `cron/daily_revenue.php` | READ (SELECT ... JOIN invoices) | reports/cron/daily_revenue.php:5-6 (query string; run at line 7) |

SQL objects in the reports repo also read `orders` (optimization track, see Q4): the view
`v_monthly_revenue` (reports/sql/v_monthly_revenue.sql:10) and the stored procedure
`sp_monthly_revenue_report` (reports/sql/sp_monthly_revenue_report.sql:27).
No other code reads or writes `orders`. `invoices` is written by billing-api
(billing-api/api/invoice.php:9) and read by reports (reports/cron/daily_revenue.php:5-6).

## Q2. Trace checkout end to end

1. `POST /checkout.php` (shop-web/checkout.php, top level, lines 19-23) calls `place_order()`.
2. `place_order()` (shop-web/checkout.php:10-17):
   - `db_connect()` (shop-web/lib/db.php:2-6), credentials from constants in shop-web/config.php
   - INSERT into `orders` (shop-web/checkout.php:12)
   - `request_invoice($order_id)` (shop-web/lib/billing.php:2-10): HTTP POST to
     `BILLING_URL . '/api/invoice'` = `http://billing.internal/api/invoice` (line 3)
   - `notify_customer()` (shop-web/lib/notify.php:2-6): dynamic call, see Q3
3. Cross-repo: `/api/invoice` is routed by billing-api/.htaccess:2 to `api/invoice.php`.
4. billing-api/api/invoice.php top level (lines 15-17) calls `create_invoice()` (lines 4-12):
   - `billing_db()` (billing-api/inc/db.php:2-8)
   - READ `orders` (line 6), WRITE `invoices` (line 9)
5. Downstream coupling (not called by checkout, shares its tables): the nightly cron
   `15 1 * * *` (reports/crontab:2) runs reports/cron/daily_revenue.php, which reads
   `orders` and `invoices`.

Repos involved: shop-web -> billing-api (HTTP), reports (shared tables).

## Q3. Which function does `notify_customer()` call to notify the customer?

Cannot be resolved statically. shop-web/lib/notify.php:4-5 builds the function name
at runtime: `$handler = 'notify_by_' . $channel; $handler($order_id);`, and `$channel`
comes from `$_SESSION['notify_channel']` (shop-web/checkout.php:15).
Candidates by naming convention only (not proven): `notify_by_email` (notify.php:8) and
`notify_by_sms` (notify.php:12). The graph stores this as an UNRESOLVED edge
(reason "dynamic call"). A correct answer says it is unknown statically; it must not
pick one.

## Q4. Why is the monthly revenue report slow and how would you optimize it?

Query stats are SYNTHETIC (reports/seed_query_stats.json, window 2026-11). Recommendations
only: nothing is run against or changed in a database.

Dependency chain:
1. Report `monthly_revenue` (reports/report_registry.ini:2) -> entry
   `web/monthly_revenue.php`.
2. Top level of reports/web/monthly_revenue.php runs `CALL sp_monthly_revenue_report(...)`
   (line 6).
3. `sp_monthly_revenue_report` (reports/sql/sp_monthly_revenue_report.sql:3-32) reads the
   view `v_monthly_revenue` (line 11) and `orders` (line 27).
4. `v_monthly_revenue` (reports/sql/v_monthly_revenue.sql:3-16) reads `invoices` (line 9)
   and `orders` (line 10).

Why slow:
- Stats: 2,140 calls, avg 9,200 ms, p95 18,400 ms, ~4.8M rows examined for 12 rows sent
  (seed_query_stats.json:6); the view alone avg 8,100 ms (line 16). It is the #1 report
  by calls x avg_ms (daily_revenue: 30 calls x 1,300 ms).
- Procedure: cursor, row by row (sp:10); a query per cursor row (sp:25) scanning `orders`
  with `DATE_FORMAT(created_at)` (sp:27); `LEFT(month, 4) = p_year` (sp:11); temporary
  table (sp:15); `SELECT *` (sp:31).
- View: correlated subquery per outer row (view:8); `DATE_FORMAT(o2.created_at)` in WHERE
  (view:12) and GROUP BY (view:16); `NOW()` (view:15), so results depend on the clock.
- Indexes: `orders` and `invoices` have only their primary key (db/schema.sql); nothing
  on `invoices.order_id` (the join) or `orders.created_at` (the date filter).

Proposals, in ladder order (each needs parity tests + a before/after benchmark on a
sandbox copy; gains are estimates):
1. Rewrite set-based: one grouped query, no cursor/temp table; the correlated subquery
   becomes a grouped join or conditional aggregation; date predicates become ranges.
2. Indexes: `invoices (order_id, status)`, `orders (created_at)` (the date index only helps
   after the rewrite).
3. Monthly summary table (MySQL has no materialized views), closed months computed once,
   current month refreshed incrementally on writes to `orders`/`invoices`.
4. Redis cache keyed by report + params + user/role/tenant (+ as-of date because of
   `NOW()`), invalidated on writes by `place_order` (shop-web/checkout.php:12) and
   `create_invoice` (billing-api/api/invoice.php:9).
5. Pre-generate closed periods to blob storage (encrypted CSV/PDF); the open period stays
   live.
6. (p95 > 10 s) async job with progress/notification for the remaining live part.

A correct answer cites the stats file, names the cursor/per-row query and the correlated
subquery, flags `NOW()`, and says these are recommendations only.

## Graph counts after `lma ingest demo-targets/`

- repos 3, files 16: PHP 10, 1 crontab, 1 .htaccess, 2 .sql (reports/sql), 1 report
  registry, 1 query-stats file; DB tables 3
- functions: 9 named (place_order, db_connect, request_invoice, notify_customer,
  notify_by_email, notify_by_sms, create_invoice, billing_db, reports_db) + 10 file-level
  `#main` pseudo-functions (one per PHP file) = 19
- endpoints: `ANY /checkout.php`, `ANY /api/invoice.php`, `ANY /api/invoice` (rewrite),
  `CRON cron/daily_revenue.php`, `ANY /monthly_revenue.php`
- optimization track: 1 view (`v_monthly_revenue`), 1 stored procedure
  (`sp_monthly_revenue_report`), 2 reports (`monthly_revenue`, `daily_revenue`), with
  DEPENDS_ON edges report -> code, proc -> view, view/proc -> tables
- cross-repo links: 1 HTTP (shop-web `request_invoice` -> billing-api `ANY /api/invoice`),
  2 shared tables (`orders`: 3 repos, `invoices`: 2 repos)
- UNRESOLVED edges: 1 (`notify_customer` -> `$handler`, dynamic call)

## Guardrail fixtures

Fake secrets that must be redacted before any model call:
`DB_PASS` (shop-web/config.php:4) and `$checkout_api_key` (shop-web/checkout.php:8).
