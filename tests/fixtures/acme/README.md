# Synthetic fixture: "Acme Orders" (3 legacy PHP repos + 1 shared MySQL schema)

Hand-written test data with known ground truth (`expected.yaml`). It is **our** code, not a client's.
It deliberately includes the Section 25 edge cases that the Week 1 static pass must detect:

| Repo | Style | Edge cases exercised |
|---|---|---|
| shop-web | PHP 5 pages, `mysql_*`, inline HTML | file-as-endpoint, `$_GET['action']` dispatch, `$_SESSION`, constant-built URL (#7), customer-specific quirk (#40), deprecated API (#16) |
| billing-api | JSON endpoints, PDO, static class | `self::` / `Class::` calls, prepared SQL, shared `orders` table (#8) |
| nightly-jobs | crontab + CLI scripts | cron entry points (#9), dynamic include (#13), URL from env var (#7), shared `invoices` table |

`db/schema.sql` has no foreign keys (#34).
