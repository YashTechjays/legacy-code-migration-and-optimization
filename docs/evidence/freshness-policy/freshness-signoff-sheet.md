# Report freshness sign-off: demo

Prepared 2026-12-07 by the migration tool from the code and from tests on a copy with made-up data. Nothing changes until you sign.

**What you decide.** For each report: how old the figures on screen may be. Older allowed = faster pages. You can always choose *Always live*.

## Report `monthly_revenue`

- Source: `reports/report_registry.ini:L2`. Built from: invoices, orders.
- Written by: invoices: [billing-api/api/invoice.php:L9-L9]; orders: [shop-web/checkout.php:L12-L12].
- Today it takes 3.3 s to 4.5 s per request on the test copy.
- Checked: a change to one of these tables clears this report's saved copies, and only those of reports built from the same table (here also: daily_revenue): **yes**.
- Note: some figures change with the date alone (for example when a month leaves a rolling window), even with no new data.

| Tick | Option | What people see | Speed (test copy) |
|---|---|---|---|
| [ ] | A. Always live | Figures are always current. Nothing is served from a saved copy. | 1.16 ms (summary table kept up to date); but each write to invoices, orders takes 8.27 ms instead of 0.86 ms |
| [ ] | B. Up to 5 minutes | A saved copy is used. Any change to invoices, orders clears it as soon as the change log is read. Figures that depend on today's date (for example a rolling window) can lag by up to the same time. | 0.26 ms from a saved copy; 4.3 s for the first request after a change |
| [ ] | C. Up to 1 hour | As B, with up to 1 hour. Also allows copies built ahead of time each hour; a pre-built copy does NOT show changes made after it was built. | 0.26 ms from a saved copy; 4.3 s for the first request after a change; 0.63 ms from a pre-built copy |
| [ ] | D. Once a day | Figures as of 00:00 UTC. Copies may be built each night; a pre-built copy shows changes the next day. | 0.26 ms from a saved copy; 4.3 s for the first request after a change; 0.63 ms from a pre-built copy |

Who may share a saved copy: [x] each person separately (default) [ ] same role in the same company [ ] whole company

Target time per page: ______ ms. Run as a background job (with a notice when ready) when slower than ______ s.

## Report `daily_revenue`

- Source: `reports/report_registry.ini:L7`. Built from: invoices, orders.
- Written by: invoices: [billing-api/api/invoice.php:L9-L9]; orders: [shop-web/checkout.php:L12-L12].
- Today it takes an unknown time (not measured yet: run `lma optimize --ladder`).
- Checked: a change to one of these tables clears this report's saved copies, and only those of reports built from the same table (here also: monthly_revenue): **yes**.

| Tick | Option | What people see | Speed (test copy) |
|---|---|---|---|
| [ ] | A. Always live | Figures are always current. Nothing is served from a saved copy. | not measured |
| [ ] | B. Up to 5 minutes | A saved copy is used. Any change to invoices, orders clears it as soon as the change log is read. | not measured |
| [ ] | C. Up to 1 hour | As B, with up to 1 hour. Also allows copies built ahead of time each hour; a pre-built copy does NOT show changes made after it was built. | not measured; not measured |
| [ ] | D. Once a day | Figures as of 00:00 UTC. Copies may be built each night; a pre-built copy shows changes the next day. | not measured; not measured |

Who may share a saved copy: [x] each person separately (default) [ ] same role in the same company [ ] whole company

Target time per page: ______ ms. Run as a background job (with a notice when ready) when slower than ______ s.

## Signature

Name: ____________________  Role: ____________________  Date: __________

Your technical contact records these choices in the policy file and signs it with your organisation's private key (`lma policy sign`). The key stays with you; the migration team only holds the public key. Any later change to a choice voids the signature, and the report goes back to *Always live* until it is signed again.
