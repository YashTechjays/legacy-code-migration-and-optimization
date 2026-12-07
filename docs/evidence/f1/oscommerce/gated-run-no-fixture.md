# F1 run: oscommerce / storefront

F1 PHP templates / jQuery -> React + TypeScript. Legacy runtime lma-php:5.6 (runs with stand-ins); base data: the schema files' own rows (installer sample data). Output repo `workspaces/oscommerce/f1/storefront-react` at `cebd77c5a3a0`. Worker None (None), agent cost $0.00.

Verified = type-checks and builds, and every case (incl. hidden ones) shows the same text, forms, links, interaction results and screenshot (within the threshold) as the legacy page; guards clean.

| Page | Status | Attempts | Cost | Cases passed | Detail |
|---|---|---:|---:|---:|---|
| /conditions.php | **gated** | 0 | $0.00 | - | the legacy page is not deterministic: two identical visits differ (visible text differs: -Microsoft Internet Keyboard PS/2; -$69.99; +Samsung Galaxy Tab; +$749.99; -Microsoft IntelliMouse Pro; -$49.99; -$39.99; +Courage  |
