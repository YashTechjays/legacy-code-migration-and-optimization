# Expected answers (demo slice; seed for the Week 3 eval set)

Synthetic code written by us for the demo. Three PHP repos share one MySQL database
(`db/schema.sql`: `users`, `orders`, `invoices`). Line numbers are 1-based.

## Q1. What touches the `orders` table, across all repos?

| repo | code | access | evidence |
|---|---|---|---|
| shop-web | `place_order()` | WRITE (INSERT) | shop-web/checkout.php:12 |
| billing-api | `create_invoice()` | READ (SELECT) | billing-api/api/invoice.php:6 |
| reports | top level of `cron/daily_revenue.php` | READ (SELECT ... JOIN invoices) | reports/cron/daily_revenue.php:5-6 (query string; run at line 7) |

Nothing else reads or writes `orders`. `invoices` is written by billing-api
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

## Graph counts after `lma ingest demo-targets/`

- repos 3, PHP files 9 (+ 1 crontab, 1 .htaccess), DB tables 3
- functions: 9 named (place_order, db_connect, request_invoice, notify_customer,
  notify_by_email, notify_by_sms, create_invoice, billing_db, reports_db) + 9 file-level
  `#main` pseudo-functions (one per PHP file) = 18
- endpoints: `ANY /checkout.php`, `ANY /api/invoice.php`, `ANY /api/invoice` (rewrite),
  `CRON cron/daily_revenue.php`
- cross-repo links: 1 HTTP (shop-web `request_invoice` -> billing-api `ANY /api/invoice`),
  2 shared tables (`orders`: 3 repos, `invoices`: 2 repos)
- UNRESOLVED edges: 1 (`notify_customer` -> `$handler`, dynamic call)

## Guardrail fixtures

Fake secrets that must be redacted before any model call:
`DB_PASS` (shop-web/config.php:4) and `$checkout_api_key` (shop-web/checkout.php:8).
