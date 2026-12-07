# F1 run: oscommerce / storefront

F1 PHP templates / jQuery -> React + TypeScript. Legacy runtime lma-php:5.6 (runs with stand-ins); base data: the schema files' own rows (installer sample data) + fixture pin-random-boxes.sql. Output repo `osc-neg` at `967b2f8f93dc`. Worker None (None), agent cost $0.00.

Verified = type-checks and builds, and every case (incl. hidden ones) shows the same text, forms, links, interaction results and screenshot (within the threshold) as the legacy page; guards clean.

| Page | Status | Attempts | Cost | Cases passed | Detail |
|---|---|---:|---:|---:|---|
| /conditions.php | **failed** | 0 | $0.00 | 7/8 | no worker configured; 7/8 screens identical (incl. 5 hidden): text 7, forms 7, links 8, interactions 8, screenshot 8 (worst 0.00%, threshold 1.00%) |
