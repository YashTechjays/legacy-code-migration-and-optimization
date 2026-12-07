# F1 run: oscommerce / storefront

F1 PHP templates / jQuery -> React + TypeScript. Legacy runtime lma-php:5.6 (runs with stand-ins); base data: the schema files' own rows (installer sample data) + fixture pin-random-boxes.sql. Output repo `workspaces/oscommerce/f1/storefront-react` at `967b2f8f93dc`. Worker claude_sdk (claude-opus-5-5), agent cost $2.36.

Verified = type-checks and builds, and every case (incl. hidden ones) shows the same text, forms, links, interaction results and screenshot (within the threshold) as the legacy page; guards clean.

| Page | Status | Attempts | Cost | Cases passed | Detail |
|---|---|---:|---:|---:|---|
| /conditions.php | **needs-review** | 1 | $1.65 | 8/8 | the port still references jQuery |
| /contact_us.php | **needs-review** | 1 | $0.71 | 9/9 | the port still references jQuery |
